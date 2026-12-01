"""사용자 피드백과 DB 게임 6축 특성 점수를 반영하는 추천 함수."""
from __future__ import annotations

from app.services.recommender import (
    AXES,
    AXIS_LABELS,
    LOW_SPEC_BONUS,
    LOW_SPEC_TOKENS,
    _avoided,
    _platform_ok,
    game_vector,
    match_score,
    recommend,
)

FEATURE_CHOICES = {"like", "dislike"}
SIMILAR_CHOICES = {"not_fit", "great_fit"}
EXCLUDED_CHOICE = "exclude"


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _vector_for(game: dict, trait_vectors: dict[str, list[float]]) -> list[float]:
    stored = trait_vectors.get(str(game.get("id")))
    if isinstance(stored, list) and len(stored) == len(AXES):
        try:
            return [_clamp(float(value)) for value in stored]
        except (TypeError, ValueError):
            pass
    return game_vector(game)[0]


def _similarity(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    return max(0.0, 1.0 - sum(abs(a - b) for a, b in zip(left, right)) / (100.0 * len(left)))


def recommend_with_feedback(
    user_axes: list[float],
    games: list[dict],
    prefs: dict,
    feedback_rows: list[dict] | None = None,
    limit: int = 10,
    trait_vectors: dict[str, list[float]] | None = None,
) -> list[dict]:
    """원본 설문 축 + 현재 피드백 전체를 기준으로 매번 다시 계산한다."""
    rows = [row for row in (feedback_rows or []) if isinstance(row, dict)]
    vectors = trait_vectors or {}
    if not rows and not vectors:
        return recommend(user_axes, games, prefs, limit)

    game_by_id = {str(game.get("id")): game for game in games}
    anchors: list[tuple[str, str, list[float]]] = []
    for row in rows:
        choice = row.get("choice")
        game_id = str(row.get("game_id") or "")
        game = game_by_id.get(game_id)
        if choice in FEATURE_CHOICES | SIMILAR_CHOICES | {EXCLUDED_CHOICE} and game:
            anchors.append((game_id, choice, _vector_for(game, vectors)))

    feature_deltas: list[list[float]] = []
    for _, choice, vector in anchors:
        if choice in FEATURE_CHOICES:
            direction = 1.0 if choice == "like" else -1.0
            feature_deltas.append([
                direction * (vector[i] - float(user_axes[i]))
                for i in range(len(AXES))
            ])

    adjusted_axes = [float(value) for value in user_axes]
    if feature_deltas:
        count = len(feature_deltas)
        adjusted_axes = [
            _clamp(float(user_axes[i]) + 0.18 * sum(delta[i] for delta in feature_deltas) / count)
            for i in range(len(AXES))
        ]

    excluded_ids = {game_id for game_id, choice, _ in anchors if choice == EXCLUDED_CHOICE}
    anchor_feedback = [
        (choice, vector)
        for _, choice, vector in anchors
        if choice in SIMILAR_CHOICES
    ]
    top_axes = sorted(range(len(AXES)), key=lambda i: adjusted_axes[i], reverse=True)[:2]
    wanted_platforms = [p for p in prefs.get("platforms", []) if isinstance(p, str)]
    avoid = [a for a in prefs.get("avoid", []) if isinstance(a, str)]

    # trait_vectors에 점수가 있는 게임은 태그 매칭이 없어도 후보에 포함한다.
    # 기존 recommend()는 매칭 태그가 없으면 제외하므로 DB 특성 데이터의 장점을 잃을 수 있다.
    scored: list[dict] = []
    for game in games:
        game_id = str(game.get("id"))
        if game_id in excluded_ids:
            continue
        if not _platform_ok(game.get("platforms") or [], wanted_platforms) or _avoided(game, avoid):
            continue

        vector = _vector_for(game, vectors)
        _, matched = game_vector(game)
        has_trait_vector = (
            isinstance(vectors.get(game_id), list)
            and len(vectors[game_id]) == len(AXES)
        )
        if not matched and not has_trait_vector:
            continue

        score = match_score(adjusted_axes, vector)
        tags = {str(tag).lower() for tag in (game.get("genres") or []) + (game.get("tags") or [])}
        if prefs.get("lowSpec") and tags & LOW_SPEC_TOKENS:
            score = min(100.0, round(score + LOW_SPEC_BONUS, 1))

        delta = 0.0
        for choice, anchor_vector in anchor_feedback:
            similarity = _similarity(vector, anchor_vector)
            delta += 12.0 * similarity if choice == "great_fit" else -12.0 * similarity
        score = round(_clamp(score + _clamp(delta, -20.0, 20.0)), 1)

        key_tags = [
            tag for tag in matched
            if any(AXES[index] in __import__("app.services.recommender", fromlist=["SIGNALS"]).SIGNALS[tag.lower()]
                   for index in top_axes)
        ]
        reason_tags = (key_tags or matched)[:4]
        axis_names = " · ".join(AXIS_LABELS[AXES[index]] for index in top_axes)
        reason = (
            f"{axis_names} 성향과 {', '.join(reason_tags[:3])} 요소가 잘 맞아요."
            if reason_tags else f"{axis_names} 성향과 게임 6축 특성 데이터가 잘 맞아요."
        )
        if rows:
            reason += " (내 게임 피드백 반영)"

        scored.append({
            "game_id": game_id,
            "match_score": score,
            "matched_tags": reason_tags,
            "reason": reason,
            "algorithm_version": (
                "axis-tag-v2-feedback-trait-data" if vectors and rows
                else "axis-tag-v2-trait-data" if vectors
                else "axis-tag-v2-feedback"
            ),
        })

    scored.sort(key=lambda item: item["match_score"], reverse=True)
    for rank, item in enumerate(scored[:limit], start=1):
        item["rank"] = rank
    return scored[:limit]
