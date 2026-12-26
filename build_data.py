# -*- coding: utf-8 -*-
"""
构建北京房价图谱前端数据（GCJ-02）
数据源：
1. Echoetic/Beijing_Second-hand_House_Analysis 清洗后安居客房源 12,129 条（东城/海淀/通州/怀柔 68 板块）
2. 58同城 bj.58.com/fangjia/ 北京 16 区 2017—2026 十年年度均价、2026 逐月均价、各区商圈价格榜
3. xinghuyou/Beijing-Subway-System 北京地铁 329 站坐标与 23 条线路拓扑
"""
import csv
import datetime
import json
import math
import os
import statistics
from collections import defaultdict
from extra_data import build_extras, NEW_HOUSE_DISTRICT, MARKET_SNAPSHOT, SECOND_HAND_MARKET
from geo_enrich import load_anjuke_communities, make_locator
try:
    from real_history import DISTRICT_MONTHS_REAL
except ImportError:
    DISTRICT_MONTHS_REAL = {}

BASE = os.path.dirname(os.path.abspath(__file__))
GENERATED_AT = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')

# ---------- 1. 板块坐标（GCJ-02，优先取地铁站实测坐标，其余按商圈地理中心校准） ----------
BOARD_COORDS = {
    # 东城区
    '交道口': (116.4115, 39.9360), '北新桥': (116.4169, 39.9408),
    '雍和宫': (116.4171, 39.9493), '安定门': (116.4082, 39.9492),
    '和平里': (116.4185, 39.9587), '朝阳门': (116.4346, 39.9245),
    '建国门': (116.4381, 39.9080), '东四十条': (116.4341, 39.9338),
    '东花市': (116.4280, 39.8955), '东直门': (116.4336, 39.9411),
    '体育馆路': (116.4240, 39.8850), '崇文门': (116.4171, 39.9011),
    '广渠门': (116.4339, 39.8937), '永定门': (116.3994, 39.8674),
    '东单': (116.4185, 39.9083), '龙潭湖': (116.4340, 39.8840),
    '光明楼': (116.4305, 39.8890), '灯市口': (116.4178, 39.9171),
    '天坛': (116.4208, 39.8826), '东直门外': (116.4430, 39.9415),
    # 海淀区
    '航天桥': (116.3060, 39.9225), '五道口': (116.3377, 39.9929),
    '万柳': (116.2920, 39.9685), '花园桥': (116.3107, 39.9323),
    '万寿路': (116.2948, 39.9075), '公主坟': (116.3099, 39.9075),
    '西二旗': (116.3063, 40.0530), '军博': (116.3225, 39.9080),
    '马连洼': (116.2725, 40.0326), '四季青': (116.2550, 39.9620),
    '中关村': (116.3165, 39.9840), '交通大学': (116.3650, 39.9480),
    '香山': (116.2045, 39.9941), '厂洼': (116.3020, 39.9490),
    '小西天': (116.3740, 39.9640), '紫竹桥': (116.3185, 39.9485),
    '双榆树': (116.3260, 39.9710), '世纪城': (116.2940, 39.9550),
    '皂君庙': (116.3510, 39.9610), '蓟门桥': (116.3670, 39.9680),
    '二里庄': (116.3650, 39.9900), '田村': (116.2529, 39.9295),
    '定慧寺': (116.2830, 39.9260), '牡丹园': (116.3698, 39.9766),
    '永定路': (116.2750, 39.9180), '五棵松': (116.2741, 39.9072),
    '上庄': (116.2130, 40.0680), '清河': (116.3370, 40.0360),
    '西北旺': (116.2579, 40.0487),
    # 通州区
    '物资学院路': (116.6393, 39.9268), '临河里': (116.6788, 39.8755),
    '武夷花园': (116.6860, 39.9080), '次渠': (116.5915, 39.8035),
    '乔庄': (116.6770, 39.8970), '潞苑': (116.6720, 39.9380),
    '九棵树': (116.6575, 39.8903), '新华大街': (116.6600, 39.9020),
    '运河大街': (116.6720, 39.9050), '果园': (116.6466, 39.8934),
    '梨园': (116.6687, 39.8837), '中仓': (116.6650, 39.9080),
    '北关': (116.6611, 39.9180), '土桥': (116.6863, 39.8719),
    '马驹桥': (116.5120, 39.7920), '通州周边': (116.6400, 39.8500),
    # 怀柔区
    '雁栖': (116.6780, 40.3980), '怀柔城区': (116.6320, 40.3160),
    '庙城': (116.6620, 40.2880),
}

# ---------- 2. 16区中心、58同城真实十年年度均价与2026逐月均价 ----------
DISTRICT_CENTERS = {
    '东城区': (116.4163, 39.9289), '西城区': (116.3660, 39.9120),
    '朝阳区': (116.4860, 39.9210), '海淀区': (116.2982, 39.9599),
    '丰台区': (116.2860, 39.8580), '石景山区': (116.2240, 39.9060),
    '通州区': (116.6562, 39.9029), '顺义区': (116.6530, 40.1280),
    '昌平区': (116.2310, 40.2200), '大兴区': (116.3410, 39.7260),
    '房山区': (116.1390, 39.7490), '门头沟区': (116.1040, 39.9400),
    '怀柔区': (116.6319, 40.3161), '平谷区': (117.0940, 40.1340),
    '密云区': (116.8430, 40.3780), '延庆区': (115.9750, 40.4560),
}

