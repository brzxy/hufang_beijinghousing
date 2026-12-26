# -*- coding: utf-8 -*-
"""
点击「更新」时抓取安居客/58同城 16 区最新挂牌均价并重建网页。
串行低并发抓取，避免触发站点风控；结果缓存 60 秒，防止连续点击被限流。
"""
import ast
import json
import os
import re
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
PIN_MAP = {
    '朝阳区': 'chaoyang', '海淀区': 'haidian', '昌平区': 'changping', '丰台区': 'fengtai',
    '大兴区': 'daxing', '通州区': 'tongzhou', '房山区': 'fangshan', '顺义区': 'shunyi',
    '西城区': 'xicheng', '东城区': 'dongchenga', '密云区': 'miyun', '石景山区': 'shijingshan',
    '怀柔区': 'huairou', '门头沟区': 'mentougou', '延庆区': 'yanqing', '平谷区': 'pinggua',
}
ID_MAP = {
    '朝阳': 1142, '海淀': 1143, '昌平': 1150, '丰台': 1144, '大兴': 6809,
    '通州': 1147, '房山': 6808, '顺义': 6810, '西城': 1139, '东城': 1138,
    '密云': 6811, '石景山': 1145, '怀柔': 6812, '门头沟': 6815,
    '延庆': 6813, '平谷': 6814,
}
UAS = [
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
]
_CACHE = {'at': 0, 'result': None}


def _curl(url, ua):
    return subprocess.run(['curl', '-sL', '--compressed', '--max-time', '8', '-A', ua, url],
                          capture_output=True).stdout.decode('utf-8', 'ignore')


def fetch_anjuke(pin, year=2026):
    url = f'https://mobile.anjuke.com/fangjia/beijing/{pin}/'
    for ua in UAS:
        html = _curl(url, ua)
        rows = re.findall(rf'{year}年(\d{{1,2}})月房价</div><div class="table-td">(\d+)元/㎡', html)
        if len(rows) >= 3:
            return {int(m): int(v) for m, v in rows}
    return {}


def fetch_58(rid):
    url = f'https://bj.58.com/fangjia/{rid}/'
    for ua in UAS:
        html = _curl(url, ua)
        if '验证码' in html[:2000] or '近10年房价查询' not in html:
            continue
        annual = re.findall(r'<span[^>]*>20(1[7-9]|2[0-6])年</span>\s*<span[^>]*>(\d+)元/㎡', html)
        m12 = re.findall(r'<span[^>]*>(1[0-2]|[1-9])月</span>\s*<span[^>]*>(\d+)元/㎡', html)
        am = {2000 + int(y): int(v) for y, v in annual}
        mm = {int(m): int(v) for m, v in m12}
        if len(am) >= 10 and len(mm) >= 12:
            return [am[y] for y in range(2017, 2027)], [mm[m] for m in range(1, 13)]
    return None


def load_dict(var_name):
    """从 build_data.py 读取字典常量，避免导入时触发整份数据重建"""
    src = open(f'{BASE}/build_data.py', encoding='utf-8').read()
    pat = re.compile(rf'{var_name} = \{{(.*?)\n\}}', re.S)
    m = pat.search(src)
    if not m:
        raise RuntimeError(f'未找到 {var_name}')
    return ast.literal_eval('{' + m.group(1) + '}')


def replace_dict(src, var_name, new_map):
    pat = re.compile(rf'({var_name} = \{{)(.*?)(\n\}})', re.S)
    m = pat.search(src)
    if not m:
        raise RuntimeError(f'未找到 {var_name}')
    old = ast.literal_eval('{' + m.group(2) + '}')
    old.update(new_map)
    body = '\n'.join(f"    '{k}': {v}," for k, v in old.items())
    return src[:m.start()] + m.group(1) + '\n' + body + m.group(3) + src[m.end():]


