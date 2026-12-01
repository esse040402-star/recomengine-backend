"""game_trait_tag_rules와 게임 메타데이터로 game_trait_scores를 생성하는 순수 계산기."""
from __future__ import annotations

TRAIT_KEYS = ("physical", "strategy", "exploration", "emotion", "comfort", "competition")
ALGORITHM_VERSION = "game-trait-tag-rules-v1"


def _normalize(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def build_game_trait_rows(
    games: list[dict],
    traits: list[dict],
    rules: list[dict],
) -> tuple[list[dict], dict]:
    """게임마다 6개 축을 생성한다. 매칭 태그가 없는 축은 중립값 50으로 기록한다."""
    trait_ids = {
        str(row["trait_name"]): str(row["trait_id"])
        for row in traits
        if row.get("trait_name") in TRAIT_KEYS and row.get("trait_id")
    }
    if set(trait_ids) != set(TRAIT_KEYS):
        missing = sorted(set(TRAIT_KEYS) - set(trait_ids))
        raise ValueError(f"taste_traits에 6개 축이 모두 있어야 합니다: {missing}")

    rules_by_tag: dict[str, list[dict]] = {}
    for rule in rules:
        tag = _normalize(rule.get("tag_name", ""))
        trait_id = str(rule.get("trait_id") or "")
        weight = float(rule.get("weight") or 0)
        if tag and trait_id in set(trait_ids.values()) and 0 <= weight <= 100:
            rules_by_tag.setdefault(tag, []).append({
                "trait_id": trait_id,
                "weight": weight,
                "tag_name": rule["tag_name"],
            })

    rows: list[dict] = []
    matched_game_count = 0
    for game in games:
        game_id = str(game["id"])
        tags = sorted({
            _normalize(tag)
            for tag in (game.get("genres") or []) + (game.get("tags") or [])
            if isinstance(tag, str) and _normalize(tag)
        })
        matched = [rule for tag in tags for rule in rules_by_tag.get(tag, [])]
        if matched:
            matched_game_count += 1

        for trait_name in TRAIT_KEYS:
            trait_id = trait_ids[trait_name]
            axis_matches = [item for item in matched if item["trait_id"] == trait_id]
            score = (
                sum(item["weight"] for item in axis_matches) / len(axis_matches)
                if axis_matches else 50.0
            )
            rows.append({
                "game_id": game_id,
                "trait_id": trait_id,
                "trait_score": round(score, 2),
                "score_evidence": {
                    "algorithm_version": ALGORITHM_VERSION,
                    "matched_tags": sorted({item["tag_name"] for item in axis_matches}),
                    "matched_rule_count": len(axis_matches),
                },
            })

    return rows, {
        "games": len(games),
        "trait_rows": len(rows),
        "games_with_tag_matches": matched_game_count,
        "unmapped_tags": sorted(
            tag for tag in {
                _normalize(value)
                for game in games
                for value in (game.get("genres") or []) + (game.get("tags") or [])
                if isinstance(value, str) and _normalize(value)
            }
            if tag not in rules_by_tag
        ),
        "algorithm_version": ALGORITHM_VERSION,
    }
