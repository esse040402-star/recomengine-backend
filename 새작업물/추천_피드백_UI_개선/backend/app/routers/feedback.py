"""로그인 사용자의 게임 피드백 저장·조회·삭제 및 추천 재계산 API."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import docs
from app.auth import optional_user_id
from app.db import get_supabase, run
from app.services import games_repo, feedback_store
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
