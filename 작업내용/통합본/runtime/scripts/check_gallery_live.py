"""Read-only audit of all team detail routes and image URLs via local server (START.cmd).
No fixture substitution; external images are checked with a real GET. Limit requests with --limit or --app.
"""
import argparse, concurrent.futures as cf, json, time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8010'
DATA=ROOT/'frontend/src/data/generated'

def read_json(p):return json.loads(p.read_text(encoding='utf-8'))

def read(url,timeout=25):
    with urlopen(Request(url,headers={'User-Agent':'RecomEngine-Gallery-Audit/1.0','Accept':'application/json'}),timeout=timeout) as r:return json.load(r)

def safe(url):
    if url.startswith('/assets/'):return BASE+url
    p=urlsplit(url);h=p.hostname or ''
    if p.scheme=='https' and not p.username and not p.password and any(h==d or h.endswith('.'+d) for d in ('steamstatic.com','akamaihd.net','igdb.com','steampowered.com','steamcontent.com','steamusercontent.com')):return url
    return None

def check_image(url):
    target=safe(url)
    if not target:return {'status':'unsupported_host'}
    for attempt in range(2):
        try:
            # Range is optional; read only the signature, not the entire large image.
            with urlopen(Request(target,headers={'User-Agent':'RecomEngine-Gallery-Audit/1.0','Accept':'image/*','Range':'bytes=0-4095'}),timeout=15) as r:
                body=r.read(4096);typ=r.headers.get_content_type()
                valid=body[:3]==b'\xff\xd8\xff' or body.startswith(b'\x89PNG\r\n\x1a\n') or body.startswith((b'GIF87a',b'GIF89a')) or (body.startswith(b'RIFF') and body[8:12]==b'WEBP') or (typ=='image/svg+xml' and b'<svg' in body) or (len(body)>12 and body[4:8]==b'ftyp' and typ.startswith('image/'))
                return {'status':'ok' if valid and typ.startswith('image/') else 'not_image','http':r.status,'type':typ}
        except Exception as e:
            if attempt==0:time.sleep(1);continue
            return {'status':'failed','error':type(e).__name__,'http':getattr(e,'code',None)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--limit',type=int);p.add_argument('--app',type=int);p.add_argument('--workers',type=int,default=3,choices=(1,2,3,4));args=p.parse_args()
    try:read(BASE+'/healthz')
    except Exception:print('START.cmd를 먼저 실행하세요.');return 1
    team=read_json(DATA/'teamBrowse.json');stored=read_json(DATA/'teamGallery.json');existing=read_json(DATA/'gameDetails.json');games=team['games'];
    if args.app:games=[g for g in games if g['app']==args.app]
    if args.limit is not None:games=games[:max(0,args.limit)]
    if not games:print('검사할 게임이 없습니다.');return 1
    result=[];all_urls=set()
    for i,g in enumerate(games,1):
        gid=g['id'];entry={'app':g['app'],'id':gid,'title':g['title'],'route':BASE+'/#/game/'+gid}
        saved=stored[gid];entry['stored_count']=len(saved);live=[]
        try:
            detail=read(BASE+'/api/steam/details?'+urlencode({'game':gid}),timeout=45)['details']
            live=detail.get('screenshots') or [];entry['live_api']='ok';entry['live_screenshots']=len(live);entry['detail_fields']={k:bool(detail.get(k)) for k in ('name','description','header','genres','releaseDate')}
            if detail.get('header'):live=[*live,{'src':detail['header']}]
        except Exception as e:entry['live_api']='failed';entry['error']=type(e).__name__;entry['live_screenshots']=None
        refs=[*saved,*live];entry['urls']=sorted({x[k] for x in refs for k in ('src','thumb','source') if isinstance(x.get(k),str) and x[k]})
        all_urls.update(entry['urls']);result.append(entry)
        if i%10==0 or i==len(games):print(f'API {i}/{len(games)}',flush=True)
        time.sleep(.35)
    images={}
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(check_image,url):url for url in sorted(all_urls)}
        for i,f in enumerate(cf.as_completed(futures),1):
            images[futures[f]]=f.result()
            if i%50==0 or i==len(futures):print(f'IMAGE {i}/{len(futures)}',flush=True)
    for r in result:r['failed_urls']=[u for u in r['urls'] if images[u]['status']!='ok']
    summary={'games':len(result),'live_api_ok':sum(r['live_api']=='ok' for r in result),'unique_urls':len(images),'image_ok':sum(v['status']=='ok' for v in images.values()),'games_with_failed_urls':sum(bool(r['failed_urls']) for r in result)}
    path=ROOT.parent/'GALLERY_LIVE_RESULT.json';path.write_text(json.dumps({'summary':summary,'games':result,'images':images},ensure_ascii=False,indent=2),encoding='utf-8');print(summary);print(path)
    return 0 if summary['games']==summary['live_api_ok'] and summary['unique_urls']==summary['image_ok'] else 2
if __name__=='__main__':raise SystemExit(main())
