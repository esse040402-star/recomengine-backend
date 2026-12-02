"""Build the team's survey weights in the isolated local DB only."""
import json
from pathlib import Path
from app.mock_db import MockSupabase
from app.services.recommender import AXES
from scripts.import_game_trait_scores import build_score_rows, DEFAULT_SOURCE
DATA=Path(__file__).resolve().parents[1]/'data'

def load_local_traits(db):
    if not isinstance(db,MockSupabase):
        raise RuntimeError('Local memory database required')
    tables=db.tables
    ids={axis:axis for axis in AXES}
    tables['taste_traits']=[{'trait_id':a,'trait_name':a} for a in AXES]
    tables['survey_questions']=json.loads((DATA/'survey_questions.json').read_text(encoding='utf8'))
    options=[];weights=[];available=set()
    for q in tables['survey_questions']:
        for i,label in enumerate(q.get('options',[])):
            key=f"{q['id']}:{i}";available.add(key)
            options.append(dict(option_id=key,question_id=q['id'],option_order=i,option_text=label))
    for row in json.loads((DATA/'trait_mappings.json').read_text(encoding='utf8'))['mappings']:
        group='G' if row['track']=='gamer' else 'NG'
        stage='ONB' if row['stage']=='onboarding' else 'PROFILE'
        qid=f"{group}_{stage}_{int(row['question_no']):02d}"
        for i,scores in enumerate(row['option_scores']):
            key=f'{qid}:{i}'
            if key in available:
                weights.extend(dict(option_id=key,trait_id=a,base_weight=float(v)) for a,v in scores.items() if a in ids)
    tables['survey_options']=options
    tables['option_trait_scores']=weights
    doc=json.loads(DEFAULT_SOURCE.read_text(encoding='utf8'))
    rows,_,_=build_score_rows(doc,{str(r['steam_app_id']):r['id'] for r in tables['games']},ids)
    tables['game_trait_scores']=rows
