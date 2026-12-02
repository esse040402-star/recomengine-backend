"""Read the stored price for a game without mutating Supabase."""
from app.db import get_supabase, run
from app.config import get_settings
from app.services.catalog_refresh import price
from datetime import datetime, timezone

def stamp(v):
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (AttributeError,ValueError):return datetime.min.replace(tzinfo=timezone.utc)

def merge_price(details,row):
    result=dict(details or {}); p=(row or {}).get('price_info') or {}; checked=p.get('checked_at')
    valid=price(p)
    if valid and (not result.get('price') or stamp(checked)>stamp(result.get('checkedAt'))):
        result['price']={'price':p['final'],'originalPrice':p['initial'],'discount':p['discount_percent'],'currency':p['currency']}
        result['priceCheckedAt']=checked;result['priceSource']='supabase'
    elif result.get('price'):
        result['priceCheckedAt']=result.get('checkedAt');result['priceSource']='steam'
    return result

async def read_row(app):
    if get_settings().use_mock_db:return None
    rows=await run(lambda:get_supabase().table('games').select('steam_app_id,title,description,cover_url,release_date,genres,price_info,source_data').eq('steam_app_id',app).limit(1).execute().data)
    return rows[0] if rows else None

def db_details(row):
    if not row:return {}
    from app.services import steam
    sd=(row.get('source_data') or {}).get('steam_refresh') or {}
    pc=sd.get('pc_requirements') if isinstance(sd.get('pc_requirements'),dict) else {}
    rd=sd.get('release_date') or {}
    import re
    ig=(row.get('source_data') or {}).get('igdb_refresh') or {}
    artworks=[{'src':f"https://images.igdb.com/igdb/image/upload/t_1080p/{x['image_id']}.jpg",'alt':(row.get('title') or '')+' IGDB 아트워크'} for x in (ig.get('artworks') or []) if isinstance(x,dict) and re.fullmatch(r'[a-zA-Z0-9]+',str(x.get('image_id','')))]
    return {k:v for k,v in {'name':row.get('title'),'description':row.get('description'),'header':row.get('cover_url'),'isoDate':row.get('release_date'),'releaseDate':rd.get('date') or row.get('release_date'),'genres':row.get('genres'),'developers':sd.get('developers'),'publishers':sd.get('publishers'),'os':sd.get('platforms'),'screenshots':steam.screenshot_media(sd.get('screenshots'),row.get('title') or ''),'artworks':artworks,'minimum':steam.parse_requirements(pc.get('minimum')),'recommended':steam.parse_requirements(pc.get('recommended'))}.items() if v}
