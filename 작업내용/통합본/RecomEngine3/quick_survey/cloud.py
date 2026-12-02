"""Render data bridge: no API key and no invented metadata."""
import json, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
BASE='games.csv'
LOCK=threading.RLock()
ROWS={}
STATE={'running':False,'done':0,'total':0,'failed':[]}
def snapshot():
    with LOCK:return {**STATE,'failed':list(STATE['failed']),'available':len(ROWS),'base_url':BASE}

def start():
    from .team_data import load
    rows=load()[0]
    with LOCK:
        ROWS.clear(); ROWS.update(rows); STATE.update(done=len(rows),total=len(rows),running=False,failed=[])

def evidence(body):
    from .normalization import normalize
    return normalize(body)['evidence']

def recommend(weights,constraints,db_rows=None):
    from .normalization import normalize, GROUPS
    with LOCK:rows=list(ROWS.values());state=snapshot()
    if db_rows is not None:
        rows=db_rows;state=dict(available=len(rows),total=len(rows),running=False)
    source=BASE if db_rows is None else "games DB"
    games=[]
    for row in rows:
        body=row['data'];facts=row.get('facts') or normalize(body);steam=body.get('steam') or {}
        if not facts['recommendable']:continue
        platforms=constraints.get('platforms',[])
        if platforms and not set(platforms)&set(facts['platforms']):continue
        hits={k:v for k,v in weights.items() if k in facts['codes'] and v}
        score=round(sum(hits.values()),3)
        if score<=0:continue
        budget=sum(v for v in weights.values() if v>0)
        games.append({'app_id':body['appid'],'title':steam['name'],'score':score,
          'match_percent':round(max(0,score)/budget*100) if budget else 0,'matched_weights':hits,
          'evidence':{k:facts['evidence'][k] for k in hits},'header_image':steam.get('header_image'),
          'price':facts['price'],'requirements':facts['requirements'],'platforms':facts['platforms'],
          'fetched_at':row['fetched_at'],'detail_source':source,'store_url':f"https://store.steampowered.com/app/{body['appid']}/"})
    games.sort(key=lambda x:(-x['score'],x['app_id']))
    return {'status':'matched' if games else 'no_match' if rows else 'loading' if state['running'] else 'unavailable',
      'games':games[:5],'collection':state,'candidate_scope':source,
      'unmapped_weights':{k:v for k,v in weights.items() if k not in GROUPS},
      'notes':['Steam·IGDB 원본을 공통 분류로 변환하고 중복 근거는 한 번만 점수에 반영합니다.',
      '모바일 전용 게임은 제외하고 PC·콘솔 동시 지원 게임은 유지합니다.',
      '세션 시간·주간 이용시간·UI 불편함 등 검증할 API 필드가 없는 응답은 프로필에 저장하고 점수에는 반영하지 않습니다.',
      '휴대용 PC는 PC 후보로 비교하며 기기별 호환성은 보장하지 않습니다. 일치율은 추천 정확도가 아닌 선택 가중치 충족 비율입니다.']}
