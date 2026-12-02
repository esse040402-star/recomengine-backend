"""Steam TOP100 랭킹 메타데이터 보강 (2단계 구현에 추가하는 독립 모듈).

순위 원본은 절대 변경하지 않으며, Steam AppID를 기준으로 기존 카탈로그와 결합합니다.
StoreBrowse의 실제 asset 경로를 사용하므로 AppID만으로 이미지 URL을 추측하지 않습니다.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Awaitable, Callable

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
FRONTEND_CATALOG = ROOT / "frontend" / "src" / "data" / "generated" / "catalog.json"
BACKEND_CATALOG = ROOT / "data" / "catalog_apps.json"
ASSET_ORIGIN = "https://shared.akamai.steamstatic.com/store_item_assets/"
METADATA_OK_TTL = 24 * 60 * 60
METADATA_RETRY_TTL = 10 * 60
BATCH_SIZE = 40
DETAIL_CONCURRENCY = 5

# 앱 메타데이터는 랭킹(10분)보다 덜 자주 바뀌므로 별도 캐시합니다.
_metadata_cache: dict[int, tuple[float, dict]] = {}


def clear_metadata_cache() -> None:
    _metadata_cache.clear()
    local_catalog.cache_clear()


@lru_cache(maxsize=1)
def local_catalog() -> dict[int, dict]:
    """기존 React 카탈로그 + 백엔드 AppID 대응표 재사용. 파일이 없어도 동작합니다."""
    result: dict[int, dict] = {}
    try:
        mapping = json.loads(BACKEND_CATALOG.read_text(encoding="utf-8"))
        games = mapping.get("games", {})
        if isinstance(games, dict):
            for client_id, row in games.items():
                if not isinstance(row, dict):
                    continue
                app = row.get("app")
                if type(app) is int and app > 0:
                    result[app] = {"id": client_id, **row}
    except (OSError, ValueError, AttributeError):
        pass

    try:
        rows = json.loads(FRONTEND_CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            app = row.get("app")
            if type(app) is int and app > 0:
                result[app] = {**result.get(app, {}), **row}
    return result


def _asset_url(assets: object) -> str | None:
    """StoreBrowse에서 반환된 해시 경로 기반 공식 Steam 이미지 URL."""
    if not isinstance(assets, dict):
        return None
    template = assets.get("asset_url_format")
    filename = assets.get("header") or assets.get("main_capsule")
    if not isinstance(template, str) or not isinstance(filename, str):
        return None
    if "${FILENAME}" not in template:
        return None
    relative = template.replace("${FILENAME}", filename)
    # Steam CDN 상대 경로만 허용합니다. 외부 도메인·경로 이탈 값은 사용하지 않습니다.
    if (not relative.startswith("steam/apps/") or ".." in relative
            or "\\" in relative or not re.fullmatch(r"[A-Za-z0-9_./?&=%-]+", relative)):
        return None
    return ASSET_ORIGIN + relative


def _clean_genres(items: object) -> list[str]:
    if not isinstance(items, list):
        return []
    result: list[str] = []
    for item in items:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = str(item.get("description") or "").strip()
        else:
            continue
        if name and name not in result:
            result.append(name)
    return result


async def fetch_store_item_metadata(appids: list[int]) -> dict[int, dict]:
    """기존 Steam HTTP 래퍼 재사용. GetItems include_assets의 반환을 경량 처리."""
    if not appids:
        return {}
    from app.config import get_settings
    from app.services import steam

    payload = {
        "ids": [{"appid": appid} for appid in appids],
        "context": {"language": "koreana", "country_code": "KR"},
        "data_request": {"include_assets": True, "include_basic_info": True},
    }
    params = {"input_json": json.dumps(payload, ensure_ascii=False)}
    key = get_settings().steam_api_key
    if key:
        params["key"] = key
    raw = await steam._get_json(
        f"{steam.API}/IStoreBrowseService/GetItems/v1/", params, timeout=20,
    )
    items = (raw.get("response") or {}).get("store_items") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise ValueError("Steam StoreBrowse 응답 형식이 올바르지 않습니다.")
    valid = set(appids)
    output = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        appid = item.get("appid")
        if type(appid) is not int or appid not in valid or item.get("success", 1) not in (1, True):
            continue
        output[appid] = {
            "name": str(item.get("name") or "").strip(),
            "image": _asset_url(item.get("assets")),
        }
    return output


async def fetch_game_genres(appid: int) -> list[str]:
    """이미 구현된 steam.fetch_app_details를 재사용하고 장르만 꺼냅니다."""
    from app.services import steam
    details = await steam.fetch_app_details(appid)
    return _clean_genres(details.get("genres")) if isinstance(details, dict) else []


async def enrich_rankings(
    rankings: list[dict],
    *,
    catalog_by_app: dict[int, dict] | None = None,
    browse_loader: Callable[[list[int]], Awaitable[dict[int, dict]]] | None = None,
    genre_loader: Callable[[int], Awaitable[list[str]]] | None = None,
) -> list[dict]:
    """rank/AppID/접속자 수를 유지한 채 name/image/genres/detailRoute를 보강합니다.

    일부 상점 항목이 누락되거나 장르 조회가 실패해도 TOP100에서 행을 제거하지 않습니다.
    순위는 Steam이 반환한 rank를 그대로 사용하고 새로운 번호를 부여하지 않습니다.
    """
    if not rankings:
        return []
    local = local_catalog() if catalog_by_app is None else catalog_by_app
    browse = browse_loader or fetch_store_item_metadata
    fetch_genres = genre_loader or fetch_game_genres
    appids = list(dict.fromkeys(row["app"] for row in rankings))
    now = time.monotonic()
    missing = [app for app in appids if app not in _metadata_cache or _metadata_cache[app][0] <= now]
    retrieved: dict[int, dict] = {}

    # TOP100 전부를 게임당 1회씩 재요청하지 않고 최대 40개씩 묶어서 수집합니다.
    for start in range(0, len(missing), BATCH_SIZE):
        chunk = missing[start:start + BATCH_SIZE]
        try:
            retrieved.update(await browse(chunk))
        except Exception as exc:
            log.warning("Steam 랭킹 상점 정보 일부 조회 실패: %s", type(exc).__name__)

    gate = asyncio.Semaphore(DETAIL_CONCURRENCY)

    async def resolve(appid: int) -> tuple[int, dict, bool]:
        existing = local.get(appid, {})
        base_genres = _clean_genres(existing.get("steamGenres")) or _clean_genres(existing.get("genres"))
        cached = _metadata_cache.get(appid)
        if cached and cached[0] > now:
            return appid, cached[1], True
        info = retrieved.get(appid) or {}
        genres = base_genres
        genre_ok = bool(genres)
        if not genres:
            async with gate:
                try:
                    genres = _clean_genres(await fetch_genres(appid))
                    genre_ok = bool(genres)
                except Exception as exc:
                    log.warning("Steam 장르 조회 실패 (%s): %s", appid, type(exc).__name__)
        value = {
            "name": info.get("name") or existing.get("title") or existing.get("name") or f"Steam 앱 {appid}",
            "image": info.get("image"),
            "genres": genres,
        }
        # 실패한 보강 데이터는 짧게 재시도하고, 정상 자료만 24시간 재사용합니다.
        complete = bool(info.get("name") and info.get("image") and genre_ok)
        _metadata_cache[appid] = (time.monotonic() + (METADATA_OK_TTL if complete else METADATA_RETRY_TTL), value)
        return appid, value, False

    outcomes = await asyncio.gather(*(resolve(app) for app in appids))
    metadata = {appid: data for appid, data, _ in outcomes}
    result = []
    for row in rankings:
        appid = row["app"]
        existing = local.get(appid, {})
        info = metadata[appid]
        local_id = existing.get("id")
        client_id = local_id if isinstance(local_id, str) and local_id else f"steam-{appid}"
        # 미등록 게임의 /game/steam-<appid> 진입 처리는 다음 프론트 통합 단계에서 연결합니다.
        has_real_name = info["name"] != f"Steam 앱 {appid}"
        enriched = {
            **row,
            **info,
            "clientId": client_id,
            "detailRoute": f"/game/{client_id}",
            "inCatalog": bool(local_id),
            "metadataComplete": bool(has_real_name and info["image"] and info["genres"]),
        }
        result.append(enriched)
    return result
