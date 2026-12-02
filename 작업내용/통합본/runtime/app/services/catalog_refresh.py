"""Team catalog refresh. Pure change planner; DB access is opt-in in CLI only."""
import csv
from datetime import date, datetime, timezone
from pathlib import Path
from copy import deepcopy
from app.services import steam, igdb

SOURCE = Path(__file__).resolve().parents[3] / 'RecomEngine3/quick_survey/data/games.csv'
STEAM_FIELDS = {'name','short_description','detailed_description','header_image','capsule_image','genres','categories','platforms','release_date','developers','publishers','supported_languages','pc_requirements','is_free','type','screenshots','movies'}
IGDB_FIELDS = igdb.FIELDS + ',keywords.name,involved_companies.company.name,involved_companies.developer,involved_companies.publisher,storyline,artworks.image_id,multiplayer_modes'

def now(): return datetime.now(timezone.utc).isoformat()
def parts(s): return [x.strip() for x in (s or '').split(' | ') if x.strip()]
def iso(s):
    try: return date.fromisoformat(s).isoformat()
    except (TypeError,ValueError): return None
def unique(xs): return list(dict.fromkeys(x for x in xs if isinstance(x,str) and x.strip()))
def valid(v): return v is not None and v != '' and v != [] and v != {}
def names(d,k,field='name'): return unique([x.get(field) for x in d.get(k,[]) if isinstance(x,dict)]) if isinstance(d.get(k),list) else []

def read_team(path=SOURCE, *, allow_shared_igdb=False):
    out={}; igids=set()
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            a=int(r['steam_app_id']); i=int(r['igdb_id']) if r.get('igdb_id') else None
            if a<=0 or a in out or (i is not None and (i<=0 or (i in igids and not allow_shared_igdb))): raise ValueError(f'중복 또는 잘못된 ID: {a}')
            if i: igids.add(i)
            if not (r.get('steam_name_ko') or r.get('steam_name')): raise ValueError(f'이름 누락: {a}')
            out[a]=r
    if not out: raise ValueError('팀 CSV가 비어 있음')
    return out

def seed(r):
    a=int(r['steam_app_id']); i=int(r['igdb_id']) if r.get('igdb_id') else None
    return { 'steam_app_id':a,'igdb_id':i,'title':r.get('steam_name_ko') or r['steam_name'],
        'description':r.get('steam_description') or r.get('steam_short_description') or r.get('igdb_summary') or None,
        'cover_url':r.get('steam_header_image') or r.get('igdb_cover_image') or None,
        'release_date':iso(r.get('steam_release_date')) or iso(r.get('igdb_first_release_date')),
        'genres':unique(parts(r.get('steam_genres'))+parts(r.get('igdb_genres'))),
        'tags':unique(sum([parts(r.get(k)) for k in ('steam_categories','igdb_themes','igdb_keywords','igdb_game_modes','igdb_player_perspectives','igdb_multiplayer_modes')],[])),
        'platforms':unique(parts(r.get('steam_platforms'))+parts(r.get('igdb_platforms'))),
        'price_info':{}, 'source_data':{'team_export':{k:v for k,v in r.items() if valid(v)}} }

def price(raw):
    """KR Steam store raw amounts (KRW x100). Reject incomplete/wrong-region responses."""
    if not isinstance(raw,dict): return None
    initial,final,discount= [raw.get(k) for k in ('initial','final','discount_percent')]
    if raw.get('currency')!='KRW' or any(type(x) is not int for x in (initial,final,discount)) or not 0<=final<=initial or not 0<=discount<=100 or (initial==0 and discount!=0): return None
    if initial and abs(discount - 100*(initial-final)/initial)>1.1: return None
    return {'store':'steam','currency':'KRW','initial':initial,'final':final,'discount_percent':discount}

def price_patch(old, new, checked):
    if not new: return None
    old=old if isinstance(old,dict) else {}
    if all(old.get(k)==v for k,v in new.items()): return None
    return {**old,**new,'initial_formatted':f"₩{new['initial']//100:,}",'final_formatted':f"₩{new['final']//100:,}",'checked_at':checked}

def safe_merge(old,new):
    # Missing values are not proof of removal. False and 0 are valid.
    out=deepcopy(old) if isinstance(old,dict) else {}
    for k,v in new.items():
        if valid(v): out[k]=deepcopy(v)
    return out

