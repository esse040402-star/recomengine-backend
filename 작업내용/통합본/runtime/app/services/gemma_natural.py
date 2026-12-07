"""Natural Gemma chat: model selects and explains games; metadata lookup never changes its answer."""
import asyncio
import re

from app.config import get_settings
from app.services import aliases, ai_features, external_games, igdb

# Recognise ordinary Markdown headings/lists without requiring JSON or a fixed response template.
_LIST = re.compile(r"^\s*(?:#{1,6}\s*)?(?:(?:\d{1,2}[.)]|[-*+])\s+)?(.+?)\s*$")
_MARKER = re.compile(r"^\s*(?:#{1,6}\s*|\d{1,2}[.)]\s+|[-*+]\s+)")
_REC = re.compile(r"추천|비슷한|같은\s*게임|대체|다른\s*(?:게임|작품|\d+\s*개)|recommend", re.I)
_TIP = re.compile(r"공략|초보\s*팁|설정\s*방법|하는\s*법|가이드|tips?\b", re.I)
_NOT_TITLE = re.compile(r"(?:하세요|습니다|됩니다|세요|니다|이다|추천\s*이유|특징|장점|단점|플랫폼|가격|난이도|평가|장르|참고|주의|결론|요약)(?:[.!?。]|\s*:|$)", re.I)


def extract_entries(reply: str, message: str = "") -> list[dict]:
    """Extract recommendation titles in model order, not arbitrary titles in explanations."""
    if _TIP.search(message) and not _REC.search(message):
        return []
    titles = []
    lines = reply.split("\n")
    for line_index, line in enumerate(lines):
        if not _MARKER.match(line) and not line.lstrip().startswith("**"):
            continue
        match = _LIST.match(line)
        if not match:
            continue
        item = match.group(1).strip()
        # The number sometimes occurs inside the bold span.
        item = re.sub(r"^\*\*\s*\d{1,2}[.)]\s+", "**", item)
        bold = re.match(r"^\*\*(.+?)\*\*", item)
        if bold:
            title = bold.group(1)
        else:
            title = re.split(r"\s+[–—-]\s+|:\s+", item, maxsplit=1)[0]
        title = re.sub(r"^\s*\d{1,2}[.)]\s*", "", title).strip(" *\x60")
        # Prefer an English official title in parentheses when both are given.
        bilingual = re.search(r"\s*\(([^()]*[A-Za-z][^()]*)\)\s*$", title)
        if bilingual and re.search(r"[가-힣]", title[:bilingual.start()]):
            title = bilingual.group(1).strip()
        if not title or len(title)>110 or _NOT_TITLE.search(title) or title.endswith((".", "!", "?", "。")):
            continue
        if not any(item["title"] == title for item in titles):
            titles.append({"title": title, "start_line": line_index})
    titles = titles[:12]
    for i, entry in enumerate(titles):
        end = titles[i+1]["start_line"]-1 if i+1<len(titles) else len(lines)-1
        # A blank-separated closing remark is not part of the final game description.
        if i+1==len(titles):
            for j in range(entry["start_line"]+2,end+1):
                if not lines[j-1].strip() and re.match(r"^\s*(?:\*\*)?(?:혹시|참고로|원하시면|이 중|이중|이 게임들|추가로|어떤 게임|취향에 따라|즐거운|추천드린|위 게임|더 궁금|마음에 드는)",lines[j]):
                    end=j-1
                    break
        while end>entry["start_line"] and not lines[end].strip():
            end-=1
        entry["after_line"]=end
    return titles


def extract_titles(reply: str, message: str = "") -> list[str]:
    return [entry["title"] for entry in extract_entries(reply, message)]


def key(title):
    # Ignore punctuation and trademarks but never substitute a similar game.
    return ai_features.norm_title(aliases.canonical(title or ""))


# Only known edition suffixes can differ. Do not match sequels or similar games.
_EDITION = re.compile(r"(?:\s*[:–—-]\s*|\s+)(?:complete edition|game of the year edition|goty edition|director['’]?s cut|definitive edition|standard edition|remastered|remaster|remastered edition)\s*$", re.I)
def edition_key(title):
    return key(_EDITION.sub("", title or ""))


