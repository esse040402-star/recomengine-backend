"""Read-only Steam news archives and Korean store search pages."""
import asyncio
import json
import re
from bs4 import BeautifulSoup
from . import market, steam

SIZE = 10
STORE_BATCH = 50


def parse_store(data, batch):
    if not data.get("success") or int(data["start"]) != (batch-1)*STORE_BATCH:
        raise ValueError("Steam 상점 페이지가 요청한 위치와 일치하지 않습니다.")
    soup = BeautifulSoup(data["results_html"], "html.parser")
    slots = []
    for a in soup.select("a.search_result_row"):
        slots.append(None)  # Preserve upstream positions even when an entry is excluded.
        key = re.fullmatch(r"App_(\d+)", a.get("data-ds-itemkey", ""))
        title = a.select_one(".title")
        if not key or not title: continue
        app = int(key[1])
        box = a.select_one(".discount_block")
        price_tag = a.select_one("[data-price-final]")
        raw = price_tag.get("data-price-final", "") if price_tag else ""
        orig = a.select_one(".discount_original_price")
        won = re.fullmatch(r"₩\s*([\d,]+)",orig.get_text(strip=True)) if orig else None
        desc = json.loads(a["data-ds-descids"]) if a.has_attr("data-ds-descids") else None
        release = a.select_one(".search_released")
        img = a.select_one("img")
        slots[-1] = dict(app=app,title=title.get_text(strip=True),image=img.get("src","") if img else "",
            price=int(raw) if raw.isdigit() else None,originalPrice=int(won[1].replace(",",""))*100 if won else None,
            currency="KRW",discount=int(box.get("data-discount",0)) if box else 0,
            releaseDate=release.get_text(strip=True) if release else None,discountEnd=None,
            adultSexual=3 in desc if isinstance(desc,list) else None,url=f"{steam.STORE}/app/{app}/")
    total=int(data["total_count"])
    if not slots and total>(batch-1)*STORE_BATCH: raise ValueError("Steam 검색 결과를 읽지 못했습니다.")
    return {"slots":slots,"total":total}


async def store(kind,page):
    batch=(page-1)*SIZE//STORE_BATCH+1
    async def fetch():
        params={"cc":"kr","l":"koreana","infinite":1,"category1":998,"start":(batch-1)*STORE_BATCH,
                "count":STORE_BATCH,"page":batch, **({"specials":1} if kind=="sale" else {"sort_by":"Released_DESC","filter":"newreleases"})}
        data=parse_store(await steam._get_json(f"{steam.STORE}/search/results/",params),batch)
        ids=[s["app"] for s in data["slots"] if s]
        if ids:
            try:
                req={"ids":[{"appid":i} for i in ids],"context":{"language":"koreana","country_code":"KR"},
                     "data_request":{"include_basic_info":True}}
                res=await steam._get_json(f"{steam.API}/IStoreBrowseService/GetItems/v1/",{"input_json":json.dumps(req)},timeout=5)
                details={int(x.get("appid") or x.get("id")):x for x in res["response"]["store_items"] if (x.get("appid") or x.get("id")) and x.get("success",1)==1}
                for s in data["slots"]:
                    if not s: continue
                    item=details.get(s["app"],{})
                    ds=item.get("content_descriptorids")
                    if isinstance(ds,list): s["adultSexual"]=any(str(d)=="3" for d in ds)
                    if kind=="sale":
                        offer=item.get("best_purchase_option") or {}
                        ends=[int(x["discount_end_date"]) for x in offer.get("active_discounts",[]) if str(x.get("discount_end_date","")).isdigit() and int(x["discount_end_date"])>0]
                        if ends:s["discountEnd"]=min(ends)
            except Exception:
                pass  # Keep unknown classifications and end dates explicitly unknown.
        return data
    hit=await market.cached(f"news-store:{kind}:{batch}",600,fetch)
    d=hit["data"];offset=(page-1)*SIZE%STORE_BATCH
    return {"items":[r for r in d["slots"][offset:offset+SIZE] if r],"total":d["total"],"pageSize":SIZE,"checkedAt":hit["at"]}


async def articles(game,before,seen):
    games=[game] if game else market.catalog()["news_games"]
    # enddate is an upper bound. Keep same-second articles not delivered on the prior page.
    seen_ids=set(seen.split(",")) if seen else set()
    count=SIZE+1+len(seen_ids)
    gate=asyncio.Semaphore(6)
    async def source(g):
        app=market.app_id_of(g)
        async with gate:
            raw=await steam.fetch_news(app,count,before+1) if before else await steam.fetch_news(app,count)
        return [{**r,"app":app,"game":g} for r in raw]
    async def fetch():
        pages=await asyncio.gather(*(source(g) for g in games))
        rows={str(r["id"]):r for pg in pages for r in pg if not before or r["date"]<before or (r["date"]==before and str(r["id"]) not in seen_ids)}
        ordered=sorted(rows.values(),key=lambda r:(r["date"],r["id"]),reverse=True)
        items=ordered[:SIZE]
        cursor=None
        if len(ordered)>SIZE:
            date=items[-1]["date"]
            used=(seen_ids if date==before else set())|{str(r["id"]) for r in items if r["date"]==date}
            cursor={"before":date,"seen":",".join(sorted(used))}
        return {"items":items,"next":cursor,"pageSize":SIZE}
    hit=await market.cached(f"news-archive:{game}:{before}:{seen}",600,fetch)
    return {**hit["data"],"checkedAt":hit["at"]}
