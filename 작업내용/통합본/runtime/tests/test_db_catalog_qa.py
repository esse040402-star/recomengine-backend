from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from app.main import app
from app.db import get_supabase
from app.services.catalog_refresh import read_team,seed
from app.services import steam
from uuid import uuid4

def test_db_source_registration_search_quick_and_gallery(monkeypatch):
    monkeypatch.setenv('LOCAL_DB_CATALOG','1')
    db=get_supabase()
    monkeypatch.setitem(db.tables,'games',[])
    c=TestClient(app)
    assert c.get('/api/browser-catalog').json()['games']==[]
    row=seed(next(iter(read_team(allow_shared_igdb=True).values())))
    row.update(id=str(uuid4()),steam_app_id=987654321,title='QA game',genres=['Action'],tags=['Single-player'],platforms=['PC'])
    images=[f'https://example.invalid/qa/{i}.jpg' for i in range(4)]
    row['source_data']['steam_refresh']={'screenshots':[{'path_full':u} for u in images]}
    db.table('games').insert(row).execute()
    result=c.get('/api/browser-catalog').json()
    assert [g['title'] for g in result['games']]==['QA game']
    assert [x['src'] for x in result['details']['steam-987654321']['screenshots']]==images
    assert c.get('/api/games',params={'q':'QA game'}).json()['total']==1
    assert c.get('/api/games/'+row['id']).json()['title']=='QA game'
    quick=c.post('/api/local-catalog/recommend',json={'track':'gamer','answers':{f'q{i}':['0'] for i in range(1,8)}})
    assert quick.status_code==200,quick.text
    assert quick.json()['collection']['available']==1
    assert quick.json()['games'][0]['app_id']==row['steam_app_id']
    db.table('games').update({'title':'QA edited'}).eq('id',row['id']).execute()
    assert c.get('/api/browser-catalog').json()['games'][0]['title']=='QA edited'
