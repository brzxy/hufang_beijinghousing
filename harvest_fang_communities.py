# -*- coding: utf-8 -*-
"""房天下北京小区库低频断点续采（名称、区、板块、地址、在售套数、年代、均价）。
按「区 → 板块 → 页」枚举，绕开单列表100页上限，覆盖22160个小区。
结果逐页写入 data/fang_communities.jsonl，进度写入 data/fang_harvest_status.json。
"""
import json
import os
import re
import subprocess
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'data', 'fang_communities.jsonl')
STATUS = os.path.join(BASE, 'data', 'fang_harvest_status.json')
ROOT = 'https://esf.fang.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
DELAY = 0.45
DIST_CODES = {
    '1': '朝阳区', '15277': '海淀区', '6': '丰台区', '3': '西城区', '2': '东城区',
    '12': '昌平区', '585': '大兴区', '10': '通州区', '8': '房山区', '11': '顺义区',
    '7': '石景山区', '13': '密云区', '9': '门头沟区', '14': '怀柔区',
    '15': '延庆区', '16': '平谷区',
}

def fetch(url, retry=2):
    for k in range(retry + 1):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9',
                'Referer': ROOT + '/housing/', 'Accept-Encoding': 'gzip, deflate',
            })
            with urllib.request.urlopen(req, timeout=18) as r:
                raw = r.read()
                if raw[:2] == b'\x1f\x8b':
                    import gzip
                    raw = gzip.decompress(raw)
                return raw.decode('utf-8', errors='ignore')
        except Exception as e:
            if k == retry:
                return ''
            time.sleep(1.2 * (k + 1))
    return ''


def parse_items(html, default_dist=''):
    out = []
    for b in html.split('class="list rel mousediv"')[1:]:
        mcode = re.search(r'"newcode":"(\d+)"', b)
        mname = re.search(r'class="plotTit">([^<]+)</a>', b)
        if not mcode or not mname:
            continue
        mtype = re.search(r'class="plotFangType">([^<]*)</span>', b)
        mdp = re.search(r'<p><a[^>]*href="/house-a\d+/">([^<]*)</a>(?:-?<a[^>]*href="/house-a\d+-b\d+/">([^<]*)</a>)?\s*([^<]*)</p>', b)
        msale = re.search(r'>\s*(\d+)\s*</a>套在售', b)
        myear = re.search(r'(\d{4})年建成', b)
        mprice = re.search(r'class="priceAverage"><span>\s*([0-9,]*)\s*</span>', b)
        try:
            price = int(mprice.group(1).replace(',', '')) if mprice and mprice.group(1) else 0
        except ValueError:
            price = 0
        dist = (mdp.group(1) if mdp else '') or default_dist
        out.append({
            'newcode': mcode.group(1), 'name': mname.group(1).strip(),
            'type': (mtype.group(1) if mtype else '').strip(),
            'district': dist.strip(), 'board': (mdp.group(2) if mdp and mdp.group(2) else '').strip(),
            'address': (mdp.group(3) if mdp and mdp.group(3) else '').strip(),
            'onSale': int(msale.group(1)) if msale else 0,
            'year': int(myear.group(1)) if myear else 0, 'price': price,
            'priceSource': '房天下小区库',
        })
    return out


def page_url(tpl, page):
    parts = tpl.strip('/').split('/')
    seg = parts[1].split('_')
    seg[6] = str(page)
    parts[1] = '_'.join(seg)
    return ROOT + '/' + '/'.join(parts) + '/'


def max_pages(html):
    m = re.search(r'共(\d+)页', html)
    return int(m.group(1)) if m else 1


def main():
    done = set()
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            for line in f:
                try:
                    done.add(json.loads(line)['newcode'])
                except Exception:
                    pass
    progress = {'doneCodes': len(done), 'pages': 0, 'boards': 0, 'startedAt': time.strftime('%Y-%m-%d %H:%M')}
    if os.path.exists(STATUS):
        try:
            progress.update(json.load(open(STATUS, encoding='utf-8')))
        except Exception:
            pass
    root_html = fetch(ROOT + '/housing/')
    dist_urls = {}
    for m in re.finditer(r'href="(/housing/(\d+)__0_3_0_0_1_0_0_0/)"', root_html):
        if m.group(2) in DIST_CODES:
            dist_urls[m.group(2)] = m.group(1)
    print('districts', len(dist_urls), 'existing', len(done), flush=True)

    with open(OUT, 'a', encoding='utf-8') as fout:
        for code, durl in dist_urls.items():
            dname = DIST_CODES[code]
            dhtml = fetch(ROOT + durl)
            boards = {}
            for m in re.finditer(r'href="(/housing/' + code + r'_(\d+)_0_0_0_0_1_0_0_0/)"[^>]*>([^<]{1,16})</a>', dhtml):
                boards[m.group(2)] = (m.group(1), m.group(3).strip())
            targets = list(boards.values()) if boards else [(durl, dname)]
            print(f'[{dname}] {len(targets)} boards', flush=True)
            for tpl, bname in targets:
                first = fetch(ROOT + tpl)
                pages = max_pages(first)
                progress['boards'] += 1
                for p in range(1, min(pages, 100) + 1):
                    html = first if p == 1 else fetch(page_url(tpl, p))
                    items = parse_items(html, dname)
                    added = 0
                    for it in items:
                        if it['newcode'] in done:
                            continue
                        done.add(it['newcode'])
                        fout.write(json.dumps(it, ensure_ascii=False) + '\n')
                        added += 1
                    progress['pages'] += 1
                    fout.flush()
                    time.sleep(DELAY)
                    if p % 20 == 0:
                        progress['doneCodes'] = len(done)
                        progress['last'] = f'{dname}-{bname} p{p}/{pages}'
                        json.dump(progress, open(STATUS, 'w', encoding='utf-8'), ensure_ascii=False)
                        print(f'  {dname}-{bname} p{p}/{pages} total={len(done)}', flush=True)
                progress['doneCodes'] = len(done)
                progress['last'] = f'{dname}-{bname} done'
                json.dump(progress, open(STATUS, 'w', encoding='utf-8'), ensure_ascii=False)
    progress['doneCodes'] = len(done)
    progress['finishedAt'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(progress, open(STATUS, 'w', encoding='utf-8'), ensure_ascii=False)
    print('FINISHED', len(done), flush=True)


if __name__ == '__main__':
    main()