# Confirmed Steam identities for games whose storefront title has changed.
_STEAM_IDENTITIES = {
    "thewitcher3wildhunt": 292030,
    "witcher3wildhunt": 292030,
    "ghostoftsushima": 2215430,
}

def known_app(title):
    return _STEAM_IDENTITIES.get(edition_key(title))

def app_id(game):
    return str(game.get("steam_app_id") or game.get("appid") or game.get("app") or "")

def choose_game(title, games):
    expected = known_app(title)
    if expected:
        same_app = [g for g in games if app_id(g)==str(expected)]
        if same_app:
            return same_app[0]
    exact = [g for g in games if g.get("title") and key(g["title"]) == key(title)]
    if exact:
        return exact[0]
    compatible = [g for g in games if g.get("title") and edition_key(g["title"]) == edition_key(title)]
    if len(compatible)==1 or (compatible and app_id(compatible[0]) and len({app_id(g) for g in compatible})==1):
        return compatible[0]
    return None


async def match_cards(titles, games, *, external=True):
    async def lookup(title):
        game = choose_game(title, games)
        if game or not external:
            return game
        async def steam_lookup():
            try:
                expected = known_app(title)
                if expected:
                    data = await external_games.get_external_game(expected)
                    steam = (data or {}).get("steam") or {}
                    if steam.get("name") and known_app(steam["name"]) == expected:
                        return {"id":f"steam-{expected}","steam_app_id":expected,"title":steam["name"],"cover_url":steam.get("header_image"),"genres":[g.get("description") or g.get("name") for g in (steam.get("genres") or []) if isinstance(g,dict) and (g.get("description") or g.get("name"))],"source":"external"}
                payload = await external_games.search_external_games(title, page=1, size=6)
                return choose_game(title,payload.get("items", []))
            except Exception:
                return None
        async def igdb_lookup():
            try:
                if not get_settings().igdb_enabled:
                    return None
                hits = await igdb.search_many(title, limit=6)
                rows = [igdb.to_game_row(hit) for hit in hits]
                row = choose_game(title,rows)
                if row:
                    row["id"] = f'igdb-{row["igdb_id"]}'
                    row["source"] = "igdb"
                    url = (row.get("source_data") or {}).get("igdb",{}).get("url")
                    if isinstance(url,str) and url.startswith("https://www.igdb.com/games/"):
                        row["detail_url"] = url
                return row
            except Exception:
                return None
        # Parallel read-only lookup; keep the first verified result, including console-only titles.
        tasks = {asyncio.create_task(steam_lookup()), asyncio.create_task(igdb_lookup())}
        try:
            while tasks:
                done, tasks = await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    found = task.result()
                    if found and found.get("id"):
                        return found
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks,return_exceptions=True)
        return None
    tasks = [asyncio.create_task(lookup(t)) for t in titles]
    if not tasks:
        return []
    done, pending = await asyncio.wait(tasks, timeout=18)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    results, seen = [], set()
    for title, task in zip(titles,tasks):
        if task not in done:
            continue
        game = task.result()
        if not game or not game.get("id"):
            continue
        identity = str(game.get("steam_app_id") or game["id"])
        if identity in seen:
            continue
        seen.add(identity)
        result = {"game": ai_features.public_game(game), "matched_title":title}
        if game.get("detail_url"):
            result["game"]["detail_url"] = game["detail_url"]
        results.append(result)
    return results


def place_cards(entries, results):
    """Every recommendation gets an inline card; unknown metadata stays explicitly unverified."""
    by_title = {r["matched_title"]:r for r in results}
    cards = []
    for entry in entries:
        title = entry["title"]
        card = by_title.get(title)
        if card is None:
            expected = known_app(title)
            if expected:
                # Verified identity even if the metadata API is temporarily unavailable.
                card = {"game":{"id":f"steam-{expected}","steam_app_id":expected,"title":title,"cover_url":f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{expected}/header.jpg"}}
            else:
                card = {"game":{"id":"unverified-"+str(entry["start_line"]),"title":title},"unverified":True}
        cards.append({**card,"after_line":entry["after_line"],"matched_title":title})
    return cards
