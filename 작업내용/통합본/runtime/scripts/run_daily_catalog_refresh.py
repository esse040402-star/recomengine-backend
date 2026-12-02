"""One-shot entry point for Render Cron (daily 19:00 UTC / next day 04:00 KST).
Default manifest mode cannot access a DB or external API. No scheduler loop.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

RUNTIME = Path(__file__).resolve().parents[1]
MODES = ('manifest', 'preview', 'apply')

def commands(mode, allow_write, directory):
    if mode not in MODES:
        raise ValueError('Invalid CATALOG_REFRESH_MODE')
    if mode == 'apply' and allow_write != 'YES':
        raise ValueError('WRITE BLOCKED: CATALOG_REFRESH_ALLOW_WRITE=YES required')
    phases = ('manifest',) if mode == 'manifest' else ('metadata', 'prices')
    for phase in phases:
        command = [sys.executable, '-m', 'scripts.refresh_catalog', '--mode', phase,
                   '--report', str(Path(directory) / f'{phase}.json')]
        if mode != 'manifest':
            command += ['--live', '--read-db']
        if mode == 'apply':
            command += ['--apply']
        # Existing games only. Never implicitly insert or delete records.
        yield phase, command

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=MODES, default=os.getenv('CATALOG_REFRESH_MODE', 'manifest'))
    a = p.parse_args()
    with TemporaryDirectory(prefix='recomengine-refresh-') as tmp:
        try:
            jobs = list(commands(a.mode, os.getenv('CATALOG_REFRESH_ALLOW_WRITE'), tmp))
        except ValueError as e:
            p.error(str(e))
        failed = False
        for phase, cmd in jobs:
            print(json.dumps({'event':'daily_refresh_start','mode':a.mode,'phase':phase}), flush=True)
            # Run from a stable working directory even when the caller is elsewhere.
            result = subprocess.run(cmd, cwd=RUNTIME, check=False)
            failed |= result.returncode != 0
            report = Path(tmp) / f'{phase}.json'
            if report.exists():
                data = json.loads(report.read_text(encoding='utf8'))
                # Persistent Render logs, not the ephemeral filesystem. No credentials/URLs.
                for issue in data.get('errors', []) + data.get('warnings', []):
                    print(json.dumps({'event':'refresh_issue','phase':phase, **issue}, ensure_ascii=False), flush=True)
                for item in data.get('games', []):
                    if item['action'] != 'unchanged':
                        print(json.dumps({'event':'refresh_result','phase':phase,'app':item['app'],'action':item['action'],'fields':item.get('changed_fields',[]),'write':item.get('write_result','not_attempted')}, ensure_ascii=False), flush=True)
            else:
                failed = True
            print(json.dumps({'event':'daily_refresh_end','phase':phase,'exit_code':result.returncode}), flush=True)
        return int(failed)

if __name__ == '__main__':
    sys.exit(main())
