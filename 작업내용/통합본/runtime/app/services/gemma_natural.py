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
from app.services import aliases, ai_features, external_games, igdb, steam, games_repo, catalog_traits
from datetime import date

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
    "id,title,genres,tags,platforms,release_date,playtime_hours,price_info,cover_url,steam_app_id,"
    "steam_name:source_data->team_export->>steam_name,"
    "steam_name_ko:source_data->team_export->>steam_name_ko,"
    "igdb_name:source_data->team_export->>igdb_name,"
    "refresh_steam_name:source_data->steam_refresh->>name,"
    "refresh_igdb_name:source_data->igdb_refresh->>name"
)
CHAT_BASIC_COLUMNS = "id,title,genres,tags,platforms,release_date,playtime_hours,price_info,cover_url,steam_app_id"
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



# Fallback only: explicit genre/camera requirements are AND conditions, not
# interchangeable scores. Generic Action/Multiplayer alone cannot satisfy TPS.
_FEATURES = [
    ("3인칭",r"3\s*인칭|삼인칭|third[\s-]*person|\btps\b",{"third person","third person shooter","third person perspective","third-person shooter"}),
    ("1인칭",r"1\s*인칭|일인칭|first[\s-]*person|\bfps\b",{"first person","first person shooter","first person perspective","fps"}),
    ("슈팅",r"총\s*(?:게임|쏘|격)|슈팅|총격|shoot(?:er|ing)|\bfps\b|\btps\b",{"shooter","shooting","third person shooter","third-person shooter","first person shooter","fps","tps","tactical shooter","hero shooter","looter shooter","shoot 'em up","twin stick shooter"}),
    ("오픈월드",r"오픈\s*월드|open[\s-]*world",{"open world","open world survival craft"}),
    ("공포",r"공포|호러|horror",{"horror","survival horror","psychological horror"}),
    ("생존",r"생존|서바이벌|survival",{"survival","survival horror","open world survival craft"}),
    ("RPG",r"\brpg\b|롤플레잉|롤\s*플레잉",{"rpg","role-playing (rpg)","action rpg","jrpg","crpg","turn-based rpg"}),
    ("퍼즐",r"퍼즐|puzzle",{"puzzle","puzzle platformer"}),
    ("전략",r"전략|strategy|\brts\b",{"strategy","real time strategy","rts","turn-based strategy","tactical"}),
    ("레이싱",r"레이싱|경주|racing",{"racing","driving"}),
    ("로그라이크",r"로그라(?:이크|이트)|rogue[\s-]*li(?:ke|te)",{"roguelike","roguelite","action roguelike"}),
    ("협동",r"협동|코옵|co[\s-]*op|친구랑|친구와",{"co-op","online co-op","local co-op","campaigncoop","onlinecoop"}),
    ("싱글플레이",r"싱글|혼자|single[\s-]*player",{"singleplayer"}),
    ("멀티플레이",r"멀티|multiplayer",{"multiplayer","co-op","pvp"}),
    ("턴제",r"턴제|turn[\s-]*based",{"turn-based","turn-based strategy","turn-based combat","turn-based rpg"}),
    ("스토리",r"스토리|서사|story[\s-]*rich",{"story rich","narrative","story driven"}),
    ("소울라이크",r"소울라이크|souls[\s-]*like",{"soulslike"}),
    ("시뮬레이션",r"시뮬레이션|simulation",{"simulation","simulator"}),
    ("액션",r"액션|\baction\b",{"action","action-adventure","action rpg"}),
    ("무료",r"무료|free[\s-]*to[\s-]*play",{"free to play"}),
    ("2D",r"\b2d\b|횡스크롤",{"2d","side-scroller"}),
    ("탑다운",r"탑다운|탑\s*뷰|top[\s-]*down|isometric",{"top-down","isometric"}),
]
_GENERIC = {"action","adventure","indie","casual","singleplayer","multiplayer","atmospheric","3d","steam achievements","steam cloud","full controller support","family sharing","in-app purchases","partial controller support","steam trading cards","remote play together"}
def feature_token(value):
    raw=re.sub(r"[\s_-]+"," ",str(value).strip().casefold())
    return catalog_traits.canonical(raw)

