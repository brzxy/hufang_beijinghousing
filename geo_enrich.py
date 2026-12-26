# -*- coding: utf-8 -*-
"""小区/新盘地理锚定与安居客房源级小区档案。

坐标口径：
- 安居客挂牌房源自带「城区 + 区域(板块)」归属，按已校准的板块中心做半径约 150–250m 的确定性分布，
  标注为「板块内近似定位」；
- 新盘公开地址中若出现地铁站名与方位距离，按地铁站坐标 + 方位距离换算，标注为「地铁地址推算」；
- 其余按行政区代表点分布，标注为「区级近似定位」，不伪称精确门牌坐标。
"""
import csv
import math
import os
import re
import statistics
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))

GENERIC_NAMES = {'商品住宅', '近环球影城', '暂无名称', '未知', '其他', '天恒别墅', '自建房', '回迁房'}


def hash01(s):
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xffffffff
    return h / 4294967296.0


def haversine(lng1, lat1, lng2, lat2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def jitter(lng, lat, radius_deg, seed):
    a = hash01(seed + '#a') * math.pi * 2
    r = (0.25 + 0.75 * hash01(seed + '#r')) * radius_deg
    return lng + math.cos(a) * r, lat + math.sin(a) * r


def load_anjuke_communities():
    """从 12,129 条安居客在售房源聚合真实小区档案（中位价、样本、面积、年代、户型、挂牌实例）"""
    rows = list(csv.DictReader(open(f'{BASE}/data/housing_clean.csv', encoding='utf-8-sig')))
    by = defaultdict(list)
    for r in rows:
        name = (r['小区名称'] or '').strip()
        if not name or name in GENERIC_NAMES:
            continue
        try:
            price = float(r['单价_数值'])
            total = float(r['总价_数值'])
            area = float(r['面积_数值'])
        except (ValueError, TypeError):
            continue
        if price <= 0 or area <= 0:
            continue
        by[(name, r['城区'], r['区域'])].append({
            'price': price, 'total': total, 'area': area,
            'year': r['建筑年份'], 'layout': r['户型'], 'orientation': r['朝向'],
            'floor': r['楼层'], 'deco': r['装修'], 'tags': r['标签'],
            'title': r['标题'], 'btype': r['建筑类型'],
        })
    # 同名小区可能跨板块，合并到挂牌数最多的板块
    merged = defaultdict(list)
    for (name, dist, board), items in by.items():
        merged[name].append((dist, board, items))
    result = []
    for name, groups in merged.items():
        groups.sort(key=lambda x: -len(x[2]))
        dist, board, items = groups[0]
        prices = sorted(x['price'] for x in items)
        areas = sorted(x['area'] for x in items)
        totals = sorted(x['total'] for x in items)
        years = [int(float(x['year'])) for x in items if x['year'] and float(x['year']) > 1900]
        tag_counter = defaultdict(int)
        layout_counter = defaultdict(int)
        for x in items:
            for t in (x['tags'] or '').split(','):
                if t:
                    tag_counter[t] += 1
            if x['layout']:
                layout_counter[x['layout']] += 1
        samples = sorted(items, key=lambda x: x['price'])[:6]
        result.append({
            'name': name, 'district': dist, 'board': board,
            'n': len(items), 'price': int(statistics.median(prices)),
            'p25': int(prices[len(prices) // 4]), 'p75': int(prices[len(prices) * 3 // 4]),
            'minPrice': int(prices[0]), 'maxPrice': int(prices[-1]),
            'avgArea': round(statistics.median(areas), 1),
            'avgTotal': round(statistics.median(totals), 1),
            'avgYear': int(statistics.median(years)) if years else None,
            'topTags': [t for t, _ in sorted(tag_counter.items(), key=lambda x: -x[1])[:5]],
            'topLayouts': [t for t, _ in sorted(layout_counter.items(), key=lambda x: -x[1])[:4]],
            'samples': [{
                'layout': x['layout'], 'area': x['area'], 'price': int(x['price']),
                'total': round(x['total'], 1), 'orient': x['orientation'],
                'floor': x['floor'], 'deco': x['deco'], 'year': x['year'],
            } for x in samples],
        })
    result.sort(key=lambda x: -x['n'])
    return result


# 常见片区/地标锚点（GCJ-02），用于公开地址中未出现地铁站名的楼盘近似定位
PLACE_ANCHORS = {
    '亦庄': (116.5060, 39.7950), '亦庄西区': (116.4890, 39.8030), '亦庄东区': (116.5320, 39.7920),
    '望京': (116.4700, 39.9960), '国贸': (116.4610, 39.9090), '东坝': (116.5300, 39.9780),
    '北苑': (116.4180, 40.0300), '来广营': (116.4400, 40.0360), '亚运村': (116.4040, 40.0040),
    '温榆河': (116.4750, 40.0550), '首钢园': (116.1950, 39.9170), '古城': (116.1860, 39.9060),
    '八角': (116.2100, 39.9100), '苹果园': (116.1920, 39.9280), '新宫': (116.4000, 39.8220),
    '大瓦窑': (116.3100, 39.8500), '郭公庄': (116.3400, 39.8380), '西四环': (116.2860, 39.8720),
    '花乡': (116.3200, 39.8200), '长阳': (116.2300, 39.7550), '良乡': (116.1400, 39.7350),
    '阎村': (116.1100, 39.7200), '广阳城': (116.1800, 39.7600), '北七家': (116.4000, 40.0900),
    '回龙观': (116.3400, 40.0750), '霍营': (116.3520, 40.0750), '东小口': (116.3650, 40.0700),
    '未来科学城': (116.4150, 40.1000), '立汤路': (116.4000, 40.0600), '小汤山': (116.3800, 40.1500),
    '后沙峪': (116.5700, 40.1300), '天竺': (116.5900, 40.0800), '中央别墅区': (116.5600, 40.1100),
    '马坡': (116.6000, 40.1700), '仁和': (116.6500, 40.1300), '李桥': (116.6800, 40.1200),
    '宋庄': (116.6900, 39.9500), '张家湾': (116.6800, 39.8600), '运河商务区': (116.6650, 39.9100),
    '北运河东': (116.6750, 39.9100), '永顺': (116.6500, 39.9300), '徐宋路': (116.6850, 39.9450),
    '马连洼': (116.2725, 40.0326), '西北旺': (116.2579, 40.0487), '海淀南路': (116.3100, 39.9780),
    '中关村': (116.3165, 39.9840), '义和庄': (116.3350, 39.7600), '西红门': (116.3400, 39.7900),
    '大兴新城': (116.3300, 39.7300), '礼贤': (116.4100, 39.6400), '瀛海': (116.3800, 39.7800),
    '密云城区': (116.8430, 40.3780), '怀柔城区': (116.6320, 40.3160), '平谷城区': (117.0940, 40.1340),
    '延庆城区': (115.9750, 40.4560), '昌平县城': (116.2310, 40.2200), '门头沟城区': (116.1040, 39.9400),
    '房山城关': (116.0400, 39.7700), '燕山': (116.0200, 39.7200), '潭柘寺': (116.0800, 39.9000),
    '永定': (116.1200, 39.9400), '顺义城区': (116.6530, 40.1280), '通州城区': (116.6600, 39.9020),
    '朝阳北路': (116.5400, 39.9300), '黄杉木店': (116.5400, 39.9350), '霄云路': (116.4600, 39.9600),
    '亮马': (116.4700, 39.9500), '辛庄': (116.4800, 39.9850), '酒仙桥': (116.4900, 39.9800),
    '国展': (116.5700, 40.0800), '北关': (116.6611, 39.9180), '副中心': (116.6900, 39.9050),
}


def make_locator(board_coords, district_centers, station_geo, district_anchors):
    """返回一个定位函数，统一为小区/新盘赋予坐标与来源说明"""
    board_names = sorted(board_coords.keys(), key=len, reverse=True)
    station_names = sorted([s for s in station_geo if len(s) >= 2], key=len, reverse=True)
    district_names = sorted(district_centers.keys(), key=len, reverse=True)
    place_names = sorted(PLACE_ANCHORS.keys(), key=len, reverse=True)
    dir_words = ['西南', '西北', '东南', '东北', '南', '北', '东', '西']

    def parse_offset(text, base_lng, base_lat, seed):
        """从「XX站西南约1.2公里」抽取方位与距离"""
        m = re.search(r'(?:西南|西北|东南|东北|南|北|东|西)\s*(?:侧|面|约|向)?\s*(\d+(?:\.\d+)?)\s*(公里|千米|米|km|m)', text, re.I)
        dist_km = 0.0
        if m:
            v = float(m.group(1))
            dist_km = v if m.group(2).lower() in ('公里', '千米', 'km') else v / 1000.0
        dist_km = min(max(dist_km, 0.08), 3.0)
        direction = next((w for w in dir_words if w in text), '')
        dx = (1 if '东' in direction else -1 if '西' in direction else 0)
        dy = (1 if '北' in direction else -1 if '南' in direction else 0)
        if not dx and not dy:
            dx = math.cos(hash01(seed + '#d') * math.pi * 2)
            dy = math.sin(hash01(seed + '#d') * math.pi * 2)
        else:
            norm = math.hypot(dx, dy)
            dx, dy = dx / norm, dy / norm
        # 北京纬度约 40°：1°纬度≈111km，1°经度≈85km
        return base_lng + dx * dist_km / 85.0, base_lat + dy * dist_km / 111.0

    def nearby_stations(lng, lat, k=3):
        near = sorted(((haversine(lng, lat, p[0], p[1]), n) for n, p in station_geo.items()), key=lambda x: x[0])[:k]
        return [{'name': n, 'km': round(d, 2)} for d, n in near]

    def locate(name, district, board=None, address='', seed=None):
        seed = seed or name
        text = (address or '') + ' ' + (board or '')
        # 1) 明确地址含地铁站 + 方位距离
        for sn in station_names:
            if sn in text or (sn + '站') in text:
                p = station_geo[sn]
                if re.search(r'\d+(?:\.\d+)?\s*(公里|千米|米|km|m)', text, re.I):
                    lng, lat = parse_offset(text, p[0], p[1], seed)
                    src = f'地铁地址推算 · {sn}站'
                else:
                    lng, lat = jitter(p[0], p[1], 0.0018, seed)
                    src = f'邻近地铁站锚点 · {sn}站'
                return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': src,
                        'anchor': sn, 'nearbyStations': nearby_stations(lng, lat)}
        # 2) 板块锚点
        target_board = board if board in board_coords else next((b for b in board_names if b in text), None)
        if target_board:
            p = board_coords[target_board]
            lng, lat = jitter(p[0], p[1], 0.0022, seed)
            return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': f'板块内近似定位 · {target_board}',
                    'anchor': target_board, 'nearbyStations': nearby_stations(lng, lat)}
        # 2b) 公开地址中的片区/地标锚点
        full_text = (address or '') + ' ' + name
        place = next((pl for pl in place_names if pl in full_text), None)
        if place:
            p = PLACE_ANCHORS[place]
            if re.search(r'\d+(?:\.\d+)?\s*(公里|千米|米|km|m)', text, re.I):
                lng, lat = parse_offset(text, p[0], p[1], seed)
            else:
                lng, lat = jitter(p[0], p[1], 0.0035, seed)
            return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': f'片区地址推算 · {place}',
                    'anchor': place, 'nearbyStations': nearby_stations(lng, lat)}
        # 3) 名称含地铁站 / 行政区代表点
        for sn in station_names:
            if len(sn) >= 3 and sn in name:
                p = station_geo[sn]
                lng, lat = jitter(p[0], p[1], 0.0016, seed)
                return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': f'名称含地铁站 · {sn}站',
                        'anchor': sn, 'nearbyStations': nearby_stations(lng, lat)}
        for dn in district_names:
            if dn[:-1] in name and dn[:-1] not in ('北京',):
                district = dn
                break
        anchors = district_anchors.get(district)
        if anchors:
            idx = int(hash01(seed + '#idx') * len(anchors))
            p = anchors[idx]
            lng, lat = jitter(p[0], p[1], 0.008, seed)
            return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': f'区级近似定位 · {district}',
                    'anchor': district, 'nearbyStations': nearby_stations(lng, lat)}
        p = district_centers.get(district, (116.40, 39.91))
        radius = 0.012 if district in ('东城区', '西城区') else 0.024
        lng, lat = jitter(p[0], p[1], radius, seed)
        return {'lng': round(lng, 5), 'lat': round(lat, 5), 'locSource': f'区级近似定位 · {district}',
                'anchor': district, 'nearbyStations': nearby_stations(lng, lat)}

    return locate
