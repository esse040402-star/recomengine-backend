begin;

select plan(9);

select ok(
  (select relrowsecurity from pg_class where oid = 'public.game_feedback'::regclass),
  'game_feedback has row level security enabled'
);

select ok(
  not has_table_privilege('anon', 'public.game_feedback', 'select'),
  'anon cannot read game_feedback directly'
);

select ok(
  not has_table_privilege('authenticated', 'public.game_feedback', 'select'),
  'authenticated cannot read game_feedback directly'
);

select ok(
  has_table_privilege('service_role', 'public.game_feedback', 'select'),
  'service_role can read game_feedback'
);

select ok(
  has_table_privilege('service_role', 'public.game_feedback', 'insert'),
  'service_role can insert game_feedback'
);

select ok(
  has_table_privilege('service_role', 'public.game_feedback', 'update'),
  'service_role can update game_feedback'
);

select ok(
  has_table_privilege('service_role', 'public.game_feedback', 'delete'),
  'service_role can delete game_feedback'
);

select ok(
  exists (
    select 1 from pg_constraint
    where conrelid = 'public.game_feedback'::regclass
      and conname = 'game_feedback_user_game_unique'
  ),
  'one row per user and game is enforced'
);

select ok(
  exists (
    select 1 from pg_constraint
    where conrelid = 'public.game_feedback'::regclass
      and conname = 'game_feedback_reason_check'
  ),
  'exclude reason values are constrained'
);

select * from finish();

rollback;
