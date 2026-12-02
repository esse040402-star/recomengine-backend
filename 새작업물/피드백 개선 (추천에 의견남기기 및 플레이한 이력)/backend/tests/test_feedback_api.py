import os

os.environ["USE_MOCK_DB"] = "true"

from fastapi.testclient import TestClient

from app.main import app


def test_feedback_api_requires_login_and_replaces_one_row():
    with TestClient(app) as client:
        assert client.get("/api/feedback/games").status_code == 401
        assert client.post("/api/feedback/recalculate-latest").status_code == 401
        games = client.get("/api/games", params={"limit": 1}).json()["items"]
        game_id = games[0]["id"]
        alice = {"Authorization": "Bearer mock-feedback-alice"}
        bob = {"Authorization": "Bearer mock-feedback-bob"}

        first = client.put(f"/api/feedback/games/{game_id}", headers=alice, json={"choice": "dislike"})
        assert first.status_code == 200
        assert first.json()["choice"] == "dislike"

        second = client.put(
            f"/api/feedback/games/{game_id}", headers=alice,
            json={"choice": "exclude", "reason": "already_played"},
        )
        assert second.status_code == 200
        assert second.json()["choice"] == "exclude"
        assert second.json()["reason"] == "already_played"

        alice_rows = client.get("/api/feedback/games", headers=alice).json()["items"]
        bob_rows = client.get("/api/feedback/games", headers=bob).json()["items"]
        assert len([row for row in alice_rows if row["game_id"] == game_id]) == 1
        assert next(row for row in alice_rows if row["game_id"] == game_id)["choice"] == "exclude"
        assert not [row for row in bob_rows if row["game_id"] == game_id]

        deleted = client.delete(f"/api/feedback/games/{game_id}", headers=alice)
        assert deleted.status_code == 200 and deleted.json()["deleted"] is True
        assert not [row for row in client.get("/api/feedback/games", headers=alice).json()["items"] if row["game_id"] == game_id]


def test_feedback_exclusion_reason_validation():
    with TestClient(app) as client:
        games = client.get("/api/games", params={"limit": 1}).json()["items"]
        game_id = games[0]["id"]
        alice = {"Authorization": "Bearer mock-feedback-validation"}
        assert client.put(f"/api/feedback/games/{game_id}", headers=alice, json={"choice": "exclude"}).status_code == 422
        assert client.put(
            f"/api/feedback/games/{game_id}", headers=alice,
            json={"choice": "like", "reason": "already_played"},
        ).status_code == 422

def test_feedback_api_resolves_frontend_steam_app_id():
    with TestClient(app) as client:
        game = client.get("/api/games", params={"q": "Elden Ring"}).json()["items"][0]
        detail = client.get(f"/api/games/{game['id']}").json()
        steam_app_id = detail["steam_app_id"]
        assert steam_app_id is not None
        alice = {"Authorization": "Bearer mock-feedback-steam-id"}

        saved = client.put(
            f"/api/feedback/steam/{steam_app_id}",
            headers=alice,
            json={"choice": "great_fit"},
        )
        assert saved.status_code == 200
        rows = client.get("/api/feedback/games", headers=alice).json()["items"]
        row = next(item for item in rows if item["game_id"] == game["id"])
        assert row["games"]["steam_app_id"] == steam_app_id

        deleted = client.delete(f"/api/feedback/steam/{steam_app_id}", headers=alice)
        assert deleted.status_code == 200 and deleted.json()["deleted"] is True

def test_recalculate_latest_is_a_safe_noop_without_completed_session():
    with TestClient(app) as client:
        response = client.post(
            "/api/feedback/recalculate-latest",
            headers={"Authorization": "Bearer mock-feedback-no-session"},
        )
        assert response.status_code == 200
        assert response.json() == {
            "refreshed": False,
            "session_id": None,
            "recommendations": [],
        }
