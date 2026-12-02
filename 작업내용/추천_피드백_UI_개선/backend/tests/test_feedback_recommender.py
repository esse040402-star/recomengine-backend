from app.services.feedback_recommender import recommend_with_feedback


GAMES = [
    {"id": "action-1", "title": "Action One", "genres": ["Action"], "tags": ["Singleplayer"], "platforms": ["PC"]},
    {"id": "action-2", "title": "Action Two", "genres": ["Action"], "tags": ["Singleplayer"], "platforms": ["PC"]},
    {"id": "cozy-1", "title": "Cozy One", "genres": ["Casual"], "tags": ["Relaxing"], "platforms": ["PC"]},
    {"id": "strategy-1", "title": "Strategy One", "genres": ["Strategy"], "tags": ["Turn-based"], "platforms": ["PC"]},
]
AXES = [50, 50, 50, 50, 50, 50]
PREFS = {"platforms": ["pc"], "avoid": []}


def by_id(rows, game_id):
    return next(row for row in rows if row["game_id"] == game_id)


def test_exclude_removes_only_the_selected_game():
    rows = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "exclude", "reason": "already_played"}],
        limit=10,
    )
    ids = {row["game_id"] for row in rows}
    assert "action-1" not in ids
    assert "action-2" in ids
    assert "cozy-1" in ids


def test_great_fit_boosts_similar_games():
    baseline = recommend_with_feedback(AXES, GAMES, PREFS, [], limit=10)
    changed = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "great_fit"}],
        limit=10,
    )
    assert by_id(changed, "action-2")["match_score"] > by_id(baseline, "action-2")["match_score"]


def test_not_fit_penalizes_similar_games():
    baseline = recommend_with_feedback(AXES, GAMES, PREFS, [], limit=10)
    changed = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "not_fit"}],
        limit=10,
    )
    assert by_id(changed, "action-2")["match_score"] < by_id(baseline, "action-2")["match_score"]


def test_like_and_dislike_are_feature_axis_feedback():
    baseline = recommend_with_feedback(AXES, GAMES, PREFS, [], limit=10)
    liked = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "like"}],
        limit=10,
    )
    disliked = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "dislike"}],
        limit=10,
    )
    # With neutral baseline axes, liking Action moves the profile toward physical/competition.
    assert by_id(liked, "action-2")["match_score"] > by_id(baseline, "action-2")["match_score"]
    assert by_id(disliked, "action-2")["match_score"] < by_id(baseline, "action-2")["match_score"]


def test_recalculation_is_idempotent_from_same_feedback_state():
    feedback = [{"game_id": "action-1", "choice": "great_fit"}]
    first = recommend_with_feedback(AXES, GAMES, PREFS, feedback, limit=10)
    second = recommend_with_feedback(AXES, GAMES, PREFS, feedback, limit=10)
    assert first == second

def test_database_trait_vectors_override_tag_heuristics():
    vectors = {
        "action-1": [10, 50, 50, 50, 50, 50],
        "action-2": [10, 50, 50, 50, 50, 50],
        "cozy-1": [50, 50, 50, 50, 90, 50],
        "strategy-1": [50, 90, 50, 50, 50, 50],
    }
    baseline = recommend_with_feedback(AXES, GAMES, PREFS, [], limit=10, trait_vectors=vectors)
    liked = recommend_with_feedback(
        AXES, GAMES, PREFS,
        [{"game_id": "action-1", "choice": "like"}],
        limit=10,
        trait_vectors=vectors,
    )
    assert by_id(liked, "action-2")["match_score"] > by_id(baseline, "action-2")["match_score"]
    assert by_id(liked, "action-2")["algorithm_version"] == "axis-tag-v2-feedback-trait-data"


def test_trait_vector_allows_candidate_without_matching_tags():
    games = [
        {"id": "anchor", "title": "Anchor", "genres": ["Action"], "tags": [], "platforms": ["PC"]},
        {"id": "untagged", "title": "Untagged", "genres": [], "tags": [], "platforms": ["PC"]},
    ]
    vectors = {
        "anchor": [90, 50, 50, 50, 50, 50],
        "untagged": [88, 50, 50, 50, 50, 50],
    }
    rows = recommend_with_feedback(AXES, games, PREFS, [], limit=10, trait_vectors=vectors)
    assert "untagged" in {row["game_id"] for row in rows}
