from copy import deepcopy
import csv
import argparse
import pytest
from app.services import catalog_refresh as c, catalog_detail as d
from app.mock_db import MockSupabase
from scripts.refresh_catalog import guard
from scripts.run_catalog_refresh_worker import choose_job

TEAM=c.read_team(allow_shared_igdb=True); A=1245620; R=TEAM[A]
NOW='2026-11-24T06:00:00+00:00'; OLD='2026-11-23T00:00:00+00:00'
REG={'currency':'KRW','initial':5980000,'final':5980000,'discount_percent':0}
SALE={**REG,'final':2392000,'discount_percent':60}

def row():return {**c.seed(R),'id':'uuid-kept','updated_at':OLD,'price_info':{**c.price(REG),'checked_at':OLD},'source_data':{'rawg':{'rating':4.7},'manual':{'keep':True}},'playtime_hours':50}

def test_catalog_source():
    assert len(TEAM)==1343
    assert all(int(r['steam_app_id'])==a and a>0 for a,r in TEAM.items())
    with pytest.raises(ValueError): c.read_team()

def test_new_csv_row(tmp_path):
    p=tmp_path/'test.csv';new={**R,'steam_app_id':'99999999','igdb_id':'99999999'}
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=R);w.writeheader();w.writerows([R,new])
    assert len(c.read_team(p))==2
    with p.open('a',encoding='utf-8-sig',newline='') as f:csv.DictWriter(f,fieldnames=R).writerow(new)
    with pytest.raises(ValueError):c.read_team(p)

def test_sale_start_and_end():
    r=row(); item=c.plan(r,R,raw_price=SALE,checked=NOW);assert item['action']=='update' and set(item['changes'])=={'price_info'}
    p=item['changes']['price_info'];assert p['discount_percent']==60 and p['final_formatted']=='₩23,920'
    r.update(item['changes']);assert c.plan(r,R,raw_price=SALE,checked=NOW)['action']=='unchanged'
    end=c.plan(r,R,raw_price=REG,checked=NOW);assert end['changes']['price_info']['final']==5980000 and end['changes']['price_info']['discount_percent']==0

@pytest.mark.parametrize('value',[None,{}, {'currency':'USD','initial':100,'final':20,'discount_percent':80},{**SALE,'discount_percent':80},{**SALE,'final':-1},{**SALE,'final':None}])
def test_bad_price_preserved(value):assert c.plan(row(),R,raw_price=value,checked=NOW)['action']=='unchanged'

def test_free_only_if_verified():
    r=row();s={'steam_appid':A,'type':'game','is_free':True,'release_date':{'coming_soon':False}}
    assert c.plan(r,R,steam_data=s,checked=NOW)['changes']['price_info']['final']==0
    s['release_date']['coming_soon']=True;assert 'price_info' not in c.plan(r,R,steam_data=s,checked=NOW)['changes']

def test_metadata_preserves_user_and_other_sources():
    r=row();before=deepcopy(r)
    sd={'steam_appid':A,'type':'game','name':'New title','header_image':'https://example.test/image.jpg','short_description':'updated','genres':[{'description':'Action'}],'release_date':{'coming_soon':False,'date':'2026년 11월 23일'}}
    item=c.plan(r,R,steam_data=sd,checked=NOW);patch=item['changes'];assert patch['title']=='New title' and patch['release_date']=='2026-11-23';assert patch['source_data']['rawg']==r['source_data']['rawg'] and patch['source_data']['manual']==r['source_data']['manual'];assert 'id' not in patch and 'playtime_hours' not in patch and r==before
    assert c.plan(r,R,steam_data={**sd,'steam_appid':5},checked=NOW)['action']=='unchanged'
    r.update(patch);assert c.plan(r,R,steam_data=sd,checked=NOW)['action']=='unchanged'
    assert 'cover_url' not in c.plan(r,R,steam_data={**sd,'header_image':''},checked=NOW)['changes']

def test_igdb_exact_match_and_review_summary():
    r=row();g={'id':r['igdb_id'],'name':'same','genres':[{'name':'Adventure'}],'platforms':[{'name':'PlayStation 5'}],'themes':[{'name':'Fantasy'}]}
    p=c.plan(r,R,igdb_data=g,reviews={'total_positive':10,'total_negative':2,'total_reviews':12})['changes'];assert p['source_data']['igdb_refresh']['name']=='same';assert p['source_data']['steam_review_summary']['total']==12
    assert c.plan(r,R,igdb_data={**g,'id':-1},reviews={'total_positive':10,'total_negative':2,'total_reviews':50})['action']=='unchanged'

def test_adapter_dry_run_and_cas():
    m=MockSupabase();m.tables['games']=[row()];m.tables['user_game_states']=[{'game_id':'uuid-kept','user_id':'local-user'}]
    item=c.plan(m.tables['games'][0],R,raw_price=SALE,checked=NOW); before=deepcopy(m.tables)
    with pytest.raises(PermissionError):c.SupabaseAdapter(m).apply(item)
    assert m.tables==before
    writer=c.SupabaseAdapter(m,True);assert writer.apply(item)=='updated'; assert m.tables['games'][0]['id']=='uuid-kept';assert m.tables['user_game_states']==before['user_game_states']
    m.tables['games'][0]['updated_at']=NOW;assert writer.apply(item)=='conflict'

def test_adapter_paging_and_new_insert():
    m=MockSupabase();m.tables['games']=[{'id':str(i).zfill(5),'steam_app_id':i+1} for i in range(1001)]
    assert len(c.SupabaseAdapter(m).rows())==1001
    m.tables['games']=[];item=c.plan(None,R,raw_price=REG,checked=NOW);assert item['action']=='insert';assert c.SupabaseAdapter(m,True).apply(item)=='inserted';assert m.tables['games'][0]['steam_app_id']==A

def test_db_price_display():
    r=row();r.update(c.plan(r,R,raw_price=SALE,checked=NOW)['changes']);live={'price':{'price':5980000,'currency':'KRW'},'checkedAt':OLD}
    x=d.merge_price(live,r);assert x['price']['price']==2392000 and x['price']['discount']==60 and x['priceSource']=='supabase'
    assert d.merge_price({},r)['price']['originalPrice']==5980000
    live['checkedAt']='2026-11-25T00:00:00Z';assert d.merge_price(live,r)['priceSource']=='steam'

def test_write_guard(monkeypatch):
    monkeypatch.delenv('CATALOG_REFRESH_ALLOW_WRITE',raising=False)
    a=argparse.Namespace(limit=0,delay=2,mode='prices',live=True,apply=True,read_db=True,include_new=False)
    with pytest.raises(SystemExit):guard(a)
    monkeypatch.setenv('CATALOG_REFRESH_ALLOW_WRITE','YES');a.read_db=False
    with pytest.raises(SystemExit):guard(a)

def test_worker_priority():assert choose_job({'prices':0,'metadata':0},1)=='prices' and choose_job({'prices':2,'metadata':0},1)=='metadata' and choose_job({'prices':3,'metadata':3},1) is None


def test_new_db_game_without_csv_update():
    from scripts.refresh_catalog import target_catalog
    result=target_catalog({A:R},[{'steam_app_id':99999,'igdb_id':8877,'title':'Added in DB'}]);assert len(result)==2 and result[99999]['igdb_id']=='8877' and result[A]==R
