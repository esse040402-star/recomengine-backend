"""Opt-in deployment check; synthetic answers only, no DB writes."""
import asyncio
import logging
import time

from app.config import get_settings
from app.services import dynamic_survey as ds, ollama, games_repo, safe_errors

log = logging.getLogger(__name__)


async def run_smoke():
    start = time.monotonic()
    try:
        reply = await asyncio.wait_for(ollama.probe_chat_json(
            'JSON 객체만 반환하세요.', 'result 값이 ok인 JSON 객체 하나를 반환하세요.', max_tokens=128), timeout=90)
        if reply.get('result') != 'ok':
            raise ValueError('smoke reply mismatch')
        log.info('OLLAMA_SMOKE chat=PASS model=%s elapsed=%.1fs', get_settings().ollama_model, time.monotonic()-start)
        games = await games_repo.load_all_games('id,title,genres,tags,platforms,price_info')
        quick = ds.quick_context('gamer', {q['id']:[q['options'][0]['id']] for q in ds.survey_v3.DATA['quick']['gamer']})
        def progress(stage, total, done):
            log.info('OLLAMA_SMOKE stage=%s target=%s generated=%s elapsed=%.1fs',stage,total,done,time.monotonic()-start)
        questions = await ds.generate('gamer',quick,ds.vocabulary(games),'',get_settings().ollama_survey_timeout,chat=ollama.probe_chat_json,progress=progress)
        answers = {q['id']:[q['options'][0]['id']] for q in questions}
        weights = ds.score_answers({'questions':questions},answers)
        ranked = ds.rank_games(quick,weights,games)
        log.info('OLLAMA_SMOKE survey=PASS count=%s weights=%s recommendations=%s catalog=%s elapsed=%.1fs',len(questions),len(weights),len(ranked),len(games),time.monotonic()-start)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning('OLLAMA_SMOKE FAIL %s elapsed=%.1fs',safe_errors.describe(exc),time.monotonic()-start)
