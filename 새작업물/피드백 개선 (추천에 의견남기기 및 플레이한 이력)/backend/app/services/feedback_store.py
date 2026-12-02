"""Persistence and game-trait lookup helpers (server-side only)."""
from app.db import get_supabase, run
from app.services.paging import collect_pages

TRAIT_KEYS = ("physical", "strategy", "exploration", "emotion", "comfort", "competition")


async def list_for_user(user_id: str) -> list[dict]:
    def fetch():
        sb = get_supabase()
        return collect_pages(
            lambda start, end: sb.table("game_feedback")
            .select("game_id,choice,reason,updated_at,games(steam_app_id,title)")
            .eq("user_id", user_id)
            .order("game_id")
            .range(start, end)
            .execute().data or []
        )

    return await run(fetch)


async def load_game_trait_vectors() -> dict[str, list[float]]:
    """game_trait_scores가 준비되어 있으면 6축 벡터로 읽는다. 비어 있으면 {}."""
    def fetch():
        sb = get_supabase()
        traits = sb.table("taste_traits").select("trait_id,trait_name").execute().data or []
        names = {str(row["trait_id"]): row["trait_name"] for row in traits}
        if not names:
            return {}
        rows = collect_pages(
            lambda start, end: sb.table("game_trait_scores")
            .select("game_id,trait_id,trait_score")
            .order("game_id")
            .order("trait_id")
            .range(start, end)
            .execute().data or []
        )
        vectors: dict[str, list[float]] = {}
        for row in rows:
            trait_name = names.get(str(row.get("trait_id")))
            if trait_name not in TRAIT_KEYS:
                continue
            vector = vectors.setdefault(str(row["game_id"]), [50.0] * len(TRAIT_KEYS))
            vector[TRAIT_KEYS.index(trait_name)] = float(row["trait_score"])
        return vectors

    return await run(fetch)