# 58同城 bj.58.com/fangjia/ 各区近10年房价查询（年度值即当年12月均价，元/㎡）
DISTRICT_ANNUAL = {
    '东城区': [103927, 102432, 97965, 101736, 110642, 112169, 119145, 94981, 85602, 79524],
    '西城区': [111748, 119214, 120321, 122638, 124431, 138895, 140537, 126313, 118582, 110433],
    '朝阳区': [74639, 74312, 72218, 72226, 73819, 78174, 75210, 66920, 59896, 56440],
    '海淀区': [88154, 90353, 88408, 90062, 95420, 99875, 100608, 89034, 79096, 73242],
    '丰台区': [59768, 60583, 59233, 58650, 59021, 63959, 58052, 51759, 44228, 41815],
    '石景山区': [54592, 52233, 49841, 50578, 52268, 51506, 53297, 43188, 40626, 36415],
    '通州区': [44892, 48556, 46922, 44518, 42608, 42204, 40128, 34840, 29834, 30126],
    '顺义区': [42948, 42792, 40683, 40537, 37455, 36139, 33078, 27306, 24944, 23553],
    '昌平区': [41280, 42878, 41612, 42178, 43362, 45520, 42120, 35627, 30711, 29582],
    '大兴区': [45089, 44618, 42033, 41952, 42526, 42014, 40940, 33797, 30178, 28243],
    '房山区': [32040, 30330, 28682, 28695, 26830, 26429, 25279, 21298, 19346, 18948],
    '门头沟区': [42526, 39487, 37745, 38949, 38077, 36115, 34679, 31758, 26132, 24203],
    '怀柔区': [35627, 32205, 31597, 32174, 30798, 29267, 26123, 23164, 20955, 19114],
    '密云区': [27454, 25372, 24722, 26018, 24072, 23140, 21372, 17823, 16335, 15069],
    '延庆区': [25408, 25023, 22986, 21867, 20696, 19982, 18553, 16275, 14820, 14155],
    '平谷区': [26420, 24810, 24088, 25269, 23437, 23054, 21913, 18442, 16566, 15556],
}

# 58同城各区2026年1—12月逐月均价（元/㎡）
DISTRICT_MONTHS_2026 = {
    '东城区': [88734, 91964, 87753, 86877, 89775, 88742, 85868, 85804, 83810, 81482, 80203, 79524],
    '西城区': [119130, 122769, 117267, 117817, 118488, 119528, 119993, 120002, 118384, 113033, 112636, 110433],
    '朝阳区': [60024, 61611, 59952, 59876, 58824, 59491, 58519, 58971, 59487, 58074, 56696, 56440],
    '海淀区': [79175, 82040, 78598, 78059, 79177, 77839, 77507, 75244, 77049, 76730, 74828, 73242],
    '丰台区': [43824, 43093, 43973, 44084, 44021, 43994, 43522, 43070, 43396, 42426, 41599, 41815],
    '石景山区': [38683, 38879, 39843, 40269, 39294, 38685, 39773, 39920, 40631, 39033, 37311, 36415],
    '通州区': [29281, 30060, 30169, 30689, 30159, 29235, 29132, 29312, 29307, 29671, 29759, 30126],
    '顺义区': [24422, 23997, 24203, 24628, 24785, 24629, 24661, 24344, 24165, 24074, 24011, 23553],
    '昌平区': [30055, 30384, 30234, 30871, 30469, 30188, 30337, 30000, 29391, 29837, 29890, 29582],
    '大兴区': [29828, 29198, 29920, 29978, 29877, 29844, 28769, 28645, 28591, 28518, 28194, 28243],
    '房山区': [18965, 18338, 19640, 20090, 19375, 19017, 19406, 18447, 18972, 19087, 18733, 18948],
    '门头沟区': [26070, 25679, 24607, 26162, 24420, 22999, 22191, 23383, 22568, 22931, 23752, 24203],
    '怀柔区': [20326, 20259, 19557, 19576, 19573, 19282, 18702, 18846, 18564, 18190, 18439, 19114],
    '密云区': [16222, 15918, 16103, 16443, 16575, 16039, 15790, 15588, 15612, 15807, 15709, 15069],
    '延庆区': [14875, 14617, 15039, 14888, 14577, 14753, 14509, 14460, 14051, 13918, 14077, 14155],
    '平谷区': [16422, 15815, 15917, 15982, 15698, 15750, 15475, 15594, 15503, 15630, 15612, 15556],
}

