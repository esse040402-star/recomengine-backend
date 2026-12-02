# RecomEngine DB 자동 최신화 — 검토 및 테스트용 (실제 DB 미반영)

기준: 직전 게임뉴스 테스트본, 팀 통합 자료 `RecomEngine3/quick_survey/data/games.csv` 622행, Supabase 최신 스키마 스냅샷 `runtime/supabase/migrations/20261117050155_reconcile_current_public_schema_snapshot.sql`. 실제 운영 DB 스키마/내용은 접속하지 않았으므로 배포 전 확인 필요. 기존 `games`의 UUID와 사용자 관계를 보존하고 뉴스/랭킹/개별 리뷰는 DB에 저장하지 않는다.

## 대상과 동작
|항목|출처|DB 위치|주기(기본)|처리|
|---|---|---|---|---|
|정가/현재가/할인율|Steam KR price_overview|games.price_info|매일 04:00 KST|20개 단위 조회, raw 원×100 저장, 동일값 쓰지 않음|
|이름/설명/대표 이미지/출시일|Steam(한국어), IGDB 보완|title/description/cover_url/release_date|매일 04:00 KST|검증된 비어 있지 않은 값만 반영, 날짜 해석 불가 시 보존|
|장르/태그/플랫폼|Steam 영문/IGDB|genres/tags/platforms|매일 04:00 KST|기존 로컬 라벨 보존, 직전 수집분과 신규값 비교|
|개발사/배급사/언어/사양/미디어/출시 상태|Steam|source_data.steam_refresh|매일 04:00 KST|기존 키와 병합|
|IGDB 장르/테마/키워드/플랫폼/평점/개발사 등|IGDB exact ID|source_data.igdb_refresh|매일 04:00 KST|ID 기준 50개 단위 조회, 기존 정보 보존|
|긍정/부정/총 리뷰 집계|Steam|source_data.steam_review_summary|매일 04:00 KST|세 집계 수 일치 검증|
|변경 시각|Supabase 기존 trigger|updated_at|변경 시|변경된 컬럼만 UPDATE|
|RAWG/사용자/추천 가중치/게임 UUID|기존 DB|기존 컬럼/테이블|제외|수정하지 않음|
|뉴스/랭킹/개별 외부 리뷰|Steam/IGDB|저장하지 않음|기존 독립 API|이번 작업 범위 제외|

`price_info.initial`/`final`은 Steam 원본 금액(한국 스토어 원×100), `discount_percent`, `currency`, `store`, `initial_formatted`, `final_formatted`, `checked_at` 포함. `checked_at`은 마지막 **가격 변경이 관측된 시각**이며 동일 가격 조회는 DB에 쓰지 않는다. 실시간 Steam 상세 응답이 더 최신이면 그것을 우선, 아니면 저장된 DB 가격을 사용한다. 상세 화면은 진입 및 열린 상태 60초 간격으로 읽기 요청하고 정가 취소선/할인율/현재가와 가격 출처·시각을 표시한다. Steam 상세 캐시 TTL은 기존 1시간 유지. DB 기본정보는 API 실패 시 보완. API에서 누락된 값은 삭제나 무료 판정의 근거로 삼지 않는다. 확인된 출시 완료 무료 게임은 일일 상세 수집에서 0원 반영. 일괄 가격 API에 누락된 게임은 보고서 warnings에 기록한다.

## 게임 추가 처리
* 매 실행마다 CSV를 다시 읽는다. 팀원이 CSV를 추가/변경하면 최신 파일을 배포 경로에 교체하거나 `--csv`로 지정한다. GitHub를 자동 다운로드하는 코드는 포함하지 않는다.
* 실제 DB 읽기 모드에서는 CSV에 없어도 이미 `games`에 Steam App ID로 등록된 게임을 갱신 대상에 포함한다. CSV에만 존재하는 게임은 기본 `not_in_db`로 보고하며 임의 등록하지 않는다. 신규 등록은 추후 별도 승인 후 metadata 모드의 `--include-new`로 활성화 가능하며 Steam 상세 검증 필요. IGDB ID가 충돌하면 보류한다.
* 신규 게임 데이터가 DB에 등록되더라도 기존 정적 프론트 카탈로그에 즉시 추가되는 것은 별개이다. 팀 CSV 갱신 후 `python -m scripts.build_team_catalog` 및 프론트 빌드/배포 필요. 기존 622개 상세 가격 연결은 자동 갱신 대상이다.

