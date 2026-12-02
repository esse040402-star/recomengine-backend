"""Versioned answers reference the same immutable choices that the browser displays."""
import json
from pathlib import Path
DATA=json.loads((Path(__file__).resolve().parents[1]/'data/survey_v3.json').read_text(encoding='utf8'))
AXES=('physical','strategy','exploration','emotion','comfort','competition')
GROUPS={**{'V3_'+s+'_ONB':DATA['quick'][t] for s,t in [('G','gamer'),('NG','nongamer')]},'V3_PROFILE':DATA['profile']}
BY_ID={f'{prefix}_{i:02}':q for prefix,qs in GROUPS.items() for i,q in enumerate(qs,1)}

def validate(key,answers,track):
    q=BY_ID.get(key)
    if not q or (key.startswith('V3_G_ONB') and track!='gamer') or (key.startswith('V3_NG_ONB') and track!='nongamer'):
        raise ValueError('설문 문항 또는 대상이 일치하지 않습니다.')
    if not isinstance(answers,list) or not 1<=len(answers)<=q['max'] or not all(isinstance(v,str) for v in answers) or len(set(answers))!=len(answers):
        raise ValueError('문항 선택 개수를 확인해 주세요.')
    lookup={o['id']:o for o in q['options']}
    if any(v not in lookup for v in answers) or len(answers)>1 and any(lookup[v]['prefs'].get('none') for v in answers):
        raise ValueError('허용되지 않는 선택지 조합입니다.')

def session_scores(answers,sb,sid):
    sums=[0.]*6; weights=[0.]*6; mapped=0
    for a in answers:
        q=BY_ID.get(a['question_id'])
        if not q:continue
        selected=[o for o in q['options'] if o['id'] in a['answer']]
        w=1.4 if 'PROFILE' in a['question_id'] else .55
        mapped+=any(o['values'] for o in selected)
        for i in range(6):
            values=[o['values'][str(i)] for o in selected if str(i) in o['values']]
            if values:sums[i]+=w*sum(values)/len(values);weights[i]+=w
    axes=[int(sums[i]/weights[i]+.5) if weights[i] else 50 for i in range(6)]
    scores=dict(zip(AXES,axes))
    traits=sb.table('taste_traits').select('trait_id,trait_name').execute().data or []
    records=[dict(session_id=sid,trait_id=t['trait_id'],trait_score=scores[t['trait_name']]) for t in traits if t['trait_name'] in scores]
    if records:sb.table('survey_trait_scores').upsert(records,on_conflict='session_id,trait_id').execute()
    return dict(scores=scores,axes=axes,mapped_questions=mapped)

def questions(track,stage):
    prefix='V3_PROFILE' if stage=='profile' else 'V3_'+('G' if track=='gamer' else 'NG')+'_ONB'
    return [dict(id=f'{prefix}_{n:02}',track='common' if stage=='profile' else track,stage=stage,question_no=n,category=q['field'],question_text=q['title'],select_type='SINGLE' if q['max']==1 else 'MULTI_MAX_'+str(q['max']),options=[o['label'] for o in q['options']],exclusive=[o['id'] for o in q['options'] if o['prefs'].get('none')]) for n,q in enumerate(GROUPS[prefix],1)]
