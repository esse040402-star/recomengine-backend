"""Natural Gemma chat: model selects and explains games; metadata lookup never changes its answer."""
import asyncio
import csv
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from app.config import get_settings
from app.services import aliases, ai_features, external_games, igdb, steam, games_repo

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
            title = item.strip()  # Colons and dashes are often part of an official game title.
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
    title = aliases.canonical(title or "")
    title = re.sub(r"[™®©]", "", title)
    title = unicodedata.normalize("NFKD", title)
    return "".join(c for c in unicodedata.normalize("NFC", "".join(c for c in title if not unicodedata.combining(c))).casefold() if c.isalnum())


# Only known edition suffixes can differ. Do not match sequels or similar games.
_EDITION = re.compile(r"(?:\s*[:–—-]\s*|\s+)(?:complete edition|game of the year edition|goty edition|director['’]?s cut|definitive edition|standard edition|remastered|remaster|remastered edition|enhanced edition|ultimate edition|deluxe edition|premium edition|gold edition|revolution)\s*$", re.I)
def edition_key(title):
    clean = re.sub(r"[™®©]", "", title or "")
    clean = _EDITION.sub("", clean).strip()
    return key(clean)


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

# Card matching reads all available DB names, not just its localized display title.
# The shipped team catalog supplies alternate names for the same Steam AppID.
ROOT = Path(__file__).resolve().parents[2]
CHAT_COLUMNS = (
    "id,title,genres,tags,platforms,release_date,price_info,cover_url,steam_app_id,"
    "steam_name:source_data->team_export->>steam_name,"
    "steam_name_ko:source_data->team_export->>steam_name_ko,"
    "igdb_name:source_data->team_export->>igdb_name,"
    "refresh_steam_name:source_data->steam_refresh->>name,"
    "refresh_igdb_name:source_data->igdb_refresh->>name"
)
CHAT_BASIC_COLUMNS = "id,title,genres,tags,platforms,release_date,price_info,cover_url,steam_app_id"
NAME_FIELDS = ("title","name","steam_name","steam_name_ko","igdb_name","refresh_steam_name","refresh_igdb_name")
ROMAN = {"ii":"2","iii":"3","iv":"4","v":"5","vi":"6","vii":"7","viii":"8","ix":"9","x":"10"}

@lru_cache(maxsize=1)
def catalog_rows():
    rows = {}
    try:
        data = json.loads((ROOT/"data/catalog_apps.json").read_text(encoding="utf-8"))
        for row in data["games"].values():
            app = str(row.get("app") or "")
            if app.isdigit() and row.get("title"):
                rows[app] = {"id":f"steam-{app}","steam_app_id":int(app),"title":row["title"],"source":"catalog"}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        path = ROOT.parent/"RecomEngine3/quick_survey/data/games.csv"
        with path.open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                app = str(row.get("steam_app_id") or "")
                if not app.isdigit():
                    continue
                title = row.get("steam_name") or row.get("steam_name_ko") or row.get("igdb_name")
                if not title:
                    continue
                existing = rows.setdefault(app,{"id":f"steam-{app}","steam_app_id":int(app),"title":title,"source":"catalog"})
                for field in ("steam_name","steam_name_ko","igdb_name"):
                    if row.get(field):
                        existing[field] = row[field]
                if row.get("steam_header_image"):
                    existing["cover_url"] = row["steam_header_image"]
    except (OSError, ValueError, TypeError):
        pass
    return rows


def merge_catalog(games, *, database_only=False):
    # Prefer current DB data. Catalog-only records are read-only metadata fallbacks,
    # not newly inserted games or candidates for the AI to choose from.
    catalog = catalog_rows()
    rows = []
    present = set()
    for game in games:
        app = app_id(game)
        extra = catalog.get(app, {})
        row = {**extra, **game}
        for field in NAME_FIELDS[1:]:
            if not row.get(field) and extra.get(field):
                row[field] = extra[field]
        if database_only:
            # Catalog aliases can aid identity, but cannot certify database image availability.
            row["cover_url"] = game.get("cover_url")
        elif not row.get("cover_url") and extra.get("cover_url"):
            row["cover_url"] = extra["cover_url"]
        rows.append(row)
        if app:
            present.add(app)
    if not database_only:
        rows.extend(row for app,row in catalog.items() if app not in present)
    return rows


