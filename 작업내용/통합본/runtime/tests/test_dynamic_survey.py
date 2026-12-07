import json
import os
os.environ['USE_MOCK_DB']='true'
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.config import get_settings
from app.services import dynamic_survey as ds, ollama, games_repo, throttle


def quick(track='gamer'):
    return {q['id']:[q['options'][0]['id']] for q in ds.survey_v3.DATA['quick'][track]}


def batch(n=1, count=5):
    return {'questions':[{'title':f'어떤 플레이 경험을 더 좋아하시나요? 세부 질문 {i}', 'topic':f'세부 취향 {i}', 'max':2,
        'options':[{'label':'이야기 감상','weights':[{'field':'axis','value':'emotion','score':3}]},
                   {'label':'정교한 조작','weights':[{'field':'axis','value':'physical','score':3}]},
                   {'label':'특별한 선호 없음','weights':[]}]} for i in range((n-1)*5+1,(n-1)*5+count+1)]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(),'ollama_survey_enabled',True)
    monkeypatch.setattr(throttle,'_failures',{})
    async def games(_):
        return [{'id':'story','title':'Story game','genres':['Adventure'],'tags':['Story Rich'],'platforms':['PC']},
                {'id':'mobile','title':'Mobile only','genres':['Adventure'],'tags':['Story Rich'],'platforms':['Android']}]
    monkeypatch.setattr(games_repo,'load_all_games',games)
    with TestClient(app) as c:yield c