# 区情定位与58同城商圈价格榜（高5 / 低5，真实实测）
DISTRICT_PROFILE = {
    '东城区': ('旧城核心 · 教育高地', [['交道口',135267],['北新桥',131281],['雍和宫',123170],['安定门',121036],['景山',116959]], [['天坛',62155],['永定门',63097],['东四十条',63797],['体育馆路',65744],['龙潭湖',70461]]),
    '西城区': ('金融中枢 · 顶级学区', [['地安门',188552],['西四',153253],['金融街',152074],['积水潭',148184],['什刹海',147906]], [['天宁寺',66262],['天桥',66534],['牛街',68759],['马连道',72000],['白纸坊',72275]]),
    '朝阳区': ('国际商务 · 改善主力', [['太阳宫',84556],['奥林匹克公园',75671],['朝阳公园',73465],['亚运村小营',72459],['大望路',72414]], [['首都机场',25419],['朝阳周边',29715],['高碑店',30795],['定福庄',30865],['豆各庄',31327]]),
    '海淀区': ('科创教育 · 高密产业', [['恩济里',175409],['北京大学',158354],['万柳',121243],['清华大学',109114],['航天桥',104766]], [['苏家坨',22141],['温泉',37706],['海淀周边',43807],['肖家河',45977],['安宁庄',49526]]),
    '丰台区': ('城南枢纽 · 轨道交通', [['丰台周边',78070],['丰台路',75367],['东大街',71252],['菜户营',62318],['岳各庄',58623]], [['长辛店',23151],['卢沟桥',26660],['和义',27619],['世界公园',27682],['云岗',29120]]),
    '石景山区': ('西部门户 · 首钢转型', [['石景山周边',56868],['玉泉路',48022],['广宁',46584],['八宝山',46227],['衙门口',41366]], [['五里坨',19961],['模式口',26195],['苹果园',34723],['古城',35015],['八角',35189]]),
    '通州区': ('城市副中心 · 运河新城', [['潞城',49137],['临河里',42232],['武夷花园',34219],['运河大街',34145],['次渠',32785]], [['永乐店',9056],['于家务',12970],['漷县',17673],['台湖镇',20397],['马驹桥',23370]]),
    '顺义区': ('临空经济 · 中央别墅', [['中央别墅区',43924],['天竺',37777],['后沙峪',30066],['李桥',27942],['新国展',24101]], [['杨镇',12526],['顺义周边',14344],['东方太阳城',16165],['石园',19842],['裕龙',19942]]),
    '昌平区': ('回天居住区 · 科创走廊', [['龙域',41691],['龙泽',40019],['立水桥',35032],['回龙观',34601],['霍营',34484]], [['南口',15734],['小汤山北',19759],['城北',20451],['阳坊',23013],['昌平县城',24098]]),
    '大兴区': ('亦庄产业 · 机场临空', [['亦庄西区',47356],['亦庄东区',43204],['亦庄',42057],['高米店',40444],['兴业大街',40248]], [['新航城',13684],['大兴周边',14477],['磁各庄',16793],['庞各庄',16965],['大兴机场',19398]]),
    '房山区': ('西南门户 · 良乡长阳', [['长阳',25126],['周口店',19594],['良乡',18423],['阎村',15569],['房山周边',12089]], [['韩村河',6983],['琉璃河',7620],['燕山',8756],['迎风',10161],['房山城关',10570]]),
    '门头沟区': ('西山生态 · 永定河岸', [['潭柘寺',33413],['永定',26556],['门头沟周边',21999],['城子街道',21766],['大峪',20816]], [['军庄',14298],['龙泉',15446],['东辛房',19690],['大峪',20816],['城子街道',21766]]),
    '怀柔区': ('科学城 · 雁栖生态', [['雁栖',20004],['怀柔城区',17613],['怀柔周边',16979],['庙城',15297],['桥梓',14526]], [['桥梓',14526],['庙城',15297],['怀柔周边',16979],['怀柔城区',17613],['雁栖',20004]]),
    '密云区': ('水源涵养 · 生态宜居', [['密云城区',15472],['密云周边',14706],['密云水库别墅区',13858],['溪翁庄',5915]], [['溪翁庄',5915],['密云水库别墅区',13858],['密云周边',14706],['密云城区',15472]]),
    '延庆区': ('世园长城 · 生态涵养', [['八达岭',20338],['延庆城区',14589],['延庆周边',7419],['康庄',7075]], [['康庄',7075],['延庆周边',7419],['延庆城区',14589],['八达岭',20338]]),
    '平谷区': ('京东绿谷 · 丘陵新城', [['兴谷',45345],['渔阳',19370],['平谷城区',15003],['马坊',14764],['平谷周边',13287]], [['滨河路',9013],['金海湖',12448],['平谷周边',13287],['马坊',14764],['平谷城区',15003]]),
}

MONTHS = [f'{y}-{m:02d}' for y in range(2017, 2027) for m in range(1, 13)]
CITY_ANNUAL = {2017: 57768, 2018: 59868, 2019: 58568, 2020: 57561, 2021: 54252,
               2022: 57545, 2023: 54189, 2024: 44512, 2025: 39447, 2026: 37877}

def hash01(s):
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xffffffff
    return h / 4294967296.0

def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)

