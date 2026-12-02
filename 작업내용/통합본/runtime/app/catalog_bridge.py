from functools import lru_cache
from pathlib import Path
import sys
from fastapi import HTTPException
from typing import Literal
from pydantic import BaseModel
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'RecomEngine3'))
from quick_survey import cloud
from quick_survey.scoring import definition,VERSION,calculate
from quick_survey.service import evaluate

class Selection(BaseModel):
    track: Literal['gamer','nongamer']
    answers: dict[str,list[str]]

@lru_cache(maxsize=1)
def ready():
    cloud.start()
    return True

async def recommend(body:Selection):
    qs=definition(body.track)['questions']
    keys=[f'q{i}' for i in range(1,len(qs)+1)]
    if set(keys)!=set(body.answers): raise HTTPException(422,'일곱 문항에 모두 응답해 주세요.')
    from app import db_catalog
    answers={q['id']:body.answers[k] for k,q in zip(keys,qs)}
    try:
        if db_catalog.enabled():
            scores=calculate(body.track,answers,'onboarding')
            return cloud.recommend(scores['weights'],scores['constraints'],await db_catalog.quick_rows())
        ready()
        return evaluate({'survey_id':'quick_'+body.track,'version':VERSION,'answers':{q['id']:body.answers[k] for k,q in zip(keys,qs)}})['recommendation']
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