## 코드 및 안전장치
|파일|역할|
|---|---|
|runtime/app/services/catalog_refresh.py|CSV 검증, API 수집, 정규화, 변경 비교, Supabase 조회/쓰기 어댑터|
|runtime/scripts/refresh_catalog.py|단발 작업, 변경 전후 리포트, 제한 및 재시도, DB 쓰기 잠금|
|runtime/scripts/run_daily_catalog_refresh.py|Render Cron 단발 실행(메타데이터·가격 순차 처리)|
|runtime/scripts/run_catalog_refresh_worker.py|기존 주기 워커 비활성화|
|runtime/app/services/catalog_detail.py|DB 가격과 Steam 상세 정보의 최신 시각 비교 및 DB fallback|
|runtime/app/services/market.py|기존 상세 API에 저장된 정보 연결|
|runtime/frontend/src/hooks/useSteamData.js|상세 진입 및 60초 재조회|
|runtime/frontend/src/pages/GameDetailPage.jsx|가격 표시/출처 확인|
|runtime/tests/test_catalog_refresh.py|로컬 테스트 18개|

기본값은 DB 연결·쓰기 없음. `--read-db`는 읽기만. 쓰기는 `--live --read-db --apply`와 환경변수 `CATALOG_REFRESH_ALLOW_WRITE=YES`를 동시에 명시해야 가능. `--include-new` 없이 INSERT하지 않음. 운영 쓰기를 실행하지 말 것(아직 검토 단계). DB 어댑터는 `games`만 수정하며 기존 UUID, App ID, updated_at을 조건에 포함하여 다른 작업이 수정한 행의 덮어쓰기를 방지한다. INSERT는 UPSERT가 아닌 INSERT를 사용하며 기존 UNIQUE 제약이 충돌 시 덮어쓰지 않는다. 500행씩 페이지 조회, 데이터 일부 실패 시 보존 및 로그, 일시적 HTTP 오류/429는 최대 3회 시도. Render Cron Job 하나만 배포하고 다른 DB 갱신 작업과 겹치지 않도록 운영할 것. 매일 04:00 KST 시작, 작업 완료 후 종료. 622개 메타데이터는 여러 API 호출로 장시간 소요되며 완료 시각은 달라질 수 있음. 설정과 검증은 RENDER_DEPLOY_README.md 참고. 실제 API 키는 서버 환경변수에만 설정.

## 안전 실행(Windows)
1. 기존 `START.cmd`를 이용해 로컬 프로젝트 실행(모의 DB), 필요 시 종료.
2. `DB_REFRESH_PREVIEW.cmd`를 실행하면 622행 목록 검사 및 JSON 보고서 생성. DB 연결/외부 API 없음.
3. `DB_REFRESH_PRICE_LIVE.cmd`는 20개 게임만 Steam API로 조회하여 CSV baseline과 비교. 실제 DB 연결/쓰기 없음. API 연결 실패도 결과에 기록.
4. Supabase를 읽기 전용으로 검토할 때만 runtime에서 `.env` 설정, `python -m pip install supabase` 후 `python -m scripts.refresh_catalog --mode prices --live --read-db --limit 20 --report ../DB_READ_PREVIEW.json` 실행. 쓰기 인자 절대 추가하지 말 것. CSV 가격 정보가 없는 경우 로컬 비교는 현재 API 가격을 신규 수집 예정으로 표시하며 실제 DB 변경이라고 해석하지 않는다.
5. 자동 실행 코드의 안전한 목록 검사: runtime에서 `python -m scripts.run_daily_catalog_refresh --mode manifest`. Render 배포와 실제 DB 반영은 하지 않음.

## 검증 결과
- 로컬 CSV 622행 중복 식별자 검사 성공. `DB_REFRESH_MANIFEST.json`에 전체 목록.
- 모의 DB/fixture 백엔드 154개 통과(기존 136 + 신규 18). 가격 시작/종료, 잘못된 가격, 동일값 무변경, 무료 확인, API ID 오류, 새 CSV/DB 게임 추가, DB 쓰기 잠금, UUID 유지, 충돌 방지, 1000행 이상 페이지 조회, DB 가격 선택, 워커 순서 검증.
- 기존 프론트 테스트 14개 통과, 제공 빌드 JS `node --check` 성공. 기존 dist에 소스와 동일한 변경을 적용했으며 Vite 재빌드와 브라우저 실제 렌더링은 이번 환경에서 검증하지 못함. 운영 배포 전 `npm ci && npm run build` 및 브라우저 테스트 필요.
- Steam 공개 가격 호출 1건은 환경 연결 실패(ConnectError). `DB_REFRESH_LIVE_CHECK.json` 참고. 실제 Supabase/IGDB 응답 및 운영 DB 갱신은 검증되지 않았음. 실 DB 읽기/쓰기, 배포, GitHub 수정 없음.
