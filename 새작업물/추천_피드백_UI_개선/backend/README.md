# Backend feedback feature patch

이 폴더는 RecomEngine 백엔드에 추가할 게임 피드백 서버 저장·추천 반영 코드입니다. 기존프로젝트 파일은 수정하지 않았습니다.

- API: `app/routers/feedback.py`
- DB 접근: `app/services/feedback_store.py`
- 점수 계산: `app/services/feedback_recommender.py`
- Migration: `supabase/migrations/20261201090000_create_game_feedback.sql`
- API / 점수 테스트: `tests/test_feedback_api.py`, `tests/test_feedback_recommender.py`
- 연결 패치: `integration/`

## 동작 규칙
| 선택 | 서버 데이터 | 추천 계산 |
|---|---|---|
| 내 취향에 맞지 않아요 | `not_fit` | 유사 게임 점수 감소 |
| 재미없어요 | `dislike` | 기준 게임의 6축 특성 방향에서 사용자 축을 멀어지게 재계산 |
| 재미있어요! | `like` | 기준 게임의 6축 특성 방향으로 사용자 축을 이동 |
| 내 취향에 딱 맞아요! | `great_fit` | 유사 게임 점수 증가 |
| 추천받고 싶지 않아요 | `exclude` + reason | 그 게임 ID만 후보에서 제외 |

모든 피드백은 사용자·게임당 한 행입니다. 선택 변경은 UPSERT이며, 점수는 원본 설문 점수와 현재 피드백 상태에서 다시 계산하므로 중복 누적되지 않습니다.

## 중요
실제 Supabase 연결이 현재 timeout되어 운영 테이블·migration ledger를 확인하지 못했습니다. 운영 DB에는 아직 적용하지 않았습니다. 적용 전 연결을 확인하고 migration 및 RLS를 검토해야 합니다.
