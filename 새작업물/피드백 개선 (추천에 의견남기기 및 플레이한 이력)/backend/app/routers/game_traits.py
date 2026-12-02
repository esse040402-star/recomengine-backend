"""관리자용 게임 6축 특성 점수 생성 API."""
from fastapi import APIRouter, Depends, HTTPException

from app import docs
from app.auth import require_admin
from app.db import get_supabase, run
from app.services import games_repo
from app.services.game_trait_builder import build_game_trait_rows
from app.services.paging import collect_pages

router = APIRouter(prefix="/api/admin/game-traits", tags=["admin (게임 특성 데이터)"])


@router.post("/rebuild", dependencies=[Depends(require_admin)], **docs.spec(
    "게임 6축 특성 점수 재생성",
    "games의 장르·태그와 game_trait_tag_rules를 이용해 게임별 physical/strategy/exploration/emotion/comfort/competition 점수를 만들고 game_trait_scores에 upsert합니다. ADMIN_TOKEN이 필요합니다.",
    {"games": 1343, "trait_rows": 8058, "saved": 8058},
    errors=(403, 503),
))
async def rebuild_game_trait_scores():
    """현재 games + game_trait_tag_rules를 기준으로 모든 게임의 6축 점수를 재생성한다."""
    try:
        games = await games_repo.load_all_games("id,title,genres,tags")
        def load_reference_data():
            sb = get_supabase()
            traits = sb.table("taste_traits").select("trait_id,trait_name").execute().data or []
            rules = collect_pages(
                lambda start, end: sb.table("game_trait_tag_rules")
                .select("tag_name,trait_id,weight")
                .order("tag_name")
                .range(start, end)
                .execute().data or []
            )
            return traits, rules

        traits, rules = await run(load_reference_data)
        rows, summary = build_game_trait_rows(games, traits, rules)

        def persist():
            sb = get_supabase()
            for start in range(0, len(rows), 500):
                sb.table("game_trait_scores").upsert(
                    rows[start:start + 500],
                    on_conflict="game_id,trait_id",
                ).execute()

        await run(persist)
        return {**summary, "rules": len(rules), "saved": len(rows)}
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "게임 특성 점수를 생성하거나 저장하지 못했어요.") from exc