async def load_chat_catalog(*, database_only=False):
    try:
        games = await asyncio.wait_for(games_repo.load_all_games(CHAT_COLUMNS), timeout=7)
    except Exception:
        try:
            games = await asyncio.wait_for(games_repo.load_all_games(CHAT_BASIC_COLUMNS), timeout=5)
        except Exception:
            games = []
    return merge_catalog(games, database_only=database_only)


def game_names(game):
    values = [game.get(f) for f in NAME_FIELDS]
    source = game.get("source_data") or {}
    if isinstance(source,dict):
        for provider in ("team_export","steam_refresh","igdb_refresh","igdb"):
            obj = source.get(provider) or {}
            if isinstance(obj,dict):
                values.extend(obj.get(f) for f in NAME_FIELDS)
    return [v for v in values if isinstance(v,str) and v.strip()]


def number_key(title):
    clean = _EDITION.sub("", re.sub(r"[™®©]","",title or "")).strip()
    clean = re.sub(r"(?<![A-Za-z0-9])(?:II|III|IV|V|VI|VII|VIII|IX|X)(?![A-Za-z0-9])",
                   lambda m:ROMAN[m.group().lower()],clean,flags=re.I)
    return key(clean)


def unique_identity(rows):
    if not rows:
        return None
    identities = {app_id(g) or str(g.get("id") or "") for g in rows}
    return rows[0] if len(identities)==1 else None


class TitleIndex:
    def __init__(self, games):
        self.by_app, self.exact, self.edition, self.number = {}, {}, {}, {}
        for game in games:
            if app_id(game):
                self.by_app.setdefault(app_id(game), game)
            for name in game_names(game):
                for index, k in ((self.exact,key(name)),(self.edition,edition_key(name)),(self.number,number_key(name))):
                    if k:
                        index.setdefault(k,[]).append(game)

    def choose(self,title):
        expected = known_app(title)
        if expected and str(expected) in self.by_app:
            return self.by_app[str(expected)]
        for index, k in ((self.exact,key(title)),(self.edition,edition_key(title)),(self.number,number_key(title))):
            if k in index:
                found = unique_identity(index[k])
                if found:
                    return found
                # Exact ambiguous names must not be resolved by guessing an edition.
                return None
        return None


def choose_game(title, games):
    return TitleIndex(games).choose(title)


async def store_lookup(title):
    """Steam's own search, then validate the selected app with its official details."""
    try:
        query = aliases.canonical(title)
        payload = await steam._get_json("https://store.steampowered.com/api/storesearch/",
                                       {"term":query,"l":"english","cc":"kr"},timeout=5)
        candidates = [{"id":f"steam-{x['id']}","steam_app_id":x["id"],"title":x["name"]}
                      for x in payload.get("items",[]) if x.get("type")=="app" and x.get("id") and x.get("name")]
        found = choose_game(query,candidates)
        if not found:
            return None
        app = app_id(found)
        details = await steam._get_json("https://store.steampowered.com/api/appdetails",
                                       {"appids":app,"l":"english","cc":"kr"},timeout=6)
        data = (details.get(app) or {}).get("data") or {}
        if data.get("type")!="game" or str(data.get("steam_appid"))!=app:
            return None
        if not choose_game(query,[{"id":found["id"],"steam_app_id":int(app),"title":data.get("name")}]):
            return None
        return {**found,"title":data["name"],"cover_url":data.get("header_image"),
                "genres":[x["description"] for x in data.get("genres",[]) if x.get("description")],"source":"steam"}
    except Exception:
        return None


