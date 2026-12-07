import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query

from app import docs
from app.schemas import SurveyGenerateIn
from app.services import ollama, survey_ai
from app.db import get_supabase, run

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/survey", tags=[docs.SURVEY])


@router.post("/generate", deprecated=True, **docs.doc("survey_generate"))
async def generate(body: SurveyGenerateIn):
    """레거시 심화 설문(28문항) 문장 생성 API. 현재 메인 추천 화면에서는 사용하지 않는다.
    프론트는 body.blueprint 에 E.publicBlueprint(track, answers) 결과를 함께 보내야 한다
    (React 프론트의 frontend/src/services/recommendationService.js 가 이미 보낸다)."""
    if not body.blueprint:
        raise HTTPException(422, "blueprint가 필요합니다. 프론트에서 E.publicBlueprint() 결과를 함께 보내세요.")
    if len(body.blueprint) != 28:
        raise HTTPException(422, "blueprint는 28문항이어야 합니다.")

    blueprint = [q.model_dump() for q in body.blueprint]
    axes = body.profileContext.axes if body.profileContext else None
    prompt = survey_ai.build_prompt(body.track, blueprint, body.request, axes)
    try:
        # 프론트 타임아웃(55초)보다 먼저 끝내서 프론트가 안전하게 기본 문항으로 넘어가게 한다
        payload = await asyncio.wait_for(ollama.chat_json(survey_ai.SYSTEM, prompt, temperature=0.6), timeout=50)
    except Exception as exc:
        log.warning("설문 생성 실패: %s", exc)
        raise HTTPException(503, "AI 서버에서 설문을 만들지 못했습니다.")

    questions, rewritten = survey_ai.sanitize(blueprint, payload)
    if rewritten == 0:
        raise HTTPException(502, "AI 응답이 형식에 맞지 않았습니다.")
    return {"questions": questions, "source": "ollama", "rewritten": rewritten}

@router.get("/questions", **docs.doc("survey_questions"))
async def get_questions(
    track: str = Query(..., description="설문 대상: gamer 또는 nongamer"),
    stage: str = Query(..., description="설문 단계: onboarding, profile 또는 deep"),
):
    if stage in ("onboarding","profile") and track in ("gamer","nongamer","common"):
        from app.survey_v3 import questions
        return {"questions":questions(track,stage)}
    supabase = get_supabase()
    result = await run(
        lambda: (
            supabase.table("survey_questions")
            .select("*")
            .eq("track", track)
            .eq("stage", stage)
            .order("question_no")
            .execute()
        )
    )
    return {"questions": result.data}



# 신규 AI 심층 설문 API. 기존 레거시/프론트 경로와 분리하여 먼저 검증한다.
from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from app.auth import optional_user_id
from app.config import get_settings
from app.services import dynamic_survey, games_repo, safe_errors, throttle
from app.schemas import Track


class DynamicGenerateIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    track: Track
    answers: dict[str,list[str]] = Field(min_length=7,max_length=7,description='첫 7문항의 선택지 ID 목록')
    request: str = Field(default='',max_length=300,description='선택적으로 추가할 게임 취향 설명')


class DynamicScoreIn(BaseModel):
    weights_only: bool = False
    model_config = ConfigDict(extra='forbid')
    token: str = Field(min_length=1,max_length=150000,description='서버가 발급한 서명된 심층 설문')
    answers: dict[str,list[str]] = Field(min_length=20,max_length=30,description='AI가 생성한 20~30문항의 선택지 ID 목록')


# 단일 로컬 모델 과부하 방지. Render 단일 프로세스에 한정된 잠금.
_generation_lock = asyncio.Lock()


@router.post('/dynamic/generate', **docs.doc('dynamic_survey_generate'))
async def generate_dynamic(body: DynamicGenerateIn, request: Request, user_id: str | None = Depends(optional_user_id)):
    try:
        quick = dynamic_survey.quick_context(body.track,body.answers)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    settings = get_settings()
    if not settings.ollama_survey_enabled:
        raise HTTPException(503,'AI 심층 설문이 비활성화되어 있습니다. 기존 응답 기반 설문을 이용해 주세요.')
    key = 'dynamic-survey|' + (user_id or (request.client.host if request.client else '?'))
    try:
        throttle.check(key,limit=5,window=600)
    except throttle.TooManyAttempts:
        raise HTTPException(429,'설문 생성 요청이 너무 많습니다.')
    if _generation_lock.locked():
        raise HTTPException(429,'다른 설문을 생성 중입니다. 생성 완료 후 다시 시도해 주세요.')
    async with _generation_lock:
        throttle.fail(key)
        try:
            games = await games_repo.load_all_games('id,title,steam_app_id,genres,tags,platforms,price_info,source_data')
            vocab = dynamic_survey.vocabulary(games)
            questions = await dynamic_survey.generate(body.track,quick,vocab,body.request,settings.ollama_survey_timeout)
            return dynamic_survey.issue(body.track,quick,questions,user_id)
        except Exception as exc:
            log.warning('동적 심층 설문 생성 실패: %s',safe_errors.describe(exc))
            raise HTTPException(503,'AI 심층 설문을 생성하지 못했습니다. 기존 응답 기반 설문을 이용해 주세요.') from exc


@router.post('/dynamic/score', **docs.doc('dynamic_survey_score'))
async def score_dynamic(body: DynamicScoreIn, user_id: str | None = Depends(optional_user_id)):
    try:
        data = dynamic_survey.read(body.token,user_id)
        weights = dynamic_survey.score_answers(data,body.answers)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if body.weights_only:
        return {'survey_id':data['survey_id'],'weights':weights,'adjustments':{},'persisted':False}
    try:
        games = await games_repo.load_all_games('id,title,steam_app_id,genres,tags,platforms,price_info,source_data')
    except Exception as exc:
        log.warning('동적 심층 설문 게임 조회 실패: %s',safe_errors.describe(exc))
        raise HTTPException(503,'게임 데이터를 조회하지 못했습니다.') from exc
    return {'survey_id':data['survey_id'],'weights':weights,'recommendations':dynamic_survey.rank_games(data['quick'],weights,games),'adjustments':dynamic_survey.catalog_adjustments(weights,games),'persisted':False}
