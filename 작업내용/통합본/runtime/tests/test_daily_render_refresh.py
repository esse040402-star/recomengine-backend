import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import pytest
from scripts import run_daily_catalog_refresh as daily

ROOT=daily.RUNTIME.parent

def test_schedule_kst():
    content=(ROOT/'render.yaml.example').read_text()
    assert "schedule: '0 19 * * *'" in content
    utc=datetime(2026,11,29,19,0,tzinfo=timezone.utc)
    for i in range(366):
        dt=(utc+timedelta(days=i)).astimezone(timezone(timedelta(hours=9)))
        assert (dt.hour,dt.minute)==(4,0)
        assert dt.date()==(utc+timedelta(days=i+1)).date()

def test_manifest_safe(tmp_path):
    jobs=list(daily.commands('manifest','YES',tmp_path))
    assert len(jobs)==1 and jobs[0][0]=='manifest'
    assert not any(x in jobs[0][1] for x in ('--apply','--live','--read-db','--include-new'))

def test_preview_read_only(tmp_path):
    jobs=list(daily.commands('preview','YES',tmp_path))
    assert [name for name,_ in jobs]==['metadata','prices']
    assert all('--live' in cmd and '--read-db' in cmd and '--apply' not in cmd for _,cmd in jobs)

def test_apply_requires_approval(tmp_path):
    with pytest.raises(ValueError): list(daily.commands('apply','NO',tmp_path))
    jobs=list(daily.commands('apply','YES',tmp_path))
    assert all('--apply' in cmd and '--include-new' not in cmd for _,cmd in jobs)

def test_run_once_then_exit_on_failure(monkeypatch):
    monkeypatch.setattr('sys.argv',['daily','--mode','preview'])
    seen=[]
    def fake(cmd, cwd, check):
        phase=cmd[cmd.index('--mode')+1];seen.append(phase)
        assert cwd==daily.RUNTIME
        Path(cmd[cmd.index('--report')+1]).write_text(json.dumps({'games':[],'errors':[]}))
        return SimpleNamespace(returncode=int(phase=='metadata'))
    monkeypatch.setattr(daily.subprocess,'run',fake)
    assert daily.main()==1 and seen==['metadata','prices']

def test_legacy_worker_disabled():
    from scripts.run_catalog_refresh_worker import main
    with pytest.raises(SystemExit,match='Legacy'):main()

def test_render_deployment_paths():
    assert (ROOT/'runtime/requirements.txt').exists()
    assert (ROOT/'RecomEngine3/quick_survey/data/games.csv').exists()
    assert (ROOT/'runtime/frontend/package-lock.json').exists()
    assert 'CATALOG_REFRESH_ALLOW_WRITE\n        value: \'NO\'' in (ROOT/'render.yaml.example').read_text()
    assert 'npm run build' in (ROOT/'Dockerfile.render').read_text()

def test_web_health_and_frontend(monkeypatch):
    monkeypatch.setenv('USE_MOCK_DB','true')
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        assert client.get('/healthz').json()=={'status':'ok'}
        response=client.get('/')
        assert response.status_code==200 and 'id="root"' in response.text
