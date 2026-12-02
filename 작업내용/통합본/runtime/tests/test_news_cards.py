"""News API contract: real upstream schema simulated in isolation; no network."""
import asyncio
from app.services import market, steam

def test_news_dedup_and_discount_validation(monkeypatch):
    async def featured():
        def card(i, price, discount, kind=0):
            return {'id':i,'name':f'Game {i}','type':kind,'discounted':True,'discount_percent':discount,'original_price':1000000,'final_price':price,'currency':'KRW'}
        return {'specials':{'items':[card(1245620,500000,50),card(1245620,500000,50),card(2,1000000,50),card(3,0,100),card(4,None,50),card(5,500000,0),card(6,500000,50,4)]},'new_releases':{'items':[card(7,1000000,0),card(7,1000000,0),card(8,1000000,0,4)]}}
    async def news(app, count):
        return [{'id':'same','title':'Update','url':'https://store.steampowered.com/news/','date':1700000000,'source':'Community Announcements'}]*2
    monkeypatch.setattr(steam,'fetch_featured',featured);monkeypatch.setattr(steam,'fetch_news',news)
    market.clear_cache()
    try:
        d=asyncio.run(market.get_market('news','elden'))['data'];assert len(d['news'])==1
        assert [x['app'] for x in d['sales']]==[1245620,3];assert [x['app'] for x in d['newReleases']]==[7]
        assert d['sales'][1]['price']==0
    finally:market.clear_cache()