def run_update(min_ok=14, force=False, progress_cb=None):
    def emit(step, percent, detail, done=0, total=16):
        if progress_cb:
            try:
                progress_cb(step, percent, detail, done, total)
            except Exception:
                pass

    now = time.time()
    if not force and _CACHE['result'] and now - _CACHE['at'] < 60:
        return _CACHE['result']

    # 通道一：安居客移动端 16 区逐月（串行，同源最新挂牌价；连续失败即熔断切换）
    emit('连接数据源', 4, '安居客移动端 · 16区2026逐月挂牌均价')
    monthly, source = {}, '安居客'
    consecutive_fail = 0
    for i, (name, pin) in enumerate(PIN_MAP.items()):
        mm = fetch_anjuke(pin)
        if mm:
            monthly[name] = mm
            consecutive_fail = 0
            emit('抓取安居客逐月房价', 5 + 45 * (i + 1) / len(PIN_MAP),
                 f'{name} · 获取 {len(mm)} 个月数据（{i + 1}/{len(PIN_MAP)}）', i + 1, len(PIN_MAP))
        else:
            consecutive_fail += 1
            emit('抓取安居客逐月房价', 5 + 45 * (i + 1) / len(PIN_MAP),
                 f'{name} · 暂无响应（{i + 1}/{len(PIN_MAP)}）', i + 1, len(PIN_MAP))
            if consecutive_fail >= 3:
                emit('切换备用数据源', 50, '主数据源连续限流，改用58同城')
                break
        time.sleep(1.2)
    if len(monthly) >= min_ok:
        base_months = load_dict('DISTRICT_MONTHS_2026')
        base_annual = load_dict('DISTRICT_ANNUAL')
        new_months = {}
        for name, mm in monthly.items():
            cur = list(base_months[name]) if name in base_months else [0] * 12
            for m, v in mm.items():
                if 1 <= m <= 12:
                    cur[m - 1] = v
            new_months[name] = cur
        new_annual = {name: (base_annual[name][:-1] + [arr[-1]] if name in base_annual else arr)
                      for name, arr in new_months.items()}
    else:
        # 通道二：58同城 16 区十年年度 + 2026 逐月
        emit('切换备用数据源', 52, '58同城 · 16区年度与逐月均价')
        monthly = {}
        annual_upd = {}
        fail58 = 0
        for i, (short, rid) in enumerate(ID_MAP.items()):
            res = fetch_58(rid)
            if res:
                annual_upd[short + '区'] = res[0]
                monthly[short + '区'] = res[1]
                fail58 = 0
                emit('抓取58同城分区数据', 52 + 33 * (i + 1) / len(ID_MAP),
                     f'{short}区 · 获取12个月数据（{i + 1}/{len(ID_MAP)}）', i + 1, len(ID_MAP))
            else:
                fail58 += 1
                emit('抓取58同城分区数据', 52 + 33 * (i + 1) / len(ID_MAP),
                     f'{short}区 · 暂无响应（{i + 1}/{len(ID_MAP)}）', i + 1, len(ID_MAP))
                if fail58 >= 3:
                    break
            time.sleep(1.2)
        if len(monthly) < min_ok:
            res = {'ok': False, 'updated': len(monthly), 'total': len(PIN_MAP),
                   'message': '数据源暂时限流，稍后重试'}
            emit('更新未完成', 100, res['message'], len(monthly), len(PIN_MAP))
            return res
        new_months = monthly
        new_annual = annual_upd
        source = '58同城'

    emit('写入最新分区数据', 88, f'已校验 {len(new_months)} 区数据，写回分区均价常量')
    path = f'{BASE}/build_data.py'
    src = open(path, encoding='utf-8').read()
    src = replace_dict(src, 'DISTRICT_MONTHS_2026', new_months)
    src = replace_dict(src, 'DISTRICT_ANNUAL', new_annual)
    open(path, 'w', encoding='utf-8').write(src)
    emit('重建数据快照', 93, '整合房源、商圈、地铁与小区档案')
    subprocess.run([sys.executable, path], check=True, cwd=BASE)
    emit('生成单文件网页', 97, '注入最新数据快照到京房价网页')
    tpl = open(f'{BASE}/atlas_template.html', encoding='utf-8').read()
    data = open(f'{BASE}/beijing_atlas_data.js', encoding='utf-8').read().strip()
    out = tpl.replace('__ATLAS_DATA__', data)
    open(f'{BASE}/beijing_housing_atlas.html', 'w', encoding='utf-8').write(out)
    obj = json.loads(data[len('window.ATLAS_DATA = '):-1])
    res = {
        'ok': True, 'updated': len(new_months), 'total': len(PIN_MAP), 'source': source,
        'generatedAt': obj['meta']['generatedAt'], 'period': obj['meta']['period'],
        'snapshot': obj['meta'], 'size': len(out),
    }
    _CACHE['at'] = time.time()
    _CACHE['result'] = res
    return res


if __name__ == '__main__':
    result = run_update(force=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result['ok'] else 1)
