"""Read-only default; future approved worker can explicitly enable Supabase writes."""
import argparse, asyncio, json, os, sys
import httpx
from collections import Counter
from pathlib import Path
from app.services import catalog_refresh as c

def args():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--csv',type=Path,default=c.SOURCE)
    p.add_argument('--mode',choices=['manifest','prices','metadata'],default='manifest')
    p.add_argument('--live',action='store_true',help='Call external API only; no DB by default')
    p.add_argument('--read-db',action='store_true',help='Read actual Supabase games only')
    p.add_argument('--apply',action='store_true',help='Future authorized write; requires additional environment flag')
    p.add_argument('--include-new',action='store_true',help='Future approved inserts; metadata mode only')
    p.add_argument('--limit',type=int,default=0)
    p.add_argument('--delay',type=float,default=2.0)
    p.add_argument('--report',type=Path,default=Path('catalog_refresh_report.json'))
    return p.parse_args()

def guard(a):
    if a.limit<0 or a.delay<1:raise SystemExit('limit >= 0, delay >= 1 required')
    if a.mode!='manifest' and not a.live:raise SystemExit('External API requests require --live')
    if a.mode=='manifest' and (a.live or a.apply):raise SystemExit('Manifest audit is offline / read-only')
    if a.include_new and a.mode!='metadata':raise SystemExit('New registration requires metadata mode')
    if a.apply and (not a.read_db or not a.live or os.getenv('CATALOG_REFRESH_ALLOW_WRITE')!='YES'):
        raise SystemExit('WRITE BLOCKED: --read-db --live --apply and CATALOG_REFRESH_ALLOW_WRITE=YES required')

async def retry(call, *values):
    for attempt in range(3):
        try:return await call(*values)
        except (httpx.RequestError,httpx.HTTPStatusError) as exc:
            response=getattr(exc,'response',None)
            status=getattr(response,'status_code',None)
            if attempt==2 or (status is not None and status not in (429,500,502,503,504)):raise
            delay=2**(attempt+1)
            if response is not None:
                try:delay=max(delay,min(120,float(response.headers.get('Retry-After','0'))))
                except ValueError:pass
            await asyncio.sleep(delay)

def target_catalog(team, rows):
    # Team export is the source for candidates; already registered Steam games are
    # also refreshed even when the team's next CSV has not been deployed yet.
    out=dict(team)
    for r in rows:
        app=r.get('steam_app_id')
        if type(app) is int and app>0 and app not in out:
            out[app]={'steam_app_id':str(app),'igdb_id':str(r.get('igdb_id') or ''),'steam_name':r.get('title') or str(app),'steam_name_ko':'','steam_is_free':''}
    return out