def features(game):
    vals=list(game.get("genres") or [])+list(game.get("tags") or [])
    out={feature_token(v) for v in vals if isinstance(v,str)}
    # Expand compound metadata, never infer camera from the generic action genre.
    if out & {"third person shooter","third person perspective","tps"}:
        out.add("third person")
    if out & {"first person shooter","first person perspective","fps"}:
        out.add("first person")
    if out & {"third person shooter","first person shooter","fps","tps","tactical shooter","hero shooter","looter shooter","twin stick shooter"}:
        out.add("shooter")
    if out & {"online co op","local co op","co op","co operative"}:
        out.add("co-op")
    if out & {"turn based strategy","turn based combat","turn based rpg","turn based"}:
        out.add("turn-based")
    if out & {"free to play"}:
        out.add("free to play")
    return out

def query_requirements(text):
    required, forbidden = [], []
    for label,pattern,values in _FEATURES:
        matches=list(re.finditer(pattern,text,re.I))
        if not matches:
            continue
        neg=any(re.match(r"\s*(?:게임)?\s*(?:은|는|을|를|이|가)?\s*(?:제외|빼|말고|싫|아닌|아니)",text[m.end():]) for m in matches)
        group=(label,{feature_token(v) for v in values}|values)
        (forbidden if neg else required).append(group)
    # FPS/TPS are distinct and explicit. If the user requests both, either camera
    # is acceptable; still require shooting.
    camera=[g for g in required if g[0] in {"1인칭","3인칭"}]
    if len(camera)==2:
        required=[g for g in required if g not in camera]+[("1·3인칭",camera[0][1]|camera[1][1])]
    return required,forbidden

def fallback_context(message,messages,games):
    required,forbidden=query_requirements(message)
    # Inherit constraints only for an explicit continuation; new standalone requests
    # do not pick up an obsolete genre.
    if _FOLLOWUP.search(message):
        prior=next((m["content"] for m in reversed(messages[:-1]) if m.get("role")=="user" and _REC.search(m.get("content",""))),"")
        prev_req,prev_no=query_requirements(prior)
        if not required:
            required=prev_req
        forbidden+=prev_no
    intent=ai_features.rule_intent(message,ai_features.vocabulary(games),games)
    blocked=set()
    if _FOLLOWUP.search(message):
        previous=next((m.get("content","") for m in reversed(messages[:-1]) if m.get("role")=="assistant"),"")
        if re.search(r"제외|빼|말고|추가|다른|더|another",message,re.I):
            index=TitleIndex(games)
            for e in recommendation_entries(previous,"게임 추천"):
                g=index.choose(e["title"])
                if g:
                    blocked.add(app_id(g))
    for game in games:
        if any(len(key(n))>=3 and re.search(re.escape(n)+r"\s*(?:은|는|을|를)?\s*(?:빼|제외|말고|이미|했)",message,re.I) for n in game_names(game)):
            blocked.add(app_id(game))
    refs=[]
    if re.search(r"비슷|같은|같이|유사|like\b",message,re.I):
        index=TitleIndex(games)
        for name in intent["liked_games"]:
            row=index.choose(name)
            if row:
                refs.append(row)
                blocked.add(app_id(row))
    return required,forbidden,intent,blocked,refs

def meets_request(game,context):
    required,forbidden,intent,blocked,_=context
    toks=features(game)
    if app_id(game) in blocked or any(not (toks&group) for _,group in required) or any(toks&group for _,group in forbidden):
        return False
    platform=ai_features.platform_keys(game.get("platforms"))
    if intent.get("platforms") and not platform.intersection(intent["platforms"]):
        return False
    if intent.get("exclude_platforms") and not (platform-set(intent["exclude_platforms"])):
        return False
    if intent.get("max_hours") and (not game.get("playtime_hours") or game["playtime_hours"]>intent["max_hours"]):
        return False
    if intent.get("prefer",{}).get("avoid_difficult") and toks&{"difficult","soulslike","hard","challenging"}:
        return False
    try:
        if game.get("release_date") and date.fromisoformat(game["release_date"])>date.today():
            return False
    except (ValueError,TypeError):
        pass
    return True

