"""Opt-in live inference check of the real API routes. No account or database writes."""
import asyncio
import logging
import time

import httpx
from app.config import get_settings
from app.services import dynamic_survey as ds, ollama, safe_errors

log = logging.getLogger(__name__)

async def run_smoke():
    start=time.monotonic()
    try:
        reply=await asyncio.wait_for(ollama.probe_chat_json(
            'JSON 객체만 반환하세요.','result 값이 ok인 JSON 객체 하나를 반환하세요.',max_tokens=128),timeout=90)
        if reply.get('result')!='ok': raise ValueError('smoke reply mismatch')
        log.info('OLLAMA_SMOKE chat=PASS model=%s elapsed=%.1fs',get_settings().ollama_model,time.monotonic()-start)
        from app.main import app
        quick={q['id']:[q['options'][0]['id']] for q in ds.survey_v3.DATA['quick']['gamer']}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://smoke.local',timeout=330) as client:
            r=await client.post('/api/survey/dynamic/generate',json={'track':'gamer','answers':quick,'request':'스토리와 탐험을 좋아하고 혼자 즐길 게임을 찾습니다.'})
            r.raise_for_status()
            generated=r.json()
            questions=generated['questions']
            assert 20<=len(questions)<=30 and generated['question_count']==len(questions)
            log.info('OLLAMA_SMOKE generate_api=PASS count=%s elapsed=%.1fs',len(questions),time.monotonic()-start)
            answers={q['id']:[q['options'][0]['id']] for q in questions}
            r=await client.post('/api/survey/dynamic/score',json={'token':generated['token'],'answers':answers})
            r.raise_for_status()
            result=r.json()
            assert result['survey_id']==generated['survey_id'] and result['weights'] and result['adjustments']
            log.info('OLLAMA_SMOKE score_api=PASS count=%s weights=%s adjustments=%s recommendations=%s elapsed=%.1fs',len(questions),len(result['weights']),len(result['adjustments']),len(result['recommendations']),time.monotonic()-start)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning('OLLAMA_SMOKE FAIL %s elapsed=%.1fs',safe_errors.describe(exc),time.monotonic()-start)
