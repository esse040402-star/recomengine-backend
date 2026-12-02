"""Rebuild the browse catalog and AppID-based coverage report from the local team export."""
import csv,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];ROOT=R.parent
sys.path.insert(0,str(ROOT/'RecomEngine3'))
from quick_survey.team_data import load,SOURCE
D=R/'frontend/src/data/generated'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,value):p.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def build():
    rows,games,details,assets,reviews=load()
    with SOURCE.open(encoding='utf-8-sig',newline='') as f:raw={int(x['steam_app_id']):x for x in csv.DictReader(f)}
    curated={x['app']:x for x in read(D/'catalog.json')}
    full=[];info={};images={};sums={};ids={}
    for key,g in games.items():
        app=g['app']; old=curated.get(app,{}); id=old.get('id',key)
        assert id not in ids.values();ids[app]=id
        full.append({**g,**old,'id':id,'steamGenres':g['steamGenres'],'name':g['name'],'aliases':[raw[app][k] for k in ['steam_name','steam_name_ko','igdb_name']]+[old.get('name','')]})
        info[id]=details[key];images[id]=assets[key];sums[id]=reviews[key]
    assert len(full)==len(rows)==len(raw)
    write(D/'teamBrowse.json',dict(games=full,details=info,assets=images,reviews=sums))
    old_details=read(D/'gameDetails.json')
    labels={'steam_header_image':'Steam 대표 이미지','steam_capsule_image':'Steam 캡슐 이미지','igdb_cover_image':'IGDB 커버','igdb_artwork_image':'IGDB 아트워크'}
    gallery={g['id']:[*(old_details.get(g['id'],{}).get('screenshots') or []),*[{'src':raw[g['app']][k],'alt':g['title']+' '+label} for k,label in labels.items() if raw[g['app']].get(k)]] for g in full}
    write(D/'teamGallery.json',gallery)
    p=R/'data/catalog_apps.json';m=read(p);m['games']={g['id']:{'app':g['app'],'title':g['title']} for g in full};write(p,m)
    snap=read(D/'marketSnapshot.json'); rr=snap['rankings'];assert len(rr)==len({r['app'] for r in rr})==100
    groups={'이름':['steam_name','steam_name_ko'],'소개':['steam_description','steam_short_description','igdb_summary'],'대표이미지':['steam_header_image','igdb_cover_image'],'장르':['steam_genres','igdb_genres'],'출시일':['steam_release_date','steam_release_date_text'],'개발사':['steam_developers','igdb_developers'],'IGDB ID':['igdb_id'],'리뷰 집계':['steam_review_total']}
    with (ROOT/'TOP100_AppID_대조.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['순위','Steam AppID','게임명','팀 자료','내부 경로',*groups])
        for r in rr:
            a=r['app'];x=raw.get(a,{});w.writerow([r['rank'],a,x.get('steam_name_ko') or r['name'],'있음' if x else '없음',('game/'+ids[a]) if x else ('rank-game/'+str(a)),*['있음' if any(x.get(k) for k in keys) else '없음' for keys in groups.values()]])
    print(len(full),sum(r['app'] in raw for r in rr),{k:sum(any(raw.get(r['app'],{}).get(v) for v in vs) for r in rr) for k,vs in groups.items()})
if __name__=='__main__':build()