async def match_cards(titles, games, *, external=True):
    index = TitleIndex(games)
    async def lookup(title):
        game = index.choose(title)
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
        tasks = {asyncio.create_task(steam_lookup()), asyncio.create_task(igdb_lookup()), asyncio.create_task(store_lookup(title))}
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
        # Keep the verified AppID in every DTO, even if the source uses app/appid.
        public = ai_features.public_game(game)
        app = app_id(game)
        if app.isdigit():
            public["steam_app_id"] = int(app)
            public["cover_url"] = public.get("cover_url") or f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app}/header.jpg"
        result = {"game": public, "matched_title":title}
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


# Recommendation-only output validation. No ranking, scoring or new selection
# criteria are added to the initial Gemma call.
_FOLLOWUP = re.compile(r"제외|빼고|빼줘|말고|추가|더\s*(?:줘|알려|찾아|보여)|다른\s*\d|another|exclude", re.I)
_ADVICE = re.compile(r"(?:무기|빌드|스탯|장비|스킬|캐릭터|직업|설정|모드|공략|팁|그래픽|옵션)\s*(?:을|를|좀)?\s*추천",re.I)
_NUMBERED = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?\d{1,2}[.)]\s+")
_REQUESTED = re.compile(r"(?<!\d)(\d{1,2})\s*(?:개|편|종|가지)")

def is_recommendation(message, history=()):
    if (_TIP.search(message) or _ADVICE.search(message)) and not re.search(r"게임\s*(?:을|만|좀)?\s*(?:\d+\s*(?:개|편|종)\s*)?추천",message):
        return False
    if _REC.search(message):
        return True
    return bool(_FOLLOWUP.search(message) and any(
        m.get("role")=="user" and _REC.search(m.get("content","")) for m in history[-8:]
    ))


def recommendation_entries(reply, message):
    # Prefer the outer numbered game sections over nested feature bullets.
    entries = extract_entries(reply,message)
    lines = reply.split("\n")
    numbered = [e for e in entries if _NUMBERED.match(lines[e["start_line"]])]
    if not numbered:
        return entries
    for i,e in enumerate(numbered):
        if i+1<len(numbered):
            end = numbered[i+1]["start_line"]-1
        else:
            end = len(lines)-1
            for j in range(e["start_line"]+2,len(lines)):
                if not lines[j-1].strip() and re.match(r"^\s*(?:\*\*)?(?:혹시|참고로|원하시면|이 중|이중|이 게임들|추가로|어떤 게임|취향에 따라|즐거운|추천드린|위 게임|더 궁금|마음에 드는)",lines[j]):
                    end=j-1
                    break
        while end>e["start_line"] and not lines[end].strip():
            end-=1
        e["after_line"]=end
    return numbered


def eligible_game(game):
    # Do not invent an image URL, accept a snapshot-only record, or infer a Steam ID.
    app = str(game.get("steam_app_id") or "")
    cover = game.get("cover_url")
    if not (game.get("id") and game.get("title") and app.isdigit() and int(app)>0 and isinstance(cover,str)):
        return False
    try:
        parsed=urlsplit(cover)
        return parsed.scheme=="https" and bool(parsed.hostname) and not parsed.username and not parsed.password and not re.search(r"fallback|placeholder",parsed.path,re.I)
    except ValueError:
        return False


def verified_sections(reply, entries, index, used=None):
    used = set() if used is None else used
    lines=reply.split("\n")
    slots=[]
    for entry in entries:
        row=index.choose(entry["title"])
        if not row or not eligible_game(row) or app_id(row) in used:
            slots.append(None)
            continue
        used.add(app_id(row))
        slots.append((entry,row,lines[entry["start_line"]:entry["after_line"]+1]))
    return slots


def card_for(entry,row):
    return {"game":ai_features.public_game(row),"matched_title":entry["title"],"after_line":entry["after_line"]}


