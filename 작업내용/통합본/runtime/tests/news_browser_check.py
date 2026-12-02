"""Browser check against local running app. Uses existing saved API snapshot and explicit mocked live response, never real network."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE='http://127.0.0.1:8010'
root=Path(__file__).resolve().parents[1]
snapshot=json.loads((root/'frontend/src/data/generated/marketSnapshot.json').read_text())
team=json.loads((root/'frontend/src/data/generated/teamBrowse.json').read_text())
games={g['app']:g for g in team['games']}
with sync_playwright() as p:
    import os
    browser=p.chromium.launch(**({'executable_path':os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') else {}),args=['--no-sandbox'],headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000});page.set_default_timeout(9000)
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/api/status',lambda r:r.fulfill(json={'feeds':True,'ai':False}))
    # Reuse archived Steam response; exercise API path without implying fresh prices.
    requests=[]
    def news(r):
        requests.append(r.request.url)
        r.fulfill(json={'section':'news','updatedAt':snapshot['capturedAt'],'data':{k:snapshot[k] for k in ('news','newReleases','sales')}})
    page.route('**/api/market?*',news)
    # External-detail response is deliberately mocked; known games still use their team data.
    def details(r):
        from urllib.parse import urlsplit,parse_qs
        game=parse_qs(urlsplit(r.request.url).query)['game'][0]
        app=int(game[6:]) if game.startswith('steam-') else None
        if app in games: d=team['details'][games[app]['id']]
        elif app is not None:
            item=next((x for x in snapshot['newReleases']+snapshot['sales'] if x['app']==app),None)
            d={'name':item['title'],'header':item['image'],'description':'모의 외부 API 상세 응답','genres':['Action'],'developers':['테스트 개발사'],'releaseDate':'테스트 날짜','os':{'windows':True}} if item else {}
        else:d={}
        r.fulfill(json={'details':d})
    page.route('**/api/steam/details?*',details)
    page.goto(BASE+'/#/welcome');page.locator('[data-action="track"][data-value="gamer"]').click()
    for _ in range(7):
        page.locator('[data-action="answer"]').first.click();page.locator('[data-action="next"]').click()
    page.wait_for_url('**/#/result');page.goto(BASE+'/#/news');page.locator('.news-feed-v2').wait_for();page.wait_for_function('document.querySelector(".news-source-status") && !document.querySelector(".news-source-status").textContent.includes("조회 중")')
    assert requests, 'news API not called'
    assert page.locator('.news-feed-section').count()==3
    checks=[]; image_stats=[]
    for tab in ('updates','new','sale'):
        page.locator(f'[data-action="news-tab"][data-value="{tab}"]').click()
        page.wait_for_function('document.querySelectorAll(".news-feed-section").length===1')
        cards=page.locator('.news-feed-v2 .news-card'); count=cards.count()
        assert count>0
        for i in range(count):
            img=cards.nth(i).locator('img');img.scroll_into_view_if_needed();
            try: img.evaluate('(img)=>img.decode()')
            except Exception: pass
        images=cards.locator('img').evaluate_all('(imgs)=>imgs.map(i=>({src:i.getAttribute("src"),ok:i.complete&&i.naturalWidth>0}))')
        image_stats.append((tab,len(images),sum(i['ok'] and 'image-fallback' not in i['src'] for i in images),sum('image-fallback' in i['src'] for i in images)))
        if tab=='sale':
            assert cards.locator('del').count()==count and cards.locator('.news-discount').count()==count
            assert cards.first.locator('del').evaluate('(e)=>getComputedStyle(e).textDecorationLine')=='line-through'
            assert cards.first.locator('del').evaluate('(e)=>getComputedStyle(e).textDecorationColor')=='rgb(239, 68, 68)'
            page.screenshot(path=str(root.parent/'news_sale_check.png'),full_page=True)
        # All buttons are clicked, then navigate back and restore selected tab.
        for i in range(count):
            card=page.locator('.news-feed-v2 .news-card').nth(i); btn=card.get_by_role('button',name='게임 상세보기');
            target=btn.get_attribute('data-id') or btn.get_attribute('data-route');btn.click();page.locator('.game-page').wait_for()
            if target.startswith('rank-game/'):
                page.get_by_text('모의 외부 API 상세 응답',exact=True).wait_for(); assert page.url.endswith(target)
            else:
                assert page.locator('.game-page').get_attribute('data-game')==target
                assert page.locator('.game-page h1').inner_text().strip()
            checks.append((tab,target));page.goto(BASE+'/#/news');page.locator('.news-feed-v2').wait_for();page.locator(f'[data-action="news-tab"][data-value="{tab}"]').click()
    assert not errors,errors
    print('CARD ROUTES',len(checks),checks);print('IMAGES',image_stats); print('API REQUESTS',len(requests));browser.close()
