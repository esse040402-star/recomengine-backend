import json
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from app.main import app
from app.services import market,steam
def test_rank_appid_path_through_detail_api(monkeypatch):
    import asyncio
    rows=json.loads((market.CATALOG_FILE.parent.parent/'frontend/src/data/generated/marketSnapshot.json').read_text(encoding='utf8'))['rankings']
    keys={g['app']:k for k,g in market.catalog()['games'].items()}
    assert len(keys)==622 and len(rows)==100
    for r in rows:
        a=r['app']
        assert market.app_id_of(keys.get(a,f'steam-{a}'))==a
    fake=AsyncMock(return_value={'name':'상점 테스트','genres':[]})
    monkeypatch.setattr(steam,'fetch_app_details',fake)
    a=next(r['app'] for r in rows if r['app'] not in keys)
    with TestClient(app) as c:
        resp=c.get('/api/steam/details',params={'game':f'steam-{a}'})
        assert resp.status_code==200 and resp.json()['details']['name']=='상점 테스트'
    fake.assert_awaited_once_with(a)
