from app.services.dynamic_survey import price_bucket
from app.config import get_settings
from app.services.games_repo import load_all_games
from app.services.catalog_detail import db_details,merge_price
from app.services.catalog_traits import traits
import os

def enabled():
    return not get_settings().use_mock_db or os.getenv("LOCAL_DB_CATALOG")=="1"

async def rows():
    return [r for r in await load_all_games("*") if r.get("steam_app_id") and r.get("title")]

def media(r):
    d=merge_price(db_details(r),r)
    src=(r.get("source_data") or {}).get("team_export") or {}
    source=r.get("source_data") or {}
    summary=source.get("steam_review_summary") or {}
    for vals in ((summary.get("positive"), summary.get("negative"), summary.get("total")),
                 (src.get("steam_positive"), src.get("steam_negative"), src.get("steam_review_total"))):
        try: pos,neg,total=map(int,vals)
        except (TypeError, ValueError): continue
        if min(pos,neg,total)>=0 and pos+neg==total:
            d["reviewSummary"]={"positive":pos,"negative":neg,"total":total};break
    free=(source.get("steam_refresh") or {}).get("is_free",src.get("steam_is_free"))
    if str(free).lower() in ("true","false"): d["isFree"]=str(free).lower()=="true"
    extra=[]
    for key in ("steam_header_image","steam_capsule_image","igdb_cover_image","igdb_artwork_image"):
        u=src.get(key)
        if isinstance(u,str) and u.startswith("https://"):
            extra.append(dict(src=u,alt=r["title"]))
    d["artworks"]=[*(d.get("artworks") or []),*extra]
    return d

def game(r):
    metadata=traits(r)
    p=[x.lower() for x in r.get("platforms") or []]
    platforms=[]
    if any(x in {"pc","linux","windows","mac","macos","mac os","윈도우","맥","리눅스"} or "windows" in x for x in p): platforms.extend(["pc","umpc"])
    if any(x=="console" or any(y in x for y in ("xbox","playstation","switch")) for x in p): platforms.append("console")
    return dict(surveyPrice=price_bucket(r),id=f'steam-{r["steam_app_id"]}',app=r["steam_app_id"],title=r["title"],name=r["title"],genres=r.get("genres") or [],tags=r.get("tags") or [],platforms=platforms,**metadata,line=r.get("description") or "",description=r.get("description"),cover=r.get("cover_url"))

async def browser_catalog():
    if not enabled():return {"mode":"snapshot"}
    data=await rows()
    return {"mode":"db","games":[game(r) for r in data],"details":{f'steam-{r["steam_app_id"]}':media(r) for r in data}}

async def quick_rows():
    result=[]
    for r in await rows():
        g=game(r)
        names=lambda values:[{'name':x} for x in values]
        desc=lambda values:[{'description':x} for x in values]
        result.append(dict(fetched_at=r.get('updated_at'),data=dict(
            appid=g['app'],steam=dict(type='game',name=g['title'],header_image=g['cover'],genres=desc(g['genres']),categories=[],platforms={'windows':'pc' in g['platforms']}),
            igdb={'status':'ok','game':{'platforms':names(['Xbox'] if 'console' in g['platforms'] else [])}},steam_tags={'values':g['tags']})))
    return result