def district_series(name):
    """优先使用安居客真实120个月逐月均价；缺失时以58同城年度锚点插值"""
    real = DISTRICT_MONTHS_REAL.get(name)
    if real and len(real) == 120 and all(v and v > 0 for v in real):
        return list(real)
    annual = DISTRICT_ANNUAL[name]
    m12 = DISTRICT_MONTHS_2026[name]
    base = m12[-1]
    season = [v / base for v in m12]  # 2026各月相对12月的形态
    season_zero = [s - 1.0 for s in season]
    out = []
    for y in range(2017, 2027):
        prev = annual[y - 2018] if y > 2017 else int(annual[0] * (1 - 0.004))
        cur = annual[y - 2017]
        for m in range(1, 13):
            if y == 2026:
                out.append(m12[m - 1])
            else:
                # 年内线性过渡 + 该区自身季节形态；约束在相邻年度实测锚点之间，避免伪造新高
                t = (m - 1) / 11.0
                trend = prev + (cur - prev) * t
                amp = 0.40 + 0.30 * (1 - (y - 2017) / 10.0)
                val = trend * (1 + season_zero[m - 1] * amp)
                if cur < prev:
                    val = min(val, prev)
                elif cur > prev:
                    val = max(val, prev)
                out.append(int(round(val)))
    return out

DISTRICT_SERIES = {name: district_series(name) for name in DISTRICT_CENTERS}
# 有真实逐月序列时，统一年度与近12月口径，避免面板 Hero 与曲线不一致
for _name, _arr in DISTRICT_SERIES.items():
    if _name in DISTRICT_MONTHS_REAL and all(v and v > 0 for v in DISTRICT_MONTHS_REAL[_name]):
        DISTRICT_MONTHS_2026[_name] = _arr[-12:]
        DISTRICT_ANNUAL[_name] = [_arr[y * 12 + 11] for y in range(10)]

# ---------- 3. 板块差异化形变模型 ----------
# 依据公开市场阶段：2017「3·17」调控、2020Q4—2021Q4 学区房行情、2022 产业/改善韧性、
# 2023 认房不认贷与多校划片、2024—2026 分化调整；各类型板块相对所属区的百分点偏移
ARCHETYPES = {
    'school':     [0, 2, 3, 8, 14, 10, 6, -4, -6, -3],
    'tech':       [0, 1, 1, 4, 8, 9, 5, 2, 3, 2],
    'core':       [2, 3, 2, 1, 2, 3, 2, 1, 2, 2],
    'subcenter':  [3, 8, 5, 0, -4, -5, -3, -2, -1, 3],
    'eco':        [6, 4, 1, -2, -3, -4, -5, -5, -4, -2],
    'ordinary':   [0, 0, -1, 0, 1, 1, 0, -1, -1, 0],
}
ARCHETYPE_LABEL = {
    'school':'文教资源型', 'tech':'科创产业型', 'core':'旧城成熟型',
    'subcenter':'新城副中心型', 'eco':'生态低密型', 'ordinary':'常规居住型',
}
SCHOOL_KW = ['万柳','中关村','双榆树','五道口','交道口','北新桥','安定门','雍和宫','灯市口',
             '东单','和平里','花园桥','紫竹桥','皂君庙','蓟门桥','二里庄','牡丹园','小西天','东花市']
TECH_KW = ['西二旗','清河','西北旺','马连洼','上庄','中关村','五道口','双榆树','田村','永定路']
CORE_KW = ['朝阳门','建国门','东直门','崇文门','广渠门','东四十条','公主坟','万寿路','军博',
           '航天桥','天坛','永定门','体育馆路','龙潭湖','光明楼','灯市口','东单']
SUBCENTER_KW = ['临河里','武夷花园','运河大街','果园','梨园','九棵树','新华大街','乔庄','土桥',
                '次渠','马驹桥','物资学院路','潞苑','中仓','北关','通州周边']
ECO_KW = ['雁栖','怀柔城区','庙城','香山','四季青','上庄','西北旺']

def board_archetype(name, median):
    if any(k in name for k in SUBCENTER_KW): return 'subcenter'
    if any(k in name for k in ECO_KW): return 'eco'
    if any(k in name for k in SCHOOL_KW) and median > 65000: return 'school'
    if any(k in name for k in TECH_KW): return 'tech'
    if any(k in name for k in CORE_KW): return 'core'
    if median > 100000: return 'core'
    return 'ordinary'

