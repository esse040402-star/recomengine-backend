from app.services.catalog_traits import traits
from app.db_catalog import game


def test_korean_and_english_tags_are_equivalent_without_duplicate_weight():
    a=traits({'genres':['액션','어드벤처','롤 플레잉'],'tags':['스토리 풍부','오픈 월드','싱글 플레이어']})
    b=traits({'genres':['Action','Adventure','RPG','액션'],'tags':['Story Rich','Open World','Single-player','Single player']})
    assert a['axes']==b['axes'] and a['axisCoverage']==b['axisCoverage']
    assert a['social']==['solo'] and 'open world' in a['traits']
    assert a['axes'][2]>=85 and a['axes'][3]>=85


def test_unknown_data_is_not_false_neutral_evidence():
    x=traits({'genres':['Indie'],'tags':['Steam Achievements','Family Sharing']})
    assert x['axes']==[50]*6 and x['axisCoverage']==[False]*6
    assert x['social']==[] and x['visuals']==[]


def test_source_metadata_and_portable_pc():
    row={'steam_app_id':123,'title':'QA','platforms':['윈도우'], 'source_data':{'team_export':{'igdb_keywords':'스토리 풍부 | Pixel Graphics','igdb_game_modes':'Single player','steam_coming_soon':'True'}}}
    g=game(row)
    assert g['platforms']==['pc','umpc'] and g['comingSoon'] is True
    assert g['social']==['solo'] and g['visuals']==['pixel'] and g['axisCoverage'][3]


def test_known_risks_and_competitive_mode():
    x=traits({'tags':['PvP','Horror','In-App Purchases','Souls-like','First person']})
    assert set(x['risks'])>={'pvp','horror','monetization','difficulty','motion'}
    assert x['social']==['pvp'] and x['axes'][5]>=85
