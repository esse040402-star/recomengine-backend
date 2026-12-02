"""로그인 사용자의 게임 피드백 저장·조회·삭제 및 추천 재계산 API."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import docs
from app.auth import optional_user_id
from app.db import get_supabase, run
from app.services import feedback_store, games_repo
from app.services.feedback_recommender import recommend_with_feedback
from app.routers.sessions import load_session

router = APIRouter(prefix="/api/feedback", tags=["feedback (게임 피드백)"])

Choice = Literal["not_fit", "dislike", "like", "great_fit", "exclude"]
Reason = Literal["already_played", "not_interested"]


class GameFeedbackIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "choice": "exclude",
        "reason": "already_played"
    }]})
    choice: Choice
    reason: Reason | None = Field(default=None)

    @model_validator(mode="after")
    def validate_reason(self):
        if self.choice == "exclude" and self.reason is None:
            raise ValueError("추천 제외 사유를 선택해 주세요.")
        if self.choice != "exclude" and self.reason is not None:
            raise ValueError("추천 제외가 아닌 피드백에는 사유를 넣을 수 없습니다.")
        return self


def _require_user(user_id: str | None) -> str:
    if not user_id:
        raise HTTPException(401, "게임 피드백을 서버에 저장하려면 로그인이 필요해요.")
    return user_id


async def _load_feedback(user_id: str) -> list[dict]:
    try:
        return await feedback_store.list_for_user(user_id)
    except Exception as exc:
        raise HTTPException(503, "게임 피드백을 불러오지 못했어요.") from exc


@router.put("/steam/{steam_app_id}")
async def save_game_feedback_by_steam_app_id(
    steam_app_id: int,
    body: GameFeedbackIn,
    user_id: str | None = Depends(optional_user_id),
):
    """프론트 카탈로그의 Steam App ID를 DB games.id로 변환해 저장한다."""
    uid = _require_user(user_id)
    result = await run(
        lambda: get_supabase().table("games").select("id")
        .eq("steam_app_id", steam_app_id).limit(1).execute()
    )
    if not result.data:
        raise HTTPException(404, "Steam App ID에 해당하는 게임이 DB에 없습니다.")
    return await save_game_feedback(UUID(result.data[0]["id"]), body, uid)


@router.delete("/steam/{steam_app_id}")
async def delete_game_feedback_by_steam_app_id(
    steam_app_id: int,
    user_id: str | None = Depends(optional_user_id),
):
    """프론트 카탈로그의 Steam App ID를 DB games.id로 변환해 삭제한다."""
    uid = _require_user(user_id)
    result = await run(
        lambda: get_supabase().table("games").select("id")
        .eq("steam_app_id", steam_app_id).limit(1).execute()
    )
    if not result.data:
        return {"ok": True, "deleted": False}
    return await delete_game_feedback(UUID(result.data[0]["id"]), uid)


@router.get("/games", **docs.spec(
    "내 게임 피드백 조회",
    "로그인한 사용자 본인의 게임별 최신 피드백을 조회합니다. 게임마다 한 행만 반환합니다.",
    {"items": [{"game_id": "9a7d5e42-0000-4000-8000-0000000000aa", "choice": "like", "reason": None}]},
    errors=(401, 503),
))
async def list_game_feedback(user_id: str | None = Depends(optional_user_id)):
    return {"items": await _load_feedback(_require_user(user_id))}


@router.put("/games/{game_id}", **docs.spec(
    "게임 피드백 저장 또는 변경",
    "같은 사용자·게임 조합은 upsert로 교체합니다. 반복 요청이나 선택 변경으로 피드백 행이 중복 생성되지 않습니다.",
    {"ok": True, "game_id": "9a7d5e42-0000-4000-8000-0000000000aa", "choice": "exclude", "reason": "already_played"},
    errors=(401, 404, 422, 503),
))
async def save_game_feedback(
    game_id: UUID,
    body: GameFeedbackIn,
    user_id: str | None = Depends(optional_user_id),
):
    uid = _require_user(user_id)
    gid = str(game_id)
    try:
        game = await run(
            lambda: get_supabase().table("games").select("id").eq("id", gid).limit(1).execute()
        )
        if not game.data:
            raise HTTPException(404, "게임을 찾을 수 없습니다.")
        now = datetime.now(timezone.utc).isoformat()
        row = {
            "user_id": uid,
            "game_id": gid,
            "choice": body.choice,
            "reason": body.reason if body.choice == "exclude" else None,
            "updated_at": now,
        }
        saved = await run(
            lambda: get_supabase().table("game_feedback")
            .upsert(row, on_conflict="user_id,game_id")
            .execute()
        )
        if not saved.data:
            raise HTTPException(503, "게임 피드백 저장 결과를 확인하지 못했어요.")
        result = saved.data[0]
        return {
            "ok": True,
            "game_id": result["game_id"],
            "choice": result["choice"],
            "reason": result.get("reason"),
            "updated_at": result.get("updated_at"),
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "게임 피드백을 저장하지 못했어요.") from exc


@router.delete("/games/{game_id}", **docs.spec(
    "게임 피드백 삭제",
    "현재 로그인 사용자의 해당 게임 피드백만 삭제합니다.",
    {"ok": True, "deleted": True},
    errors=(401, 503),
))
async def delete_game_feedback(
    game_id: UUID,
    user_id: str | None = Depends(optional_user_id),
):
    uid = _require_user(user_id)
    try:
        result = await run(
            lambda: get_supabase().table("game_feedback").delete()
            .eq("user_id", uid).eq("game_id", str(game_id)).select("game_id").execute()
        )
        return {"ok": True, "deleted": bool(result.data)}
    except Exception as exc:
        raise HTTPException(503, "게임 피드백을 삭제하지 못했어요.") from exc


@router.post("/recalculate/{session_id}", **docs.spec(
    "피드백 반영 추천 재계산",
    "본인 계정의 완료된 진단 세션을 현재 게임 피드백 전체로 다시 계산하고 추천 목록을 교체합니다. 누적 가산이 아닌 현재 피드백 상태로 매번 재계산합니다.",
    {"session_id": "3f2b8c1e-0000-4000-8000-000000000001", "recommendations": []},
    errors=(401, 403, 404, 409, 503),
))
async def recalculate_recommendations(
    session_id: UUID,
    user_id: str | None = Depends(optional_user_id),
):
    uid = _require_user(user_id)
    session = await load_session(session_id, uid)
    if session.get("user_id") != uid:
        raise HTTPException(403, "본인 계정에 연결된 진단 세션만 다시 계산할 수 있어요.")
    if session.get("status") != "completed":
        raise HTTPException(409, "완료된 진단 세션만 추천을 다시 계산할 수 있어요.")

    sid = str(session_id)
    try:
        score_result = await run(
            lambda: get_supabase().table("analysis_scores").select(
                "physical,strategy,exploration,emotion,comfort,competition,platform_fit"
            ).eq("session_id", sid).limit(1).execute()
        )
        if not score_result.data:
            raise HTTPException(404, "진단 점수를 찾을 수 없습니다.")
        score_row = score_result.data[0]
        axes = [float(score_row[key]) for key in (
            "physical", "strategy", "exploration", "emotion", "comfort", "competition"
        )]
        platform_fit = score_row.get("platform_fit") or {}
        # New sessions persist all recommendation preferences; older rows contain selected platforms only.
        prefs = platform_fit if "platforms" in platform_fit else {"platforms": platform_fit.get("selected", [])}
        games = await games_repo.load_all_games("id,title,genres,tags,platforms")
        feedback = await _load_feedback(uid)
        trait_vectors = await feedback_store.load_game_trait_vectors()
        recs = [
            {**item, "session_id": sid}
            for item in recommend_with_feedback(
                axes, games, prefs, feedback, limit=10, trait_vectors=trait_vectors
            )
        ]

        def persist():
            sb = get_supabase()
            sb.table("recommendations").delete().eq("session_id", sid).execute()
            if recs:
                sb.table("recommendations").insert(recs).execute()

        await run(persist)
        return {"session_id": sid, "recommendations": recs}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "피드백을 반영한 추천을 다시 계산하지 못했어요.") from exc

@router.post("/recalculate-latest")
async def recalculate_latest_recommendations(
    user_id: str | None = Depends(optional_user_id),
):
    """현재 로그인 사용자의 가장 최근 완료 세션을 찾아 피드백으로 재계산한다."""
    uid = _require_user(user_id)
    try:
        latest = await run(
            lambda: get_supabase().table("diagnosis_sessions").select("id")
            .eq("user_id", uid).eq("status", "completed")
            .order("completed_at", desc=True).limit(1).execute()
        )
        if not latest.data:
            return {"refreshed": False, "session_id": None, "recommendations": []}
        result = await recalculate_recommendations(UUID(latest.data[0]["id"]), uid)
        return {"refreshed": True, **result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "최근 추천을 피드백으로 갱신하지 못했어요.") from exc