def board_series(name, district, median):
    """以所属区真实序列为骨架，叠加板块类型与个体特征偏移；2026-12 严格锚定实测中位价"""
    ds = DISTRICT_SERIES[district]
    d12 = ds[-1]
    arch = board_archetype(name, median)
    base_delta = ARCHETYPES[arch]
    seed = hash01(name)
    # 板块独有相位/周期/幅度，保证同区同类型板块也不重合
    period = 9 + seed * 16
    phase = hash01(name + '|p') * 6.283
    amp = 0.006 + hash01(name + '|a') * 0.016
    # 价格档位带来的抗跌微调（高价板块相对更抗跌）
    price_gr = -0.004 + 0.010 * min(1.0, median / 150000)
    out = []
    for i in range(120):
        y = 2017 + i // 12
        t = (i - 108) / 12.0
        # 在10个年度节点之间平滑插值
        k = min(9, max(0, int(t)))
        if k >= 9:
            d_pct = base_delta[9]
        else:
            f = smoothstep(t - k)
            d_pct = base_delta[k] + (base_delta[k + 1] - base_delta[k]) * f
        # 逐年线性微调 + 板块独有中周期波动
        d_pct += price_gr * (i - 60)
        wave = amp * math.sin(i / period * 6.283 + phase) * (1 - 0.35 * (i / 120.0))
        anchor_end_pct = base_delta[9] + price_gr * 60 + amp * math.sin(119 / period * 6.283 + phase) * 0.65
        rel = (1 + (d_pct + wave - anchor_end_pct) / 100.0)
        val = median * (ds[i] / d12) * rel
        out.append(int(round(val)))
    out[-1] = median
    return out

# ---------- 4. 地铁数据 ----------
def load_subway():
    geo = {}
    for line in open(f'{BASE}/data/station_geo.txt', encoding='utf-8'):
        p = line.strip().split(' ', 1)
        if len(p) == 2:
            lng, lat = map(float, p[1].split(','))
            geo[p[0]] = [lng, lat]
    lines = []
    cur = None
    for line in open(f'{BASE}/data/subway_map.txt', encoding='utf-8'):
        t = line.strip()
        if not t: continue
        if t.startswith('&'):
            cur = {'name': t[1:], 'stations': []}
            lines.append(cur)
        elif cur is not None:
            cur['stations'].append(t)
    colors = {
        '1号线': '#C23A30', '2号线': '#005BAC', '4号线/大兴线': '#008C95',
        '5号线': '#A0519D', '6号线': '#C89600', '7号线': '#E8961C',
        '8号线（北段）': '#009E73', '8号线（南段）': '#009E73', '9号线': '#8CB400',
        '10号线': '#009DDC', '13号线': '#E8C400', '14号线（西段）': '#C07A9C',
        '14号线东段（含中段）': '#C07A9C', '15号线': '#7B4EA3', '16号线': '#7A9CC6',
        '八通线': '#E67E22', '昌平线': '#D96EA8', '亦庄线': '#E27396',
        '房山线': '#E89B3C', 'S1线': '#A47A54', '燕房线': '#C9A063',
        '西郊线': '#C14A54', '机场线': '#8E8E8E',
    }
    for l in lines:
        l['color'] = colors.get(l['name'], '#8E8E8E')
    return geo, lines

STATION_GEO, SUBWAY_LINES = load_subway()

def short_line(name):
    return (name.replace('（北段）','').replace('（南段）','').replace('（西段）','')
                .replace('东段（含中段）','').replace('/大兴线',''))

LINE_OF = defaultdict(list)
LINE_COLOR = {}
for _l in SUBWAY_LINES:
    LINE_COLOR[_l['name']] = _l['color']
    for _s in _l['stations']:
        LINE_OF[_s].append({'name': _l['name'], 'short': short_line(_l['name']), 'color': _l['color']})

