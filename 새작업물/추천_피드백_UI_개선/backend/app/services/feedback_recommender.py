"""사용자 피드백과 DB의 게임 6축 특성 점수를 반영하는 순수 추천 함수.

피드백은 사용자·게임당 한 행이며 매번 원본 설문 축 + 현재 피드백 전체로 계산한다.
기존 추천 점수에 증분을 더하지 않아 재계산해도 가중치가 중복 누적되지 않는다.
"""
from __future__ import annotations

from app.services.recommender import (
    AXES,
    LOW_SPEC_BONUS,
    LOW_SPEC_TOKENS,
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
    """설문 기반 추천에 현재 DB 특성 점수와 피드백을 반영한다.

    - game_trait_scores가 있으면 기존 태그 휴리스틱보다 DB의 6축 벡터를 우선 사용
    - like/dislike: 기준 게임의 6축 벡터 방향으로 사용자 축을 18% 이동
    - great_fit/not_fit: 유사 게임에 최대 ±12점(전체 합산 ±20점) 반영
    - exclude: 해당 게임 ID만 제외
    """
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
        if choice not in FEATURE_CHOICES | SIMILAR_CHOICES | {EXCLUDED_CHOICE} or not game:
            continue
        anchors.append((game_id, choice, _vector_for(game, vectors)))

    feature_deltas: list[list[float]] = []
    for _, choice, vector in anchors:
        if choice not in FEATURE_CHOICES:
            continue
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
    candidates = [game for game in games if str(game.get("id")) not in excluded_ids]

    scored = recommend(adjusted_axes, candidates, prefs, limit=max(len(candidates), limit))
    anchor_feedback = [
        (choice, vector)
        for _, choice, vector in anchors
        if choice in SIMILAR_CHOICES
    ]

    adjusted: list[dict] = []
    for item in scored:
        game = game_by_id.get(str(item["game_id"]))
        if not game:
            continue

        candidate_vector = _vector_for(game, vectors)
        score = float(item["match_score"])
        if str(game.get("id")) in vectors:
            score = match_score(adjusted_axes, candidate_vector)
            tags = {str(tag).lower() for tag in (game.get("genres") or []) + (game.get("tags") or [])}
            if prefs.get("lowSpec") and tags & LOW_SPEC_TOKENS:
                score = min(100.0, round(score + LOW_SPEC_BONUS, 1))

        delta = 0.0
        for choice, anchor_vector in anchor_feedback:
            sim = _similarity(candidate_vector, anchor_vector)
            delta += (12.0 * sim) if choice == "great_fit" else (-12.0 * sim)
        score = round(_clamp(score + _clamp(delta, -20.0, 20.0)), 1)

        reason = item["reason"]
        if rows:
            reason += " (내 게임 피드백 반영)"
        adjusted.append({
            **item,
            "match_score": score,
            "reason": reason,
            "algorithm_version": (
                "axis-tag-v2-feedback-trait-data" if vectors and rows
                else "axis-tag-v2-trait-data" if vectors
                else "axis-tag-v2-feedback"
            ),
        })

    adjusted.sort(key=lambda item: item["match_score"], reverse=True)
    for rank, item in enumerate(adjusted[:limit], start=1):
        item["rank"] = rank
    return adjusted[:limit]
