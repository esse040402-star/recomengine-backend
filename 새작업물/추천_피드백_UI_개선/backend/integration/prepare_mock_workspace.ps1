param([switch]$Recreate)
$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$featureRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$sourceProject = Join-Path $repoRoot "기존프로젝트"
$workspace = Join-Path $featureRoot "통합_검증본"
if (-not (Test-Path $sourceProject)) { throw "기존프로젝트 폴더를 찾을 수 없습니다: $sourceProject" }
if (Test-Path $workspace) {
    if (-not $Recreate) { throw "통합_검증본이 이미 있습니다. 확인 후 새로 만들 때만 -Recreate를 사용하세요." }
    Remove-Item $workspace -Recurse -Force
}
Write-Host "[1/5] 기존 프로젝트를 별도 검증본으로 복사합니다..." -ForegroundColor Cyan
$null = & robocopy $sourceProject $workspace /E /XD .git .venv venv node_modules dist __pycache__ bak /XF .env .env.local .env.production .env.development
if ($LASTEXITCODE -ge 8) { throw "검증본 복사 실패 (robocopy exit=$LASTEXITCODE)" }

function Replace-ExactlyOnce([string]$Path, [string]$Old, [string]$New) {
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    $count = ([regex]::Matches($raw, [regex]::Escape($Old))).Count
    if ($count -ne 1) { throw "패치 기준 문자열이 정확히 1개가 아닙니다: $Path (count=$count)" }
    Set-Content -LiteralPath $Path -Value ($raw.Replace($Old, $New)) -Encoding UTF8
}

Write-Host "[2/5] 새 라우터와 서비스 파일을 추가합니다..." -ForegroundColor Cyan
$overlay = Join-Path $featureRoot "backend"
$files = @(
    "app\routers\feedback.py",
    "app\routers\game_traits.py",
    "app\services\feedback_store.py",
    "app\services\feedback_recommender.py",
    "app\services\game_trait_builder.py"
)
foreach ($relative in $files) {
    $target = Join-Path $workspace $relative
    Copy-Item (Join-Path $overlay $relative) $target -Force
}

Write-Host "[3/5] FastAPI와 진단 세션 연결을 적용합니다..." -ForegroundColor Cyan
$nl = [Environment]::NewLine
$main = Join-Path $workspace "app\main.py"
Replace-ExactlyOnce $main "from app.routers import account, ai, games, market, sessions, survey, system" "from app.routers import account, ai, feedback, game_traits, games, market, sessions, survey, system"
Replace-ExactlyOnce $main 'allow_methods=["GET", "POST", "PUT"]' 'allow_methods=["GET", "POST", "PUT", "DELETE"]'
Replace-ExactlyOnce $main "app.include_router(market.router)" ("app.include_router(market.router)" + $nl + "app.include_router(feedback.router)" + $nl + "app.include_router(game_traits.router)")

$docs = Join-Path $workspace "app\docs.py"
Replace-ExactlyOnce $docs 'MARKET = "market (스팀 랭킹·뉴스)"' ('MARKET = "market (스팀 랭킹·뉴스)"' + $nl + 'FEEDBACK = "feedback (게임 피드백)"' + $nl + 'GAME_TRAITS = "admin (게임 특성 데이터)"')
$tagText = 'OPENAPI_TAGS = [' + $nl + '    {"name": FEEDBACK, "description": "로그인 사용자의 게임별 피드백 저장·변경·삭제 및 피드백 기반 추천 재계산."},' + $nl + '    {"name": GAME_TRAITS, "description": "관리자 전용 게임 6축 특성 점수 재생성. ADMIN_TOKEN 필요."},'
Replace-ExactlyOnce $docs "OPENAPI_TAGS = [" $tagText

$sessions = Join-Path $workspace "app\routers\sessions.py"
Replace-ExactlyOnce $sessions "from app.services.recommender import AXES, recommend" ("from app.services.recommender import AXES" + $nl + "from app.services.feedback_recommender import recommend_with_feedback" + $nl + "from app.services.feedback_store import list_for_user, load_game_trait_vectors")
Replace-ExactlyOnce $sessions '"platform_fit": {"selected": body.prefs.get("platforms", [])},' '"platform_fit": body.prefs,'
$oldRecommendation = 'recs = [{**r, "session_id": sid} for r in recommend(body.axes, games, body.prefs, limit=10)]'
$newRecommendation = 'feedback_rows = await list_for_user(session["user_id"]) if session.get("user_id") else []' + $nl + '    trait_vectors = await load_game_trait_vectors()' + $nl + '    recs = [' + $nl + '        {**r, "session_id": sid}' + $nl + '        for r in recommend_with_feedback(' + $nl + '            body.axes, games, body.prefs, feedback_rows, limit=10, trait_vectors=trait_vectors' + $nl + '        )' + $nl + '    ]'
Replace-ExactlyOnce $sessions $oldRecommendation $newRecommendation

Write-Host "[4/5] 테스트 및 SQL 파일을 추가합니다..." -ForegroundColor Cyan
$tests = Join-Path $workspace "tests"
New-Item -ItemType Directory -Path $tests -Force | Out-Null
Copy-Item (Join-Path $overlay "tests\test_feedback_api.py") (Join-Path $tests "test_feedback_api.py") -Force
Copy-Item (Join-Path $overlay "tests\test_feedback_recommender.py") (Join-Path $tests "test_feedback_recommender.py") -Force
Copy-Item (Join-Path $overlay "tests\test_game_trait_builder.py") (Join-Path $tests "test_game_trait_builder.py") -Force

$migrations = Join-Path $workspace "supabase\migrations"
$rlsTests = Join-Path $workspace "supabase\tests"
New-Item -ItemType Directory -Path $migrations -Force | Out-Null
New-Item -ItemType Directory -Path $rlsTests -Force | Out-Null
Copy-Item (Join-Path $overlay "supabase\migrations\20261201090000_create_game_feedback.sql") (Join-Path $migrations "20261201090000_create_game_feedback.sql") -Force
Copy-Item (Join-Path $overlay "supabase\tests\game_feedback_rls.test.sql") (Join-Path $rlsTests "game_feedback_rls.test.sql") -Force

Write-Host "[5/5] 격리 검증본 준비 완료" -ForegroundColor Green
Write-Host ("검증본: " + $workspace)
Write-Host "원본 기존프로젝트는 수정하지 않았습니다."
Write-Host "다음 단계: 검증본 폴더에서 pytest를 실행하세요."