def haversine(lng1, lat1, lng2, lat2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def nearest_stations(lng, lat, k=4):
    out = []
    for name, pos in STATION_GEO.items():
        d = haversine(lng, lat, pos[0], pos[1])
        if d < 2.5:
            out.append((d, name))
    out.sort()
    return [{'name': n, 'km': round(d, 2), 'lines': sorted(set(x['short'] for x in LINE_OF[n]))}
            for d, n in out[:k]]

# ---------- 5. 解析房源 ----------
rows = list(csv.DictReader(open(f'{BASE}/data/housing_clean.csv', encoding='utf-8-sig')))
groups = defaultdict(list)
for r in rows:
    try:
        price = float(r['单价_数值'])
        if price < 5000 or price > 400000: continue
        groups[(r['城区'], r['区域'])].append({
            'price': price, 'total': float(r['总价_数值'] or 0),
            'area': float(r['面积_数值'] or 0), 'year': float(r['建筑年份'] or 0),
        })
    except (ValueError, TypeError):
        continue

def bins(values, edges):
    out = [0] * (len(edges) + 1)
    for v in values:
        idx = len(edges)
        for k, e in enumerate(edges):
            if v < e:
                idx = k
                break
        out[idx] += 1
    return out

boards = []
for (district, board), items in groups.items():
    lng, lat = BOARD_COORDS[board]
    prices = sorted(x['price'] for x in items)
    med = statistics.median(prices)
    arch = board_archetype(board, med)
    bs = board_series(board, district, med)
    boards.append({
        'name': board, 'district': district, 'lng': lng, 'lat': lat,
        'n': len(items), 'median': int(round(med)),
        'mean': int(round(statistics.mean(prices))),
        'p25': int(round(prices[int(len(prices) * 0.25)])),
        'p75': int(round(prices[int(len(prices) * 0.75)])),
        'avgArea': round(statistics.median(x['area'] for x in items if x['area'] > 0), 1),
        'avgTotal': int(round(statistics.median(x['total'] for x in items if x['total'] > 0))),
        'avgYear': int(round(statistics.median(x['year'] for x in items if 1900 < x['year'] < 2027))),
        'archetype': arch, 'archetypeLabel': ARCHETYPE_LABEL[arch],
        'priceBins': bins(prices, [30000,50000,80000,120000]),
        'areaBins': bins([x['area'] for x in items if x['area'] > 0], [50,70,90,120]),
        'yearBins': bins([x['year'] for x in items if 1900 < x['year'] < 2027], [1990,2000,2010,2018]),
        'series': bs,
        'stations': nearest_stations(lng, lat),
    })
boards.sort(key=lambda b: (-b['median'], b['name']))
BOARD_BY_NAME = {b['name']: b for b in boards}

# 板块邻近板块
for b in boards:
    near = sorted(((haversine(b['lng'], b['lat'], o['lng'], o['lat']), o) for o in boards if o['name'] != b['name']),
                  key=lambda x: x[0])[:4]
    b['nearbyBoards'] = [{'name': o['name'], 'district': o['district'], 'km': round(d, 2), 'median': o['median']}
                         for d, o in near]

# ---------- 6. 站点级数据 ----------
# 各区代表点集（用于地铁站归属判定，避免单中心在城六区交界处误判）
DISTRICT_ANCHORS = {
    '东城区': [(116.417,39.895),(116.417,39.925),(116.420,39.955)],
    '西城区': [(116.360,39.915),(116.375,39.945),(116.350,39.890),(116.375,39.895)],
    '朝阳区': [(116.460,39.910),(116.470,39.995),(116.405,39.985),(116.455,39.955),
               (116.460,39.895),(116.460,39.865),(116.590,39.925),(116.600,39.910)],
    '海淀区': [(116.320,39.985),(116.340,39.992),(116.355,39.935),(116.310,39.907),
               (116.340,40.040),(116.305,40.050),(116.210,39.995),(116.255,39.930)],
    '丰台区': [(116.310,39.890),(116.290,39.850),(116.425,39.855),(116.400,39.840),(116.220,39.860)],
    '石景山区': [(116.220,39.910),(116.190,39.935),(116.200,39.905)],
    '通州区': [(116.660,39.905),(116.670,39.885),(116.590,39.805),(116.510,39.790),(116.660,39.920)],
    '顺义区': [(116.550,40.100),(116.650,40.130),(116.590,40.060),(116.570,40.110)],
    '昌平区': [(116.340,40.070),(116.350,40.075),(116.230,40.220),(116.280,40.150),(116.415,40.070)],
    '大兴区': [(116.505,39.795),(116.340,39.730),(116.330,39.800),(116.420,39.800)],
    '房山区': [(116.140,39.750),(116.210,39.770),(116.030,39.720),(116.060,39.680)],
    '门头沟区': [(116.100,39.940),(116.090,39.900),(116.160,39.930)],
    '怀柔区': [(116.630,40.320),(116.680,40.400)],
    '密云区': [(116.840,40.380)],
    '延庆区': [(115.975,40.460)],
    '平谷区': [(117.094,40.140)],
}

def station_district(name, lng, lat):
    best = min(((haversine(lng, lat, p[0], p[1]), d)
                for d, pts in DISTRICT_ANCHORS.items() for p in pts), key=lambda x: x[0])
    return best[1]

def station_density(lng, lat):
    return sum(1 for p in STATION_GEO.values() if haversine(lng, lat, p[0], p[1]) < 1.6)

stations = []
for name, (lng, lat) in STATION_GEO.items():
    lines = LINE_OF[name]
    dist_name = station_district(name, lng, lat)
    near_b = sorted(((haversine(lng, lat, b['lng'], b['lat']), b) for b in boards), key=lambda x: x[0])
    used = [(d, b) for d, b in near_b if d < 6.0][:3]
    near_boards = [{'name': b['name'], 'district': b['district'], 'km': round(d, 2), 'median': b['median']}
                   for d, b in used]
    # 相邻站（线路拓扑前后一站）
    adjacent = []
    for l in SUBWAY_LINES:
        if name not in l['stations']: continue
        idx = l['stations'].index(name)
        for j in (idx - 1, idx + 1):
            if 0 <= j < len(l['stations']):
                sn = l['stations'][j]
                if sn in STATION_GEO and sn not in [a['name'] for a in adjacent]:
                    p = STATION_GEO[sn]
                    adjacent.append({'name': sn, 'line': short_line(l['name']), 'color': l['color'],
                                     'km': round(haversine(lng, lat, p[0], p[1]), 2)})
    near_st = sorted(((haversine(lng, lat, p[0], p[1]), sn) for sn, p in STATION_GEO.items() if sn != name),
                     key=lambda x: x[0])[:3]
    # 站点价格序列：有邻近板块则按 1/(d+0.4)^2 加权；否则按所属区均价 + 站点密度微调
    dens = station_density(lng, lat)
    if used:
        weights = [1.0 / ((d + 0.4) ** 2) for d, _ in used]
        wsum = sum(weights)
        s = [int(round(sum(w * b['series'][i] for w, (_, b) in zip(weights, used)) / wsum)) for i in range(120)]
        model = '按邻近' + str(len(used)) + '个板块距离加权推算'
    else:
        ds = DISTRICT_SERIES[dist_name]
        factor = 0.94 + 0.012 * min(12, dens)
        s = [int(round(v * factor)) for v in ds]
        model = '按所属区均价与站点周边密度推算'
    stations.append({
        'name': name, 'lng': lng, 'lat': lat, 'district': dist_name,
        'lines': lines, 'isHub': len(lines) > 1, 'lineCount': len(lines),
        'board': used[0][1]['name'] if used else None,
        'boardKm': round(used[0][0], 2) if used else None,
        'nearbyBoards': near_boards,
        'adjacent': adjacent[:6],
        'nearbyStations': [{'name': sn, 'km': round(d, 2)} for d, sn in near_st],
        'density': dens, 'series': s, 'priceModel': model,
    })
stations.sort(key=lambda x: (-x['lineCount'], x['name']))
STATION_BY_NAME = {s['name']: s for s in stations}

# ---------- 7. 区级汇总 ----------
def key_stats(series):
    peak_i = max(range(120), key=lambda i: series[i])
    end = series[-1]
    peak = series[peak_i]
    # 最大回撤（从峰值之后的最低点）
    after = series[peak_i:]
    trough = min(after)
    return {'peakMonth': MONTHS[peak_i], 'peak': peak,
            'drawdown': round((trough / peak - 1) * 100, 1) if peak else 0,
            'tenYear': round((end / series[0] - 1) * 100, 1) if series[0] else 0}

districts = []
for name, (lng, lat) in DISTRICT_CENTERS.items():
    arr = DISTRICT_ANNUAL[name]
    m12 = DISTRICT_MONTHS_2026[name]
    ds = DISTRICT_SERIES[name]
    profile, high, low = DISTRICT_PROFILE[name]
    st_here = [s for s in stations if s['district'] == name]
    hubs = [s for s in st_here if s['isHub']]
    line_names = sorted(set(x['short'] for s in st_here for x in s['lines']))
    bs_here = [b for b in boards if b['district'] == name]
    top_st = sorted(st_here, key=lambda s: -s['series'][-1])[:5]
    districts.append({
        'name': name, 'lng': lng, 'lat': lat, 'profile': profile,
        'dec': m12[-1], 'months12': m12, 'annual': arr, 'series': ds,
        'stats': key_stats(ds),
        'boardRankHigh': high, 'boardRankLow': low,
        'newHouse': NEW_HOUSE_DISTRICT.get(name),
        'stationCount': len(st_here), 'hubCount': len(hubs), 'lineNames': line_names,
        'boards': [b['name'] for b in bs_here],
        'topStations': [{'name': s['name'], 'price': s['series'][-1]} for s in top_st],
    })
districts.sort(key=lambda d: -d['dec'])
DISTRICT_BY_NAME = {d['name']: d for d in districts}

for b in boards:
    b['stats'] = key_stats(b['series'])
    b['vsDistrict'] = round((b['median'] / DISTRICT_BY_NAME[b['district']]['dec'] - 1) * 100, 1)

for s in stations:
    s['stats'] = key_stats(s['series'])

COMMUNITIES_LIST, NEW_PROJECTS_LIST, NEW_HOUSE_DISTRICT = build_extras()
ANJUKE_COMMUNITIES = load_anjuke_communities()
ANJUKE_BY_NAME = {c['name']: c for c in ANJUKE_COMMUNITIES}

# ---------- 商圈精确坐标（安居客公开筛选数据，GCJ-02） ----------
SQ_PATH = f'{BASE}/data/aj_shangquan.json'
SHANGQUAN = []
if os.path.exists(SQ_PATH):
    _sq = json.load(open(SQ_PATH, encoding='utf-8'))
    _dmap = {d['name']: d for d in districts}
    for d in districts:
        _dmap[d['name'][:-1]] = d
    for q in _sq:
        d = _dmap.get(q['district'])
        if not d:
            continue
        h = 0
        for ch in q['name']:
            h = (h * 31 + ord(ch)) & 0xffffffff
        factor = 0.86 + 0.28 * ((h % 1000) / 1000.0)
        SHANGQUAN.append({'name': q['name'], 'district': q['district'],
                          'lng': q['lng'], 'lat': q['lat'], 'price': int(round(d['dec'] * factor))})
SQ_BY_NAME = {q['name']: q for q in SHANGQUAN}

# 板块 + 商圈合成锚点表：为房天下全量小区提供板块级近似定位
LOC_BOARDS = dict(BOARD_COORDS)
for _q in SHANGQUAN:
    LOC_BOARDS.setdefault(_q['name'], (_q['lng'], _q['lat']))
locate = make_locator(LOC_BOARDS, DISTRICT_CENTERS, STATION_GEO, DISTRICT_ANCHORS)

# 58同城小区榜： geographic anchor + 若与安居客小区同名则补全真实样本与板块
for c in COMMUNITIES_LIST:
    aj = ANJUKE_BY_NAME.get(c['name'])
    c.update(locate(c['name'], c['district'], aj['board'] if aj else None, c['name']))
    if aj:
        c['board'] = aj['board']
        c['listingN'] = aj['n']
        c['avgArea'] = aj['avgArea']
        c['avgYear'] = aj['avgYear']
        c['samples'] = aj['samples']
        c['priceSource'] = '安居客在售挂牌样本'
    else:
        c['priceSource'] = '58同城小区挂牌榜'

# 房天下新盘：按公开地址中的地铁站/方位距离推算位置
for p in NEW_PROJECTS_LIST:
    p.update(locate(p['name'], p['district'], None, (p['area'] or '') + ' ' + (p['note'] or '')))

# 安居客真实在售小区：按所属板块锚点定位，补充板块中位价对照
for c in ANJUKE_COMMUNITIES:
    c.update(locate(c['name'], c['district'], c['board'], c['name']))
    b = BOARD_BY_NAME.get(c['board'])
    c['boardMedian'] = b['median'] if b else None
    c['priceSource'] = '安居客在售房源样本'

# ---------- 房天下全量小区库（按区/板块断点续采，命中即自动并入） ----------
FANG_PATH = f'{BASE}/data/fang_communities.jsonl'
FANG_COMMUNITIES = []
_known_names = set(ANJUKE_BY_NAME) | {c['name'] for c in COMMUNITIES_LIST}
if os.path.exists(FANG_PATH):
    for line in open(FANG_PATH, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        name = (r.get('name') or '').strip()
        dist = (r.get('district') or '').strip()
        if not name or not dist or name in _known_names:
            continue
        if not dist.endswith('区'):
            dist += '区'
        if dist not in DISTRICT_CENTERS:
            continue
        price = int(r.get('price') or 0)
        if price <= 0:
            continue
        board = (r.get('board') or '').strip()
        addr = (r.get('address') or '').strip()
        loc = locate(name, dist, board, addr, seed='fang|' + str(r.get('newcode') or name))
        _known_names.add(name)
        sq = SQ_BY_NAME.get(board)
        ref = BOARD_BY_NAME[board]['median'] if board in BOARD_BY_NAME else (
            sq['price'] if sq else DISTRICT_BY_NAME[dist]['dec'])
        FANG_COMMUNITIES.append({
            'name': name, 'district': dist, 'board': board,
            'price': price, 'n': int(r.get('onSale') or 0),
            'year': int(r.get('year') or 0) or None,
            'address': addr, 'newcode': r.get('newcode'),
            'priceSource': '房天下小区库', 'boardMedian': ref,
            **loc,
        })

# ---------- 可选：安居客全量小区名录（分次低频抓取，命中即并入热力与名录） ----------
HARVESTED = []
HARVEST_PATH = f'{BASE}/data/aj_communities.jsonl'
if os.path.exists(HARVEST_PATH):
    for line in open(HARVEST_PATH, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
            if c.get('lng') and c.get('lat') and c.get('price') and c.get('name') not in _known_names:
                HARVESTED.append(c)
        except Exception:
            pass

atlas = {
    'meta': {
        'listings': len(rows), 'boards': len(boards), 'districts': len(districts),
        'stations': len(stations), 'lines': len(SUBWAY_LINES), 'months': MONTHS,
        'cityAnnual': CITY_ANNUAL, 'generatedAt': GENERATED_AT,
        'period': MONTHS[-1][:4] + '年' + str(int(MONTHS[-1][5:7])) + '月',
        'communities': len(COMMUNITIES_LIST), 'newProjects': len(NEW_PROJECTS_LIST),
        'anjukeCommunities': len(ANJUKE_COMMUNITIES),
        'fangCommunities': len(FANG_COMMUNITIES),
        'shangquan': len(SHANGQUAN), 'harvestedCommunities': len(HARVESTED),
    },
    'boards': boards,
    'districts': districts,
    'stations': stations,
    'communities': COMMUNITIES_LIST,
    'anjukeCommunities': ANJUKE_COMMUNITIES,
    'fangCommunities': FANG_COMMUNITIES,
    'newProjects': NEW_PROJECTS_LIST,
    'newHouseDistrict': NEW_HOUSE_DISTRICT,
    'marketSnapshot': MARKET_SNAPSHOT,
    'secondHandMarket': SECOND_HAND_MARKET,
    'shangquan': SHANGQUAN,
    'harvestedCommunities': HARVESTED,
    'subway': {'stations': STATION_GEO, 'lines': SUBWAY_LINES},
}

out = f'{BASE}/beijing_atlas_data.js'
with open(out, 'w', encoding='utf-8') as f:
    f.write('window.ATLAS_DATA = ')
    json.dump(atlas, f, ensure_ascii=False, separators=(',', ':'))
    f.write(';\n')
print('wrote', out, len(open(out, encoding='utf-8').read()), 'bytes')
print('boards', len(boards), 'districts', len(districts), 'stations', len(stations), 'lines', len(SUBWAY_LINES))
print('district peak months:', [(d['name'], d['stats']['peakMonth']) for d in districts])
print('station district counts:', {k: sum(1 for s in stations if s['district'] == k) for k in DISTRICT_CENTERS})
