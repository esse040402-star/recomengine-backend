-- Per-user, per-game feedback. One current row per pair prevents duplicate weighting.
create table if not exists public.game_feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  game_id uuid not null references public.games(id) on delete cascade,
  choice text not null check (choice in ('not_fit','dislike','like','great_fit','exclude')),
  reason text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint game_feedback_reason_check check (
    (choice = 'exclude' and reason is not null and reason in ('already_played','not_interested'))
    or
    (choice <> 'exclude' and reason is null)
  ),
  constraint game_feedback_user_game_unique unique (user_id, game_id)
);

create index if not exists idx_game_feedback_user_updated
  on public.game_feedback (user_id, updated_at desc);
create index if not exists idx_game_feedback_game
  on public.game_feedback (game_id);

alter table public.game_feedback enable row level security;

-- The FastAPI backend uses the server-side service-role client after validating the signed session.
-- Browser roles receive no direct table privileges.
revoke all on table public.game_feedback from public, anon, authenticated;
grant select, insert, update, delete on table public.game_feedback to service_role;

drop policy if exists deny_direct_client_access on public.game_feedback;
create policy deny_direct_client_access
  on public.game_feedback
  for all to anon, authenticated
  using (false)
  with check (false);