def plan(row, team, steam_data=None, igdb_data=None, raw_price=None, reviews=None, checked=None):
    checked=checked or now(); original=deepcopy(row) if row else None
    base=deepcopy(row) if row else seed(team); patch={}
    src=deepcopy(base.get('source_data') or {}); original_src=deepcopy(src)
    oldsteam=src.get('steam_refresh') or {}; oldigdb=src.get('igdb_refresh') or {}
    sd=steam_data if isinstance(steam_data,dict) and steam_data.get('type')=='game' and steam_data.get('steam_appid')==base['steam_app_id'] else None
    expected_igdb=base.get('igdb_id') or (int(team['igdb_id']) if team.get('igdb_id') else None)
    ig=igdb_data if isinstance(igdb_data,dict) and expected_igdb and igdb_data.get('id')==expected_igdb else None
    if ig and base.get('igdb_id') is None: patch['igdb_id']=expected_igdb
    if sd:
        src['steam_refresh']=safe_merge(oldsteam,{k:sd[k] for k in STEAM_FIELDS if k in sd})
        for key,value in {'title':sd.get('name'),'description':steam._plain(sd.get('detailed_description') or sd.get('short_description') or ''),'cover_url':sd.get('header_image')}.items():
            if valid(value) and base.get(key)!=value: patch[key]=value
        rd=sd.get('release_date') or {}
        if isinstance(rd,dict) and rd.get('coming_soon') is False:
            d=iso(rd.get('date'))
            if not d:
                import re
                m=re.fullmatch(r'(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일',str(rd.get('date','')))
                if m: d=iso(f'{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}')
            if d and base.get('release_date')!=d: patch['release_date']=d
        if raw_price is None: raw_price=sd.get('price_overview')
        if raw_price is None and sd.get('is_free') is True and rd.get('coming_soon') is False:
            raw_price={'currency':'KRW','initial':0,'final':0,'discount_percent':0}
    if ig:
        src['igdb_refresh']=safe_merge(oldigdb,{k:v for k,v in ig.items() if k!='id'})
        mapped=igdb.to_game_row(ig)
        for k in ('release_date','description','cover_url'):
            if not valid(base.get(k)) and k not in patch and valid(mapped[k]): patch[k]=mapped[k]
    # Keep locally curated labels; replace only known provider contributions from prior refresh.
    def lists(st,it):
        os=st.get('platforms') if isinstance(st.get('platforms'),dict) else {}
        return {'genres':names(st,'genres','description')+names(it,'genres'),
                'tags':names(st,'categories','description')+sum([names(it,k) for k in ('themes','keywords','game_modes','player_perspectives')],[]),
                'platforms':[k for k,v in os.items() if v is True]+names(it,'platforms')}
    previous=lists(oldsteam,oldigdb); latest=lists(src.get('steam_refresh',oldsteam),src.get('igdb_refresh',oldigdb))
    if sd or ig:
        for k in previous:
            if latest[k]:
                keep=[x for x in (base.get(k) or []) if x not in previous[k]]
                value=unique(keep+latest[k]);
                if set(value)!=set(base.get(k) or []): patch[k]=value
    if isinstance(reviews,dict):
        p,n,t=[reviews.get(k) for k in ('total_positive','total_negative','total_reviews')]
        if all(type(x) is int and x>=0 for x in (p,n,t)) and p+n==t:
            src['steam_review_summary']={'positive':p,'negative':n,'total':t,'description':str(reviews.get('review_score_desc') or '')}
    pp=price_patch(base.get('price_info'),price(raw_price),checked)
    if pp: patch['price_info']=pp
    if src!=original_src: patch['source_data']=src
    if original is None:
        return {'app':base['steam_app_id'],'action':'insert','changes':{**base,**patch},'before':{},'expected_updated_at':None}
    return {'app':base['steam_app_id'],'id':base.get('id'),'action':'update' if patch else 'unchanged','changes':patch,'before':{k:base.get(k) for k in patch},'expected_updated_at':base.get('updated_at')}

async def fetch_steam_metadata(a):
    # English stable genre/category labels; Korean store text from separate localized request.
    import asyncio
    async def get(lang):
        raw=await steam._get_json(f'{steam.STORE}/api/appdetails',{'appids':a,'cc':'kr','l':lang},timeout=20)
        e=raw.get(str(a)) or {}; d=e.get('data')
        if e.get('success') is not True or not isinstance(d,dict) or d.get('steam_appid')!=a: raise ValueError('Steam metadata unavailable')
        return d
    ko=await get('koreana'); await asyncio.sleep(1.2); en=await get('english')
    for k in ('genres','categories'):
        if valid(en.get(k)): ko[k]=en[k]
    return ko

async def fetch_prices_raw(ids):
    data=await steam._get_json(f'{steam.STORE}/api/appdetails',{'appids':','.join(map(str,ids)),'filters':'price_overview','cc':'kr'},timeout=20)
    out={}
    for a in ids:
        e=data.get(str(a)) or {}; d=e.get('data')
        if e.get('success') is True and isinstance(d,dict) and price(d.get('price_overview')): out[a]=d['price_overview']
    return out

async def fetch_igdb(ids):
    if not ids:return {}
    ids=[int(i) for i in ids if int(i)>0]
    results=await igdb._query(f'fields {IGDB_FIELDS}; where id = ({",".join(map(str,ids))}); limit {len(ids)};')
    return {x['id']:x for x in results if x.get('id') in ids}

class SupabaseAdapter:
    def __init__(self, client, allow_write=False): self.client=client; self.allow_write=allow_write
    def rows(self):
        # No silent 20k cap. Stable order, read only.
        out=[]; offset=0
        while True:
            page=self.client.table('games').select('*').order('id').range(offset,offset+499).execute().data
            out.extend(page)
            if len(page)<500:return out
            offset+=500
    def apply(self,item):
        if not self.allow_write: raise PermissionError('DB write disabled')
        if item['action']=='unchanged':return 'unchanged'
        table=self.client.table('games')
        if item['action']=='insert':
            # Insert, not upsert: unique conflict cannot overwrite existing UUID.
            table.insert(item['changes']).execute(); return 'inserted'
        if not item.get('id') or not item.get('expected_updated_at'): raise ValueError('Missing optimistic concurrency key')
        res=table.update(item['changes']).eq('id',item['id']).eq('steam_app_id',item['app']).eq('updated_at',item['expected_updated_at']).execute()
        return 'updated' if res.data else 'conflict'