@pytest.mark.parametrize('total',[20,23,30])
def test_dynamic_survey_generate_and_score(client,monkeypatch,total):
    calls=[]
    async def fake(system,user,**kwargs):
        p=json.loads(user);calls.append(p)
        assert len(p['first_seven'])==7
        if p.get('task')=='topic_plan': return {'topics':[f'세부 취향 {i}' for i in range(1,total+1)]}
        if 'batch' not in p: return {'question_count':total}
        out=batch(p['batch'],p['batch_questions'])
        for q,topic in zip(out['questions'],p['required_topics']): q['topic']=topic
        return out
    monkeypatch.setattr(ollama,'survey_chat_json',fake)
    res=client.post('/api/survey/dynamic/generate',json={'track':'gamer','answers':quick()})
    assert res.status_code==200,res.text
    d=res.json();assert len(d['questions'])==total==d['question_count']
    assert len(calls)==2+(total+4)//5
    assert len(calls[-1]['previous_topics'])==((total-1)//5)*5
    answers={q['id']:['0'] for q in d['questions']}
    r=client.post('/api/survey/dynamic/score',json={'token':d['token'],'answers':answers})
    assert r.status_code==200,r.text
    assert r.json()['weights']==[{'field':'axis','value':'emotion','score':float(total*3)}]
    assert r.json()['persisted'] is False
    assert all(x['game_id']!='mobile' for x in r.json()['recommendations'])
    bad=answers.copy();bad['d01']=['0','2']
    assert client.post('/api/survey/dynamic/score',json={'token':d['token'],'answers':bad}).status_code==422
    assert client.post('/api/survey/dynamic/score',json={'token':d['token']+'x','answers':answers}).status_code==422
    assert client.post('/api/survey/dynamic/score',headers={'Authorization':'Bearer mock-other'},json={'token':d['token'],'answers':answers}).status_code==422


def test_invalid_ai_mapping_retried_then_rejected(client,monkeypatch):
    calls=[]
    async def bad(system,user,**k):
        req=json.loads(user)
        if req.get('task')=='topic_plan': return {'topics':[f'세부 취향 {i}' for i in range(1,21)]}
        if 'batch' not in req: return {'question_count':20}
        calls.append(1);p=batch();
        for q in p['questions']: q['options'][0]['weights'][0]['value']='not-in-db'
        return p
    monkeypatch.setattr(ollama,'survey_chat_json',bad)
    r=client.post('/api/survey/dynamic/generate',json={'track':'nongamer','answers':quick('nongamer')})
    assert r.status_code==503 and len(calls)==6


def test_quick_answers_invalid_and_disabled(client,monkeypatch):
    a=quick();a['q1']=['0','3']
    assert client.post('/api/survey/dynamic/generate',json={'track':'gamer','answers':a}).status_code==422
    monkeypatch.setattr(get_settings(),'ollama_survey_enabled',False)
    assert client.post('/api/survey/dynamic/generate',json={'track':'gamer','answers':quick()}).status_code==503


def test_price_unknown_not_free_and_actual_catalog_comparison():
    assert ds.price_bucket({}) is None
    assert ds.price_bucket({'price_info':{'currency':'KRW','initial':0,'final':0,'discount_percent':0}})=='free'
    assert ds.price_bucket({'price_info':{'currency':'KRW','initial':5000000,'final':2500000,'discount_percent':50}})=='20000_to_50000'
    ctx={'prefs':{'platforms':['pc'],'avoid':['horror']},'axes':[50,50,50,90,50,50]}
    rows=[{'id':key,'title':key,'genres':['Adventure'],'tags':tags,'platforms':platforms} for key,tags,platforms in [('story',['Story Rich'],['PC']),('horror',['Horror','Story Rich'],['PC']),('mobile',['Story Rich'],['Android'])]]
    out=ds.rank_games(ctx,[{'field':'tag','value':'story rich','score':3}],rows)
    assert [x['game_id'] for x in out]==['story']


def test_duplicate_questions_and_boolean_weights_rejected():
    q=ds.quick_context('gamer',quick());v=ds.vocabulary([]);b=batch();b['questions'][1]['topic']=b['questions'][0]['topic']
    with pytest.raises(ValueError):ds.validate_batch(b,v,[],q)
    b=batch();b['questions'][0]['options'][0]['weights'][0]['score']=True
    with pytest.raises(ValueError):ds.validate_batch(b,v,[],q)


@pytest.mark.parametrize('value',[19,31,True,20.0,'25',None])
def test_invalid_plan_count_rejected(value):
    with pytest.raises(ValueError):ds.validate_count({'question_count':value})


def test_partial_batch_retries_only_missing_questions(client,monkeypatch):
    calls=[]
    async def fake(system,user,**kwargs):
        p=json.loads(user)
        if p.get('task')=='topic_plan': return {'topics':[f'고유 세부 취향 {i}' for i in range(1,22)]}
        if 'batch' not in p: return {'question_count':21}
        calls.append(p['batch_questions'])
        n=len(p['previous_topics'])
        out=batch(1,p['batch_questions'])
        for i,q in enumerate(out['questions'],n+1):
            q['title']=f'새로운 플레이 경험의 세부 질문 {i}'
            q['topic']=f'고유 세부 취향 {i}'
        if len(calls)==1:
            out['questions'][-1]['options'][0]['weights'][0]['value']='not-in-db'
        return out
    monkeypatch.setattr(ollama,'survey_chat_json',fake)
    r=client.post('/api/survey/dynamic/generate',json={'track':'gamer','answers':quick()})
    assert r.status_code==200,r.text
    assert len(r.json()['questions'])==21
    assert calls[:2]==[5,1]


def test_attribute_codes_preserve_server_validated_mapping():
    vocab=ds.vocabulary([{'genres':['Adventure'],'tags':['Story Rich']}])
    codes=ds.attribute_codes(vocab)
    code=next(k for k,v in codes.items() if v==('tag','story rich'))
    item={'options':[{'label':'스토리 선호','weights':[{'attribute':code,'score':3}]}]}
    assert ds.decode_question(item,vocab)['options'][0]['weights']==[{'field':'tag','value':'story rich','score':3}]
    item['options'][0]['weights'][0]['attribute']='A999'
    with pytest.raises(ValueError):ds.decode_question(item,vocab)
    assert ds.question_schema(vocab,3)['properties']['questions']['minItems']==3


def test_catalog_adjustments_use_real_app_ids_and_canonical_metadata():
    games=[{'steam_app_id':111,'genres':['어드벤처'],'tags':['스토리 풍부']},
           {'steam_app_id':222,'genres':['Action'],'tags':['Horror']},
           {'steam_app_id':333,'genres':['Indie'],'tags':[]}]
    weights=[{'field':'tag','value':'story rich','score':3},{'field':'tag','value':'horror','score':-3}]
    result=ds.catalog_adjustments(weights,games)
    assert result['111']>0 and result['222']<0
    assert '333' not in result
    assert ds.catalog_adjustments([],games)=={}


def test_neutral_and_mixed_completion_without_catalog(client, monkeypatch):
    import random
    ctx = ds.quick_context('gamer', quick())
    qs = []
    for i in range(1,5):
        qs += ds.validate_batch(batch(i), {'axis': ['physical','emotion']}, qs, ctx)
    token = ds.issue('gamer',ctx,qs,None)['token']
    async def offline(*args):
        raise AssertionError("completion must not read the catalog")
    monkeypatch.setattr(games_repo,'load_all_games',offline)
    rng = random.Random(782)
    for choices in ([['2']]*20, [rng.choice([['0'],['1'],['2'],['0','1']]) for _ in qs]):
        answers=dict(zip((q['id'] for q in qs),choices))
        r=client.post('/api/survey/dynamic/score',json={'token':token,'answers':answers,'weights_only':True})
        assert r.status_code==200
        assert r.json()['weights']==ds.score_answers({'questions':qs},answers)


def test_chat_without_survey(client, monkeypatch):
    async def model(messages):
        assert [m['role'] for m in messages]==['system','user']
        assert messages[-1]['content']=='게임 추천'
        return '응답'
    monkeypatch.setattr(ollama,'conversation',model)
    response=client.post('/api/ai/conversation',json={'message':'게임 추천','mode':'conversation','profile_context':{'ignored':True}})
    assert response.json()=={'reply':'응답','results':[],'mode':'conversation'}


def test_chat_recommendation_checks_only_live_db_and_repairs_missing_cards(client,monkeypatch):
    from app.services import gemma_natural as gn
    calls=[]
    async def model(messages):
        calls.append(messages)
        if len(calls)==1:
            assert messages[-1]['content']=='게임 2개 추천해줘'
            assert 'DB 게임 목록' not in messages[0]['content']
            return '1. **Elden Ring**\n원본 설명.\n2. **Unknown Game**\n미등록 설명.'
        return '1. **Metro Exodus**\n대체 설명.'
    async def catalog(*,database_only=False):
        assert database_only is True
        return [{'id':'db-1','title':'Elden Ring','steam_app_id':1245620,'cover_url':'https://example.com/1.jpg'},
                {'id':'db-2','title':'Metro Exodus','steam_app_id':412020,'cover_url':'https://example.com/2.jpg'}]
    monkeypatch.setattr(ollama,'conversation',model)
    monkeypatch.setattr(gn,'load_chat_catalog',catalog)
    response=client.post('/api/ai/conversation',json={'message':'게임 2개 추천해줘','mode':'conversation'})
    assert response.status_code==200
    data=response.json()
    assert 'Unknown Game' not in data['reply'] and '원본 설명.' in data['reply']
    assert [r['game']['steam_app_id'] for r in data['results']]==[1245620,412020]
    assert len(calls)==2
