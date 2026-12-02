# Backend feedback feature patch

이 폴더는 RecomEngine 백엔드에 추가할 게임 피드백 서버 저장·추천 반영 코드입니다. 기존프로젝트 파일은 수정하지 않았습니다.

## 포함 파일
- API: `app/routers/feedback.py`
- 관리자 특성 점수 생성 API: `app/routers/game_traits.py`
- DB 접근: `app/services/feedback_store.py`
- 게임 특성 점수 생성 계산기: `app/services/game_trait_builder.py`
- 추천 점수 계산: `app/services/feedback_recommender.py`
- Migration: `supabase/migrations/20261201090000_create_game_feedback.sql`
- 테스트: `tests/test_feedback_api.py`, `tests/test_feedback_recommender.py`, `tests/test_game_trait_builder.py`
- 연결 패치: `integration/`

## 다섯 가지 피드백 규칙
| 선택 | 저장 값 | 추천 반영 |
|---|---|---|
| 내 취향에 맞지 않아요 | `not_fit` | 유사 게임 점수 감소 |
| 재미없어요 | `dislike` | 기준 게임의 6축 특성 방향에서 사용자 축을 멀어지게 재계산 |
| 재미있어요! | `like` | 기준 게임의 6축 특성 방향으로 사용자 축을 이동 |
| 내 취향에 딱 맞아요! | `great_fit` | 유사 게임 점수 증가 |
| 추천받고 싶지 않아요 | `exclude` + 사유 | 그 게임 ID만 후보에서 제외 |

## 게임 특성 데이터 생성
기존 DB의 `taste_traits`, `game_trait_tag_rules`, `game_trait_scores`를 사용합니다.
- `POST /api/admin/game-traits/rebuild`가 게임 장르·태그와 118개 태그 규칙을 매칭합니다.
- 게임당 6축 점수를 생성합니다. 매칭되지 않은 축은 중립 50입니다.
- `game_trait_scores`에 `game_id + trait_id` 기준 upsert합니다.
- 추천 계산은 `game_trait_scores`가 있으면 해당 DB 벡터를 우선 사용하고, 데이터가 없는 게임은 기존 태그 휴리스틱으로 보완합니다.

## 피드백 API
- `GET /api/feedback/games`: 내 피드백 목록(게임의 Steam App ID 포함)
- `PUT /api/feedback/steam/{steam_app_id}`: 프론트 카탈로그 Steam App ID로 저장 또는 교체
- `DELETE /api/feedback/steam/{steam_app_id}`: 프론트 카탈로그 Steam App ID로 삭제
- `PUT /api/feedback/games/{game_id}` / `DELETE /api/feedback/games/{game_id}`: 내부 DB UUID 경로
- `POST /api/feedback/recalculate-latest`: 가장 최근 완료 세션을 자동으로 찾아 재계산
- `POST /api/feedback/recalculate/{session_id}`: 지정한 완료 세션 재계산

모든 API는 기존 signed HttpOnly session cookie 또는 유효한 Bearer token으로 인증합니다. 다른 사용자 ID를 body에서 받지 않습니다. 비회원 피드백은 기존 브라우저 로컬 저장을 유지합니다.

## 중복 반영 방지
- DB는 사용자·게임당 한 행(UNIQUE user_id, game_id)입니다.
- 선택 변경은 UPSERT로 이전 선택을 교체합니다.
- 추천 점수는 원본 설문 점수와 현재 피드백 전체에서 매번 재계산합니다. 이전 계산 결과에 점수를 더하지 않으므로 재호출해도 중복 누적되지 않습니다.

## 중요: 현재 적용 상태
모든 코드는 `새작업물/추천_피드백_UI_개선/`에만 추가했습니다. 기존프로젝트는 수정하지 않았습니다.
현재 Supabase 관리 API/SQL 연결이 timeout되어 운영 테이블·migration ledger 재확인과 실제 적용을 하지 못했습니다. migration 적용, 서버 라우터 등록, 프론트 액션 연결, 테스트 실행이 끝나기 전에는 운영 기능이 활성화됐다고 볼 수 없습니다.