async def main(a):
    guard(a)
    # Only instantiate a real DB client if explicitly asked. Local test never needs credentials.
    if a.read_db:
        from app.config import get_settings
        from app.db import get_supabase
        if get_settings().use_mock_db:raise SystemExit('Read-db requires a real configured DB, not mock')
        db=c.SupabaseAdapter(get_supabase(),allow_write=a.apply)
        rows=await asyncio.to_thread(db.rows)
    else:db=None; rows=[]
    team=c.read_team(a.csv, allow_shared_igdb=not a.apply); team_count=len(team); team=target_catalog(team,rows); targets=list(team)[:a.limit or None]
    by_app={r['steam_app_id']:r for r in rows if r.get('steam_app_id')}
    by_ig={r['igdb_id']:r for r in rows if r.get('igdb_id')}
    errors=[]; warnings=[]; prices={}; price_checked={}; metadata={}; igdbs={}; review={}; result=[]
    def error(app,stage,exc=None): errors.append({'app':app,'stage':stage,'reason':type(exc).__name__ if exc else 'missing_or_invalid'})
    if a.live:
        if a.mode=='prices':
            for start in range(0,len(targets),20):
                batch=targets[start:start+20]
                try:
                    found=await retry(c.fetch_prices_raw,batch); prices.update(found); price_checked.update(dict.fromkeys(found,c.now()))
                except Exception as exc:error(batch,'prices_batch',exc)
                await asyncio.sleep(a.delay)
            for app in targets:
                if app not in prices:warnings.append({'app':app,'stage':'price_not_returned_preserve_existing','reason':'free_or_unavailable_or_partial_response'})
            if not prices and any(team[x].get('steam_is_free')!='TRUE' for x in targets):error(targets,'no_valid_price_responses')
        else:
            from app.config import Settings
            # no Supabase settings required for external-only run; environment / .env still read.
            s=Settings(use_mock_db=True)
            if not a.read_db:
                from app.config import get_settings
                # igdb uses cached app settings; provide mock-only environment for this process.
                os.environ['USE_MOCK_DB']='true';get_settings.cache_clear()
            ids=[int(team[x]['igdb_id']) for x in targets if team[x].get('igdb_id')]
            if s.igdb_enabled:
                for start in range(0,len(ids),50):
                    batch=ids[start:start+50]
                    try:igdbs.update(await retry(c.fetch_igdb,batch))
                    except Exception as exc:error(batch,'igdb_batch',exc)
                    await asyncio.sleep(a.delay)
                for app in targets:
                    i=team[app].get('igdb_id');
                    if i and int(i) not in igdbs:error(app,'igdb_not_returned')
            else:errors.append({'stage':'igdb','reason':'credentials_not_configured'})
            for app in targets:
                try:
                    metadata[app]=await retry(c.fetch_steam_metadata,app); price_checked[app]=c.now()
                except Exception as exc:error(app,'steam_metadata',exc)
                await asyncio.sleep(a.delay)
                try:
                    v=await c.steam._fetch_review_data(app,num=1)
                    if isinstance(v.get('query_summary'),dict):review[app]=v['query_summary']
                    else:error(app,'review_summary')
                except Exception as exc:error(app,'review_summary',exc)
                await asyncio.sleep(a.delay)
    for app in targets:
        r=team[app]; i=int(r['igdb_id']) if r.get('igdb_id') else None; row=by_app.get(app)
        if db and ((i in by_ig and by_ig[i].get('steam_app_id')!=app) or (row and row.get('igdb_id') not in (None,i) and i is not None)):
            result.append({'app':app,'action':'identity_conflict'});continue
        if db and row is None and not a.include_new:
            result.append({'app':app,'action':'not_in_db'});continue
        if a.include_new and row is None and app not in metadata:
            result.append({'app':app,'action':'new_metadata_unverified'});continue
        # Without actual DB, CSV baseline is only a local comparison, not a DB observation.
        base=row if db else c.seed(r)
        try:item=c.plan(base,r,metadata.get(app),igdbs.get(i),prices.get(app),review.get(app),checked=price_checked.get(app))
        except Exception as exc:error(app,'plan',exc);continue
        if a.apply:
            try:item['write_result']=await asyncio.to_thread(db.apply,item)
            except Exception as exc:item['write_result']='failed';error(app,'db_write',exc)
        summary={'app':app,'title':r.get('steam_name_ko') or r['steam_name'],'action':item['action'],'changed_fields':list(item['changes'])}
        if 'price_info' in item['changes']:
            summary['old_price']=item['before'].get('price_info');summary['new_price']=item['changes']['price_info']
        if 'write_result' in item:summary['write_result']=item['write_result']
        result.append(summary)
    report={'generated_at':c.now(),'mode':a.mode,'database_read':bool(db),'database_write_enabled':a.apply,'baseline':'supabase' if db else 'team_csv_local_only','team_count':team_count,'eligible_count':len(team),'target_count':len(targets),'counts':dict(Counter(x['action'] for x in result)),'write_counts':dict(Counter(x.get('write_result','not_attempted') for x in result)),'errors':errors,'warnings':warnings,'games':result}
    a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('games','errors','warnings')},ensure_ascii=False));print(f'errors={len(errors)} report={a.report}')
    return 1 if errors or any(x.get('write_result') in ('failed','conflict') or x['action']=='identity_conflict' for x in result) else 0

if __name__=='__main__':sys.exit(asyncio.run(main(args())))
