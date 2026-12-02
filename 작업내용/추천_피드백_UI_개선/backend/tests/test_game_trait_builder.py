import pytest

from app.services.game_trait_builder import TRAIT_KEYS, build_game_trait_rows


TRAITS = [{"trait_name": name, "trait_id": f"trait-{name}"} for name in TRAIT_KEYS]


def test_builds_six_axis_rows_from_tag_rules():
    games = [{
        "id": "g1",
        "genres": ["Action", "RPG"],
        "tags": ["Story Rich", "action"],
    }]
    rules = [
        {"tag_name": "action", "trait_id": "trait-physical", "weight": 75},
        {"tag_name": "action", "trait_id": "trait-competition", "weight": 55},
        {"tag_name": "story rich", "trait_id": "trait-emotion", "weight": 90},
    ]
    rows, summary = build_game_trait_rows(games, TRAITS, rules)
    by_trait = {row["trait_id"]: row for row in rows}
    assert len(rows) == 6
    assert by_trait["trait-physical"]["trait_score"] == 75
    assert by_trait["trait-competition"]["trait_score"] == 55
    assert by_trait["trait-emotion"]["trait_score"] == 90
    assert by_trait["trait-comfort"]["trait_score"] == 50
    assert summary["games_with_tag_matches"] == 1


def test_duplicate_tags_do_not_double_count_the_same_rule():
    games = [{"id": "g1", "genres": ["Action", "action"], "tags": ["ACTION"]}]
    rules = [{"tag_name": "action", "trait_id": "trait-physical", "weight": 75}]
    rows, _ = build_game_trait_rows(games, TRAITS, rules)
    physical = next(row for row in rows if row["trait_id"] == "trait-physical")
    assert physical["trait_score"] == 75
    assert physical["score_evidence"]["matched_rule_count"] == 1


def test_requires_all_six_canonical_traits():
    with pytest.raises(ValueError):
        build_game_trait_rows([], TRAITS[:-1], [])
