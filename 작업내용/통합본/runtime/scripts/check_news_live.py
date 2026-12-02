"""Run with START.cmd already open. Calls real upstream through local API; does not substitute fixtures."""
import concurrent.futures as cf
import json
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode
import sys
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8010'
team=json.loads((ROOT/'frontend/src/data/generated/teamBrowse.json').read_text(encoding='utf-8'))
games={g['app']:g for g in team['games']}
def read(url,timeout=25):
    with urlopen(Request(url,headers={'User-Agent':'RecomEngine-Live-Check/1.0'}),timeout=timeout) as res:return res.read(),res.headers.get('Content-Type','')
def api(path,**q):return json.loads(read(BASE+path+'?'+urlencode(q),60)[0])
def image_check(url):
    if not url:return 'no URL'
    if url.startswith('/'):url=BASE+url
    if not url.startswith(('https://',BASE+'/')):return 'unsupported URL'
    try:
        data,typ=read(url,15);return 'OK' if data and typ.startswith('image/') else 'not an image response'
    except Exception as exc:return f'FAILED: {type(exc).__name__}'
def check(app,items):
    g=games.get(app);route='game/'+g['id'] if g else 'rank-game/'+str(app);key=g['id'] if g else 'steam-'+str(app)
    result={'app':app,'route':'#/'+route,'title':g['title'] if g else items[0]['title'],'categories':[x['_kind'] for x in items]}
    result['team_details']=bool(g and team['details'].get(g['id']))
    try:
        d=api('/api/steam/details',game=key)['details'];result['steam_details']='OK' if d.get('name') else 'missing name';result['fields']={k:bool(d.get(k)) for k in ('description','genres','developers','releaseDate','os','minimum','recommended')};result['image']=image_check(d.get('header') or next((x.get('image') for x in items if x.get('image')),None))
    except Exception as exc:result['steam_details']=f'FAILED: {type(exc).__name__}';result['image']=image_check(next((x.get('image') for x in items if x.get('image')),None))
    return result
try:
    r=api('/api/market',section='news');data=r['data']
except Exception as e:
    print('Live news API unavailable:',e);sys.exit(1)
byapp={}
for k in ('news','newReleases','sales'):
    print(k,len(data[k]))
    for x in data[k]:byapp.setdefault(int(x['app']),[]).append({**x,'_kind':k})
with cf.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(lambda pair:check(*pair),byapp.items()))
output={'updatedAt':r['updatedAt'],'counts':{k:len(data[k]) for k in ('news','newReleases','sales')},'games':results};p=ROOT.parent/'뉴스_실데이터_검증결과.json';p.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8');print('Details OK:',sum(x['steam_details']=='OK' for x in results),'/',len(results));print('Image HTTP OK:',sum(x['image']=='OK' for x in results),'/',len(results));print(p)
sys.exit(0 if results and all(x['steam_details']=='OK' and x['image']=='OK' for x in results) else 2)
