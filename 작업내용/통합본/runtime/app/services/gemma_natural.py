"""Natural Gemma chat: model selects and explains games; metadata lookup never changes its answer."""
import asyncio
import re

from app.services import aliases, ai_features, external_games

# Recognise ordinary Markdown headings/lists without requiring JSON or a fixed response template.
_LIST = re.compile(r"^\s*(?:#{1,6}\s*)?(?:(?:\d{1,2}[.)]|[-*+])\s+)?(.+?)\s*$")
_MARKER = re.compile(r"^\s*(?:#{1,6}\s*|\d{1,2}[.)]\s+|[-*+]\s+)")
_REC = re.compile(r"추천|비슷한|같은\s*게임|대체|다른\s*(?:게임|작품|\d+\s*개)|recommend", re.I)
_TIP = re.compile(r"공략|초보\s*팁|설정\s*방법|하는\s*법|가이드|tips?\b", re.I)
_NOT_TITLE = re.compile(r"(?:하세요|습니다|됩니다|세요|니다|이다|추천\s*이유|특징|장점|단점|플랫폼|가격|난이도|평가|장르|참고|주의|결론|요약)(?:[.!?。]|\s*:|$)", re.I)


def extract_titles(reply: str, message: str = "") -> list[str]:
    """Extract recommendation titles in model order, not arbitrary titles in explanations."""
    if _TIP.search(message) and not _REC.search(message):
        return []
    titles = []
    for line in reply.splitlines():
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
        if title not in titles:
            titles.append(title)
    return titles[:12]


def key(title):
    # Ignore punctuation and trademarks but never substitute a similar game.
    return ai_features.norm_title(aliases.canonical(title or ""))


async def match_cards(titles, games, *, external=True):
    index = {key(g.get("title")): g for g in games if g.get("title")}
    async def lookup(title):
        k = key(title)
        if not k:
            return None
        if k in index:
            return index[k]
        if not external:
            return None
        try:
            payload = await external_games.search_external_games(title, page=1, size=4)
            return next((g for g in payload.get("items", []) if key(g.get("title")) == k and g.get("id")), None)
        except Exception:
            return None
    # A slow metadata server must not block the AI answer indefinitely.
    tasks = [asyncio.create_task(lookup(t)) for t in titles]
    if not tasks:
        return []
    done, pending = await asyncio.wait(tasks, timeout=12)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    results, seen = [], set()
    for task in tasks:
        if task not in done:
            continue
        game = task.result()
        if not game or not game.get("id"):
            continue
        identity = str(game.get("steam_app_id") or game["id"])
        if identity in seen:
            continue
        seen.add(identity)
        results.append({"game": ai_features.public_game(game)})
    return results
