# Mock DB 통합 검증 실행

이 절차는 `기존프로젝트`를 직접 수정하지 않습니다. 스크립트가 `통합_검증본`을 새로 만들고, 그 복사본에만 피드백 라우터와 추천 가중치 연결을 적용합니다.

## 1. 검증본 생성

저장소 루트에서 PowerShell을 열고 실행합니다.

```powershell
$feature = Join-Path (Get-Location) "새작업물\추천_피드백_UI_개선"
powershell -ExecutionPolicy Bypass -File "$feature\backend\integration\prepare_mock_workspace.ps1"
```

스크립트가 끝나면 다음 폴더가 만들어집니다.

```text
새작업물\추천_피드백_UI_개선\통합_검증본
```

이미 폴더가 있으면 스크립트는 덮어쓰지 않고 중단합니다. 기존 검증본을 확인하고 새로 만들기로 결정한 경우에만 `-Recreate`를 붙이세요. 이 옵션은 기존 검증본 폴더를 삭제하므로 그 안에 보존할 작업이 없는지 먼저 확인해야 합니다.

## 2. 가상환경 준비

```powershell
cd "$feature\통합_검증본"
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 3. 피드백 통합 테스트 실행

```powershell
python -m pytest -q tests\test_feedback_api.py tests\test_feedback_recommender.py tests\test_game_trait_builder.py
```

예상되는 성공 표시는 테스트 요약의 `passed`입니다. 실제 실행 결과를 확인하기 전에는 통과했다고 판단하지 않습니다.

## 4. 테스트가 실패하면

오류가 발생하면 아래 명령으로 상세 로그를 출력합니다.

```powershell
python -m pytest -vv -x tests\test_feedback_api.py tests\test_feedback_recommender.py tests\test_game_trait_builder.py
```

오류 전문과 마지막 30줄을 보내 주세요. 실패한 테스트와 실제 프로젝트 연결 문제를 구분해서 수정합니다.

## 5. 운영 DB 적용 보류

이 검증은 `USE_MOCK_DB=true`를 사용하는 API 테스트입니다. 실제 Supabase에 SQL을 적용하지 않습니다. Mock DB 테스트가 통과한 뒤 실제 Supabase의 기존 테이블·컬럼·마이그레이션 이력을 읽기 전용으로 확인하고, 충돌이 없을 때 별도로 운영 마이그레이션을 진행합니다.

## 현재 검증 대상

- 로그인 사용자별 피드백 저장·변경·삭제
- 사용자 간 피드백 격리
- 제외 사유 유효성 검사
- Steam App ID로 게임 UUID 조회
- 좋아요/싫어요 및 유사도 기반 추천 가중치
- 제외한 게임만 후보에서 제거
- DB 6축 특성 점수가 있는 태그 미등록 게임도 추천 후보에 포함
- 6축 특성 점수 행 생성
