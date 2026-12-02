"""3단계: Steam App ID 메타데이터 보강 자체 검증 (네트워크 없음)."""
import asyncio
import importlib.util
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "app" / "services" / "ranking_metadata.py"
spec = importlib.util.spec_from_file_location("ranking_metadata_stage3", SOURCE)
metadata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metadata)


@pytest.fixture(autouse=True)
def clean_cache():
    metadata.clear_metadata_cache()
    yield
    metadata.clear_metadata_cache()


def run(coro):
    return asyncio.run(coro)


def sample_ranks(n=100):
    return [
        {"rank": i, "app": 100000 + i, "players": 300000 - i, "peakPlayers": 500000 - i}
        for i in range(1, n + 1)
    ]


def test_real_hashed_image_path():
    assets = {
        "asset_url_format": "steam/apps/1091500/${FILENAME}",
        "header": "8de85f0fe24d47d8498a48c6c8e6fe571e2e76ec/header.jpg",
    }
    assert metadata._asset_url(assets) == (
        "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1091500/"
        "8de85f0fe24d47d8498a48c6c8e6fe571e2e76ec/header.jpg"
    )


@pytest.mark.parametrize("assets", [
    None, {}, {"header": "header.jpg"},
    {"asset_url_format": "https://evil.example/${FILENAME}", "header": "x.jpg"},
    {"asset_url_format": "steam/apps/1/${FILENAME}", "header": "../x.jpg"},
])
def test_unsafe_or_missing_image_is_not_invented(assets):
    assert metadata._asset_url(assets) is None


def test_top100_preserves_ranks_all_games_and_joined_metadata():
    calls = {"browse": [], "details": []}

    async def fake_browse(appids):
        calls["browse"].append(tuple(appids))
        return {app: {"name": f"실제 게임 {app}", "image": f"https://example.com/{app}.jpg"} for app in appids}

    async def fake_genres(app):
        calls["details"].append(app)
        return ["Action", "RPG"]

    rows = sample_ranks()
    local = {100001: {"id": "existing-game", "app": 100001, "title": "기존 게임", "steamGenres": ["전략"]}}
    data = run(metadata.enrich_rankings(rows, catalog_by_app=local,
                                        browse_loader=fake_browse, genre_loader=fake_genres))
    assert len(data) == 100
    assert [x["rank"] for x in data] == list(range(1, 101))
    assert all(x["players"] == rows[i]["players"] for i, x in enumerate(data))
    assert [len(x) for x in calls["browse"]] == [40, 40, 20]
    assert 100001 not in calls["details"]
    assert len(calls["details"]) == 99
    assert data[0]["detailRoute"] == "/game/existing-game"
    assert data[0]["genres"] == ["전략"]
    assert data[0]["inCatalog"] is True
    assert data[1]["detailRoute"] == "/game/steam-100002"
    assert data[1]["genres"] == ["Action", "RPG"]
    assert data[1]["metadataComplete"] is True


def test_partial_failure_keeps_ranks_and_missing_values():
    async def fails_browse(appids):
        raise ValueError("Steam error")

    async def fails_genres(app):
        raise RuntimeError("Steam error")

    rows = sample_ranks(3)
    data = run(metadata.enrich_rankings(rows, catalog_by_app={},
                                        browse_loader=fails_browse, genre_loader=fails_genres))
    assert len(data) == 3
    assert [x["rank"] for x in data] == [1, 2, 3]
    assert [x["name"] for x in data] == ["Steam 앱 100001", "Steam 앱 100002", "Steam 앱 100003"]
    assert all(x["image"] is None and x["genres"] == [] and not x["metadataComplete"] for x in data)


def test_cached_metadata_does_not_refetch_per_ranking_update():
    called = {"browse": 0, "genres": 0}

    async def browse(appids):
        called["browse"] += 1
        return {app: {"name": f"게임 {app}", "image": "https://steam.example/image.jpg"} for app in appids}

    async def genres(app):
        called["genres"] += 1
        return ["어드벤처"]

    ranks = sample_ranks(2)
    run(metadata.enrich_rankings(ranks, catalog_by_app={}, browse_loader=browse, genre_loader=genres))
    run(metadata.enrich_rankings(ranks, catalog_by_app={}, browse_loader=browse, genre_loader=genres))
    assert called == {"browse": 1, "genres": 2}


def test_metadata_does_not_invent_genres_or_name():
    async def browse(appids):
        return {appids[0]: {"name": "", "image": None}}

    async def genres(app):
        return []

    data = run(metadata.enrich_rankings([{"rank": 7, "app": 555, "players": None, "peakPlayers": None}],
                                        catalog_by_app={555: {"id": "local", "title": "기존명"}},
                                        browse_loader=browse, genre_loader=genres))
    assert data[0]["rank"] == 7 and data[0]["name"] == "기존명"
    assert data[0]["genres"] == []
    assert data[0]["metadataComplete"] is False


def test_asset_empty_genre_cannot_cause_rank_loss():
    async def browse(appids):
        return {appids[0]: {"name": "아직 장르 없음", "image": "https://example.com/a.jpg"}}

    async def genres(app):
        return []

    result = run(metadata.enrich_rankings(sample_ranks(1), catalog_by_app={}, browse_loader=browse, genre_loader=genres))
    assert len(result) == 1 and result[0]["genres"] == []
