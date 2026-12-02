"""Read the team's export. No network, timestamps inferred from neither ID nor file mtime."""
import csv
from pathlib import Path
from functools import lru_cache
from .normalization import normalize
SOURCE=Path(__file__).parent/'data'/'games.csv'
def parts(value): return [s.strip() for s in value.split(' | ') if s.strip()]
@lru_cache(maxsize=1)
def load():
    rows={};catalog={};details={};assets={};reviews={}
    with SOURCE.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            app=int(r['steam_app_id']); ident=r['catalog_key'].strip() or f'steam-{app}'
            if app<=0 or app in rows or ident in catalog: raise ValueError(f'게임 식별자 중복/오류: {app}')
            title=(r['steam_name_ko'] or r['steam_name']).strip()
            genres=parts(r['steam_genres']);cats=parts(r['steam_categories'])
            os={s:True for s in parts(r['steam_platforms']) if s in ('windows','mac','linux')}
            free=r['steam_is_free']=='TRUE'; image=r['steam_header_image'];url=r['steam_url']
            game={k:[{'name':s} for s in parts(r['igdb_'+k])] for k in ('genres','themes','keywords','platforms','player_perspectives','game_modes','multiplayer_modes')}
            steam=dict(name=title,type=r['steam_type'],genres=[{'description':x} for x in genres],categories=[{'id':None,'description':x} for x in cats],platforms=os,header_image=image,is_free=free)
            counts={k:int(r[v]) for k,v in [('total_positive','steam_positive'),('total_negative','steam_negative'),('total_reviews','steam_review_total')]}
            body=dict(appid=app,steam=steam,igdb=dict(status='ok' if r['igdb_id'] else 'missing',game=game),reviews={'query_summary':counts})
            facts=normalize(body);rows[app]=dict(data=body,facts=facts,fetched_at=None)
            if not facts['recommendable']: continue
            combined=list(dict.fromkeys(genres+parts(r['igdb_genres'])))
            catalog[ident]=dict(id=ident,app=app,title=title,name=r['steam_name'],genres=combined,steamGenres=genres,platforms=facts['platforms'],axes=[],risks=[],social=[short for code,short in [('category:single_player','solo'),('category:co_op','coop'),('category:pvp','pvp')] if code in facts['codes']],camera='',visual='',session='',accent='#4869bf',line=r['steam_short_description'],note='',classification='team-csv',isFree=free,comingSoon=r['steam_coming_soon']=='TRUE')
            details[ident]=dict(header=image,description=r['steam_description'] or r['steam_short_description'],genres=combined,developers=parts(r['steam_developers']),publishers=parts(r['steam_publishers']),isoDate=r["steam_release_date"],releaseDate=r['steam_release_date_text'],os=os,price={'price':0} if free else None,categories=[{'label':x} for x in cats],controller='full' if 'Full controller support' in cats else 'partial' if 'Partial Controller Support' in cats else None,minimum=[],recommended=[],screenshots=[],url=url)
            assets[ident]=dict(card=image,hero=r['igdb_artwork_image'] or image)
            reviews[ident]=dict(total=counts['total_reviews'],positive=counts['total_positive'],negative=counts['total_negative'],reviews=[],items=[])
    return rows,catalog,details,assets,reviews
