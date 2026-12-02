import asyncio
from app.services import steam, catalog_detail


def test_all_live_screenshots_are_normalized(monkeypatch):
    items=[{'id':i,'path_full':f'https://cdn.example.com/full{i}.jpg','path_thumbnail':f'https://cdn.example.com/thumb{i}.jpg'} for i in range(25)]
    items.extend([items[0],{'path_full':'http://invalid.example.com/a.jpg'},None,{'path_full':'not-a-url'}])
    async def response(*args,**kwargs):
        return {'123':{'success':True,'data':{'name':'Test','screenshots':items}}}
    monkeypatch.setattr(steam,'_get_json',response)
    result=asyncio.run(steam.fetch_app_details(123))
    assert len(result['screenshots'])==25
    for i,item in enumerate(result['screenshots']):
        assert item['src']==items[i]['path_full'] and item['thumb']==items[i]['path_thumbnail']


def test_db_retains_all_screenshots():
    rows=[{'path_full':f'https://cdn.example.com/s{i}.jpg'} for i in range(19)]
    result=catalog_detail.db_details({'title':'DB Game','source_data':{'steam_refresh':{'screenshots':rows}}})
    assert len(result['screenshots'])==19 and result['screenshots'][-1]['src'].endswith('s18.jpg')


def test_missing_images_dont_override_stored_data(monkeypatch):
    async def response(*args,**kwargs):
        return {'123':{'success':True,'data':{'name':'Test','screenshots':[]}}}
    monkeypatch.setattr(steam,'_get_json',response)
    assert 'screenshots' not in asyncio.run(steam.fetch_app_details(123))