def replacement_prompt(messages, rows, used, excluded, missing):
    # The catalog is supplied ONLY to the repair call, never to the free initial call.
    titles=[]
    for g in rows:
        if app_id(g) in used:
            continue
        name=g.get("steam_name") or g.get("igdb_name") or g["title"]
        if isinstance(name,str) and name.strip():
            titles.append(name.replace("\n"," ").replace("|"," "))
    choices=" | ".join(sorted(set(titles),key=str.casefold))
    # A huge future catalog must not cause the 8k-context model to lose the question.
    # If it exceeds this budget, ask the model to choose again and still verify every result.
    available=("다음 실제 DB 게임 목록에서만 선택: "+choices) if len(choices)<=16000 else "실제 Steam 출시 게임에서 다시 선택하고 영어 공식 제목을 써 주세요."
    recent=[{"role":m["role"],"content":m["content"][:800]} for m in messages[-5:] if m["role"] in ("user","assistant")]
    system=[m for m in messages if m["role"]=="system"]
    prompt=(f"직전 추천 중 DB에 이미지와 Steam ID가 없는 항목만 교체해야 합니다. "
            f"현재 사용자 조건과 제외 요청을 유지하면서 대체 게임 {missing}개만 추천하세요. "
            f"이미 채택했거나 제외된 제목은 절대 반복하지 마세요: {', '.join(excluded)}. "
            "게임마다 번호와 영어 공식 제목을 한 줄에 쓰고 다음 줄에 기존 요청 분량에 맞는 추천 이유를 작성하세요. "
            "서론이나 마무리 없이 게임 항목만 작성하세요. "
            +available)
    return system+recent+[{"role":"user","content":prompt}]


def render_verified(slots, target):
    sections=[slot for slot in slots if slot]
    if not sections:
        return "현재 등록된 게임 중 조건에 맞고 이미지까지 확인된 게임을 찾지 못했어요. 조건을 조금 바꿔 다시 요청해 주세요.",[]
    lines=["요청하신 조건을 바탕으로 현재 게임 정보와 이미지가 등록된 게임을 추천해 드릴게요.",""]
    cards=[]
    for i,(entry,row,block) in enumerate(sections,1):
        heading=re.sub(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?\d{1,2}[.)]\s*","",block[0]).strip()
        # Use the identified title for a clean heading; preserve the model's explanation text.
        lines.append(f"{i}. **{entry['title']}**")
        lines.extend(block[1:])
        cards.append(card_for({**entry,"after_line":len(lines)-1},row))
        lines.append("")
    if len(sections)<target:
        lines.append(f"현재 DB에서 확인된 게임은 {len(sections)}개입니다. 나머지는 확인되지 않아 제외했어요.")
    return "\n".join(lines).rstrip(),cards


async def verify_recommendations(reply, message, messages, games, retry, *, timeout=45):
    entries=recommendation_entries(reply,message)
    if not entries:
        return reply,[]
    index=TitleIndex([g for g in games if eligible_game(g)])
    used=set()
    slots=verified_sections(reply,entries,index,used)
    request_count=_REQUESTED.search(message)
    target=min(12,max(1,int(request_count.group(1)))) if request_count else len(slots)
    # Leave the original answer byte-for-byte unchanged when everything is valid.
    if all(slots) and len(slots)==target:
        return reply,[card_for(entry,row) for entry,row,_ in slots]
    slots=slots[:target]
    used={app_id(slot[1]) for slot in slots if slot}
    slots.extend([None]*max(0,target-len(slots)))
    missing=sum(slot is None for slot in slots)
    if missing and timeout>0:
        excluded=[e["title"] for e in entries]
        try:
            repair=await asyncio.wait_for(retry(replacement_prompt(messages,list(index.by_app.values()),used,excluded,missing)),timeout=timeout)
            candidates=verified_sections(repair,recommendation_entries(repair,"게임 추천"),index,used)
            replacements=iter(slot for slot in candidates if slot and key(slot[0]["title"]) not in {key(t) for t in excluded})
            slots=[slot if slot else next(replacements,None) for slot in slots]
        except Exception:
            # Never leak invalid recommendations or fail the valid part of the answer.
            pass
    return render_verified(slots,target)
