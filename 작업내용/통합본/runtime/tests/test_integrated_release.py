import os,re
from pathlib import Path
os.environ['USE_MOCK_DB']='true'
from fastapi.testclient import TestClient
from app.main import app
from app.catalog_bridge import definition

def test_release_assets_and_both_track_recommendations():
    with TestClient(app) as c:
        html=c.get('/');assert html.status_code==200
        for asset in re.findall(r'(?:href|src)="(/assets/[^"]+)"',html.text): assert c.get(asset).status_code==200
        for track in ['gamer','nongamer']:
            resp=c.post('/api/local-catalog/recommend',json={'track':track,'answers':{f'q{i}':['0'] for i in range(1,8)}})
            assert resp.status_code==200
            data=resp.json();assert data['collection']['available']==1343 and data['status']=='matched'
            assert all(g['matched_weights'] and g['evidence'] for g in data['games'])
        assert c.post('/api/local-catalog/recommend',json={'track':'gamer','answers':{}}).status_code==422

def test_quick_option_order_matches_calculator():
    from app.survey_v3 import DATA,validate
    from app.catalog_bridge import definition
    from pytest import raises
    for t in ('gamer','nongamer'):
        for stage,source in [('onboarding', DATA['quick'][t]),('profile',DATA['profile'])]:
            qs=definition(t,stage)['questions']
            assert len(qs)==len(source)==(7 if stage=='onboarding' else 30)
            for q,v in zip(qs,source):
                assert q['title']==v['title'] and q['max']==v['max']
                assert [o['label'] for o in q['options']]==[o['label'] for o in v['options']]
    validate('V3_G_ONB_04',['0','1'],'gamer')
    with raises(ValueError):validate('V3_G_ONB_04',['0','3'],'gamer')
    with raises(ValueError):validate('V3_PROFILE_09',['0','1','2'],'nongamer')

def test_revised_answers_are_stored_and_scored_without_overwriting_one_another():
    from app.db import get_supabase
    from app.survey_v3 import DATA
    with TestClient(app) as c:
        sid=c.post('/api/sessions',json={'track':'nongamer'}).json()['id']
        url=f'/api/sessions/{sid}/answers'
        assert c.put(url,json={'answers':[{'question_id':'V3_NG_ONB_04','answer':['0','3']}]}).status_code==422
        ans=['0','1']; field='V3_NG_ONB_04'
        assert c.put(url,json={'answers':[{'question_id':field,'answer':ans}]}).status_code==200
        assert c.post(f'/api/sessions/{sid}/complete',json={'axes':[0]*6}).status_code==200
        sb=get_supabase()
        saved=sb.table('diagnosis_answers').select('*').eq('session_id',sid).execute().data
        assert [a['answer'] for a in saved if a['question_id']==field]==[ans]
        scores=sb.table('analysis_scores').select('*').eq('session_id',sid).execute().data[0]
        assert scores['competition']==23 and scores['comfort']==78
        assert c.get('/api/survey/questions',params={'track':'gamer','stage':'profile'}).json()==c.get('/api/survey/questions',params={'track':'nongamer','stage':'profile'}).json()