def fallback_slots(slots,rows,message,messages,original_reply,context):
    required,forbidden,intent,blocked,refs=context
    anchors=refs+[slot[1] for slot in slots if slot]
    # Missing titles may still have real metadata (e.g. a row lacking its image).
    all_index=TitleIndex(rows)
    for entry in recommendation_entries(original_reply,message):
        row=all_index.choose(entry["title"])
        if row and row not in anchors:
            anchors.append(row)
    taken={app_id(slot[1]) for slot in slots if slot}|blocked
    hints={feature_token(t) for t in intent.get("tags",[])+intent.get("genres",[])}
    # Model descriptions are only a relevance hint; DB metadata is the evidence.
    described,_=query_requirements(original_reply)
    described_tokens=set().union(*(g for _,g in described)) if described else set()
    ranking=[]
    for game in rows:
        if not eligible_game(game) or app_id(game) in taken or not meets_request(game,context):
            continue
        toks=features(game)
        distinct=toks-_GENERIC
        best=0.0
        overlap=set()
        for anchor in anchors:
            shared=distinct&(features(anchor)-_GENERIC)
            sim=ai_features.similarity(game,anchor)
            score=sim*100+min(5,len(shared))*7
            if score>best:
                best,overlap=score,shared
        hint_hits=distinct&(hints|described_tokens)
        # Never fill with only a ubiquitous genre or generic platform label.
        if not required and not (overlap or hint_hits):
            continue
        if not required and best<12 and not hint_hits:
            continue
        score=100*len(required)+best+12*len(hint_hits)
        labels=[label for label,_ in required]
        reason=labels or sorted(overlap or hint_hits)[:3]
        if not reason:
            continue
        ranking.append((score,game,reason))
    ranking.sort(key=lambda x:(-x[0],key(x[1]["title"]),app_id(x[1])))
    choices=iter(ranking)
    for i,slot in enumerate(slots):
        if slot:
            continue
        for _,game,reason in choices:
            if app_id(game) in taken:
                continue
            taken.add(app_id(game))
            title=game["title"]
            # No invented narrative or ratings: state the confirmed matching features.
            explanation=" · ".join(reason[:4])+" 요소를 갖춘 게임으로, 요청하신 플레이 방식과 가까운 선택지예요."
            slots[i]=({"title":title},game,[title,explanation])
            break
    return slots

def render_verified(slots, target):
    sections=[slot for slot in slots if slot]
    if not sections:
        return "요청하신 조건에 맞는 게임을 찾기 어려워요. 선호하는 장르나 플레이 방식을 조금 넓혀 볼까요?",[]
    lines=["요청하신 조건에 맞는 게임을 추천해 드릴게요.",""]
    cards=[]
    for i,(entry,row,block) in enumerate(sections,1):
        heading=re.sub(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?\d{1,2}[.)]\s*","",block[0]).strip()
        # Use the identified title for a clean heading; preserve the model's explanation text.
        lines.append(f"{i}. **{entry['title']}**")
        lines.extend(block[1:])
        cards.append(card_for({**entry,"after_line":len(lines)-1},row))
        lines.append("")
    return "\n".join(lines).rstrip(),cards


async def verify_recommendations(reply, message, messages, games, retry, *, timeout=45):
    entries=recommendation_entries(reply,message)
    if not entries and not _REQUESTED.search(message):
        return reply,[]
    index=TitleIndex([g for g in games if eligible_game(g)])
    used=set()
    slots=verified_sections(reply,entries,index,used)
    request_count=_REQUESTED.search(message)
    target=min(12,max(1,int(request_count.group(1)))) if request_count else len(slots)
    # Leave the original answer byte-for-byte unchanged when everything is valid.
    if slots and all(slots) and len(slots)==target:
        return reply,[card_for(entry,row) for entry,row,_ in slots]
    slots=slots[:target]
    used={app_id(slot[1]) for slot in slots if slot}
    slots.extend([None]*max(0,target-len(slots)))
    missing=sum(slot is None for slot in slots)
    context=fallback_context(message,messages,games)
    if missing and timeout>0:
        excluded=[e["title"] for e in entries]
        try:
            candidates_pool=[g for g in index.by_app.values() if meets_request(g,context)]
            repair=await asyncio.wait_for(retry(replacement_prompt(messages,candidates_pool,used,excluded,missing)),timeout=timeout)
            candidates=verified_sections(repair,recommendation_entries(repair,"게임 추천"),index,set(used))
            replacements=iter(slot for slot in candidates if slot and meets_request(slot[1],context) and key(slot[0]["title"]) not in {key(t) for t in excluded})
            slots=[slot if slot else next(replacements,None) for slot in slots]
        except Exception:
            # Never leak invalid recommendations or fail the valid part of the answer.
            pass
    if any(slot is None for slot in slots):
        slots=fallback_slots(slots,games,message,messages,reply,context)
    return render_verified(slots,target)
