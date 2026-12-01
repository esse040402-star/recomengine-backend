"""사용자 피드백을 기존 6축 추천 결과에 재적용하는 순수 함수.

피드백 테이블은 사용자별·게임별 한 행이므로 매번 현재 상태 전체로 점수를 다시 계산한다.
기존 점수에 증분을 누적하지 않아 재계산/중복 요청에도 가중치가 중복 적용되지 않는다.
"""
from __future__ import annotations

from app.services.recommender import AXES, game_vector, recommend

FEATURE_CHOICES = {"like", "dislike"}
SIMILAR_CHOICES = {"not_fit", "great_fit"}
EXCLUDED_CHOICE = "exclude"


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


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
) -> list[dict]:
    """설문 기반 추천에 현재 피드백 상태를 반영한다.

    - like/dislike: 피드백 게임의 6축 벡터 방향으로 사용자 축을 최대 18% 이동
    - great_fit/not_fit: 유사 게임에 최대 ±12점(전체 합산 ±20점) 반영
    - exclude: 해당 게임 ID만 제외
    """
    rows = [r for r in (feedback_rows or []) if isinstance(r, dict)]
    if not rows:
        return recommend(user_axes, games, prefs, limit)

    game_by_id = {str(g.get("id")): g for g in games}
    anchors: list[tuple[str, str, list[float]]] = []
    for row in rows:
        choice = row.get("choice")
        game_id = str(row.get("game_id") or "")
        game = game_by_id.get(game_id)
        if choice not in FEATURE_CHOICES | SIMILAR_CHOICES | {EXCLUDED_CHOICE} or not game:
            continue
        vector, matched = game_vector(game)
        # Exclusion must work even when the game's tags are not mapped to any trait axis.
        anchors.append((game_id, choice, vector))

    # 특성 피드백은 기준 설문 축에서 매번 다시 계산한다(기존 점수에 누적하지 않음).
    feature_deltas: list[list[float]] = []
    for _, choice, vector in anchors:
        if choice not in FEATURE_CHOICES:
            continue
        direction = 1.0 if choice == "like" else -1.0
        feature_deltas.append([
            direction * (vector[i] - float(user_axes[i]))
            for i in range(len(AXES))
        ])

    adjusted_axes = [float(v) for v in user_axes]
    if feature_deltas:
        count = len(feature_deltas)
        adjusted_axes = [
            _clamp(float(user_axes[i]) + 0.18 * sum(delta[i] for delta in feature_deltas) / count)
            for i in range(len(AXES))
        ]

    excluded_ids = {
        game_id for game_id, choice, _ in anchors if choice == EXCLUDED_CHOICE
    }
    candidates = [
        game for game in games
        if str(game.get("id")) not in excluded_ids
    ]

    # 모든 후보를 먼저 산출한 뒤 유사도 피드백을 적용해 최종 순위를 매긴다.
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
        candidate_vector, _ = game_vector(game)
        delta = 0.0
        for choice, anchor_vector in anchor_feedback:
            sim = _similarity(candidate_vector, anchor_vector)
            delta += (12.0 * sim) if choice == "great_fit" else (-12.0 * sim)
        delta = _clamp(delta, -20.0, 20.0)
        score = round(_clamp(float(item["match_score"]) + delta), 1)
        reason = item["reason"]
        if feature_deltas or anchor_feedback or excluded_ids:
            reason += " (내 게임 피드백 반영)"
        adjusted.append({
            **item,
            "match_score": score,
            "reason": reason,
            "algorithm_version": "axis-tag-v2-feedback",
        })

    adjusted.sort(key=lambda item: item["match_score"], reverse=True)
    for rank, item in enumerate(adjusted[:limit], start=1):
        item["rank"] = rank
    return adjusted[:limit]
