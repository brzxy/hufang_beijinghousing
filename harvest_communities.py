# -*- coding: utf-8 -*-
"""低频采集安居客北京各区真实小区名录（名称、地址、GCJ-02坐标、挂牌均价）。
断点续采：结果逐条写入 data/aj_communities.jsonl，遇风控自动退避退出。
"""
import json
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = f'{BASE}/data/aj_communities.jsonl'
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
PINS = {
    '朝阳区': 'chaoyang', '海淀区': 'haidian', '昌平区': 'changping', '丰台区': 'fengtai',
    '大兴区': 'daxing', '通州区': 'tongzhou', '房山区': 'fangshan', '顺义区': 'shunyi',
    '西城区': 'xicheng', '东城区': 'dongchenga', '密云区': 'miyun', '石景山区': 'shijingshan',
    '怀柔区': 'huairou', '门头沟区': 'mentougou', '延庆区': 'yanqing', '平谷区': 'pinggua',
}
MAX_PAGES = 6
DELAY = 2.6
MAX_SECONDS = 260

NODE_PARSE = r"""
const fs=require('fs'),vm=require('vm');
let s=fs.readFileSync(process.argv[2],'utf8');
let i=s.indexOf('window.__NUXT__=');
if(i<0){console.log('[]');process.exit(0)}
let j=s.indexOf('</script>',i);
const ctx={window:{}};
try{vm.runInNewContext(s.slice(i,j).trim(),ctx,{timeout:3000});}catch(e){console.log('[]');process.exit(0)}
const d=ctx.window.__NUXT__&&ctx.window.__NUXT__.data&&ctx.window.__NUXT__.data[0];
if(!d||!d.communityListData){console.log('[]');process.exit(0)}
console.log(JSON.stringify(d.communityListData.communities.map(c=>{
  const b=c.base||{},p=c.priceInfo||{},e=c.extend||{},pi=c.propInfo||{};
  return {id:b.id,name:b.name,district:b.areaName,board:b.tradingAreaName,address:b.address,
    lng:parseFloat(b.lng),lat:parseFloat(b.lat),price:parseInt(p.price||0),
    change:parseFloat(p.monthChange||0),saleNum:parseInt(pi.saleNum||0),rentNum:parseInt(pi.rentNum||0),
    year:parseInt(e.completionTime||0),buildType:b.buildTypeStr||'',tags:(b.tags||[]).slice(0,4)};
})));
"""


def fetch_page(slug, page):
    url = f'https://m.anjuke.com/bj/community/{slug}/' + (f'p{page}/' if page > 1 else '')
    html_path = f'{BASE}/data/_harvest.html'
    subprocess.run(['curl', '-sL', '--compressed', '--max-time', '12', '-A', UA, url, '-o', html_path],
                   capture_output=True)
    raw = open(html_path, encoding='utf-8', errors='ignore').read()
    if 'window.__NUXT__' not in raw:
        return None
    res = subprocess.run(['node', '-e', NODE_PARSE, html_path], capture_output=True, text=True)
    try:
        return json.loads(res.stdout)
    except Exception:
        return None


def main():
    seen = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding='utf-8'):
            try:
                seen.add(json.loads(line)['id'])
            except Exception:
                pass
    start = time.time()
    added = 0
    blocked = 0
    for name, slug in PINS.items():
        if time.time() - start > MAX_SECONDS:
            break
        for page in range(1, MAX_PAGES + 1):
            if time.time() - start > MAX_SECONDS:
                break
            rows = fetch_page(slug, page)
            if rows is None:
                blocked += 1
                print(f'[blocked] {name} p{page}', flush=True)
                if blocked >= 2:
                    print('stop to avoid anti-bot', flush=True)
                    return
                time.sleep(30)
                rows = fetch_page(slug, page)
                if rows is None:
                    return
            blocked = 0
            with open(OUT, 'a', encoding='utf-8') as f:
                for c in rows:
                    if not c.get('id') or c['id'] in seen:
                        continue
                    if not (c.get('lng') and c.get('lat') and c.get('price')):
                        continue
                    seen.add(c['id'])
                    f.write(json.dumps(c, ensure_ascii=False) + '\n')
                    added += 1
            print(f'{name} p{page}: +{len(rows)} total={len(seen)}', flush=True)
            time.sleep(DELAY)
    print(f'DONE added={added} unique={len(seen)} seconds={int(time.time()-start)}', flush=True)


if __name__ == '__main__':
    main()
