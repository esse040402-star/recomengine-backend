# RecomEngine Render 배포 및 일일 DB 최신화 — 검토본

실제 Render 서비스 생성/배포, Supabase 연결 및 데이터 쓰기, GitHub 업로드는 실행하지 않았다. 기존 622개 게임 뉴스·랭킹·DB 갱신 통합본 기준.

## 1. 배포 구조
|서비스|역할|환경|
|---|---|---|
|recomengine-web|React 빌드 및 FastAPI API를 동일 HTTPS 주소에서 제공|Render Web Service, Docker, Singapore|
|recomengine-daily-refresh|일일 Steam·IGDB 갱신, 변경 감지 및 조건부 Supabase 반영|Render Cron Job, Python, Singapore|
|Supabase|기존 games 테이블 및 사용자 데이터|기존 DB|

프론트는 Docker 다단계 빌드에서 Node 24로 `npm ci`와 `npm run build`를 실행하고 Python 3.12 서비스가 dist를 서빙한다. 동일 출처 상대경로 `/api` 사용으로 기존 세션 쿠키 방식을 유지한다. 백엔드는 `0.0.0.0:$PORT`로 실행하고 `/healthz`로 앱 기동 확인. healthz는 DB 연결/API 상태 보증은 아니다. 기존 로컬 Ollama 의존 기능은 Render에서 접근 가능한 AI 서버 또는 별도 AI API 구성 없이는 로컬 PC 모델을 자동 이용할 수 없다.

## 2. 예약 설정
|항목|값|
|---|---|
|한국시간|매일 04:00 시작|
|UTC|매일 19:00|
|Schedule|`0 19 * * *`|
|Build Command|`pip install -r runtime/requirements.txt`|
|Command|`cd runtime && python -m scripts.run_daily_catalog_refresh`|
|기본 실행 모드|manifest (DB·외부 API 연결 없음)|
|쓰기 허용|NO (기본)|

예약 시간은 시작 시각이지 전체 완료 시각이 아니다. Render Cron은 해당 서비스의 중복 실행을 방지하며, 실행 완료 후 자동 종료한다. 기존 시간별 워커는 비활성화했으므로 함께 실행하지 않는다. 다른 수동 갱신과 겹치지 않도록 한다. Render Cron은 사용 시간 과금, 서비스당 월 최소 1달러(공식 문서 기준). 12시간 실행 제한에 유의한다. 로그는 Runs에서 확인하며 임시 리포트 파일은 실행 종료 시 제거된다.

## 3. 배포 단계 (추후 승인 후)
1. 최종 통합 저장소 루트에 `runtime/`, `RecomEngine3/`, `Dockerfile.render`, `.dockerignore`를 함께 배치한다. `RecomEngine3/quick_survey/data/games.csv`가 필수다. GitHub의 폴더 구조가 다르면 설정 경로를 변경한다. `render.yaml.example`을 검토 후 `render.yaml`로 복사한다. 기존 Render 서비스가 있다면 동일 서비스를 재생성하지 말고 기존 서비스 설정을 맞추고 Cron만 추가한다.
2. Web Service의 Docker 설정, Supabase URL/service key/anon key, SESSION_SECRET, IGDB Client ID/Secret 등 실제 서버 환경변수를 설정한다. 필요에 따라 기존 RAWG/Steam/Ollama 설정을 이관한다. 비밀값을 GitHub나 VITE 환경변수에 넣지 않는다. 웹 서비스 실 DB 환경변수는 기존 서비스 승인 후에만 활성화한다.
3. Cron Job을 만들고 `CATALOG_REFRESH_MODE=manifest`, `CATALOG_REFRESH_ALLOW_WRITE=NO` 유지. Trigger Run으로 622개 검사 및 종료 확인.
4. 운영 Supabase와 실제 API를 검증할 권한이 있는 경우에만 Cron 서비스에도 `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SESSION_SECRET`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET`, `USE_MOCK_DB=false`를 설정하고 `CATALOG_REFRESH_MODE=preview`로 변경. 쓰기는 여전히 NO. 읽기 결과를 Runs 로그에서 확인한다.
5. 팀 승인 및 운영 DB 스키마/백업 확인 후에만 `CATALOG_REFRESH_MODE=apply`, `CATALOG_REFRESH_ALLOW_WRITE=YES`로 함께 변경. 새 게임 등록은 팀원이 별도로 수행하며 일일 작업은 기존 등록 게임만 갱신한다. 실제 운영에서 쓰기 활성화 전에는 스테이징 검증 권장.

|모드|팀 CSV 검사|실제 API|실제 DB 읽기|실제 DB 쓰기|
|---|---|---|---|---|
|manifest|O|X|X|X|
|preview|O|O|O|X|
|apply + YES|O|O|O|변경된 games 행만|

## 4. 예약 작업 처리
1. 최신 배포된 CSV 및 현재 DB의 Steam App ID 목록을 합친다. CSV에만 있고 DB에 아직 없는 게임은 보고만 하고 삽입하지 않는다.
2. 메타데이터 단계에서 Steam 상세와 IGDB, 리뷰 집계를 수집한다. 검증된 가격도 수집한다.
3. 가격 단계에서 Steam 가격 일괄 조회로 재검증하고 메타데이터 실패 게임도 가능한 경우 가격을 보완한다.
4. 변경된 값만 UPDATE, 동일값 미갱신, API 실패/누락 시 기존 값 보존, UUID 보존 및 updated_at 비교. 부분 실패 시 계속 처리하고 최종 실패 종료 코드를 반환한다. 실패한 갱신을 다음 예약 실행 전에 재실행하려면 Render Trigger Run으로 운영자가 확인 후 실행한다.
5. 로그에 단계별 결과, 실패 및 변경 필드 기록 후 자동 종료. DB 갱신은 일일이지만 게임 상세 페이지의 기존 Steam 조회/캐시는 읽기 전용으로 유지된다. 할인 시작/종료가 일일 갱신 사이에 일어나도 API가 성공하면 화면은 더 최신 정보를 표시할 수 있다. Steam 상세 캐시 TTL은 기존 1시간이며 화면에서 매 60초 조회하더라도 외부 API가 매번 갱신되는 것은 아니다. 뉴스/랭킹은 독립 API 조회, DB에 저장하지 않는다.

## 5. 검증 결과
- 366일 UTC→KST 변환, 622개 목록 확인, 단발 실행/종료, 모드별 쓰기 잠금, 메타데이터 실패 시 가격 단계 진행, 기존 워커 비활성화, 배포 경로, FastAPI health 및 기존 dist 제공 테스트: 통과.
- 백엔드 162개, 프론트 14개 통과. 실제 manifest CLI 실행 622개 / 오류 0 / 종료 코드 0 / DB 읽기 및 쓰기 false. 상세 로그 동봉.
- Docker 실행 환경과 외부 npm registry/API, 실제 Render 계정 및 Supabase 운영환경은 이번 작업에서 검증하지 못했다. 실제 Docker 빌드, Render 예약 실행과 운영 API/DB 연결은 배포 전 별도 확인 필요. 공식 Render CLI Blueprint 검증도 미실행.

일일 실행으로 변경하였으므로 기존 주간 Cron을 이미 생성했다면 새 서비스를 중복 생성하지 말고 기존 Schedule과 Command를 변경하거나 기존 서비스를 제거한 뒤 하나만 유지한다. API 요청량과 실행 시간·비용은 주간 대비 약 7배 증가할 수 있으며, 실제 요청량/비용은 배포 후 로그로 확인한다.

공식 문서: https://render.com/docs/cronjobs / https://render.com/docs/blueprint-spec / https://render.com/docs/docker
