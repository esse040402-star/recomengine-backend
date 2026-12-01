"""Persistence helpers for per-user game feedback (server-side only)."""
from app.db import get_supabase, run


async def list_for_user(user_id: str) -> list[dict]:
    result = await run(
        lambda: get_supabase().table("game_feedback")
        .select("game_id,choice,reason,updated_at")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .limit(5000)
        .execute()
    )
    return result.data or []
