import asyncio
import os
os.environ['USE_MOCK_DB']='true'

import httpx
from app.config import get_settings
from app.services import ollama


def test_disabled_probe_does_not_contact_ollama(monkeypatch):
    monkeypatch.setattr(get_settings(), 'ollama_connection_enabled', False)
    async def fail():
        raise AssertionError('disabled connection must not make a request')
    monkeypatch.setattr(ollama, '_fetch_models', fail)
    assert asyncio.run(ollama.list_models()) is None


def test_remote_probe_uses_bearer_and_no_redirect(monkeypatch):
    settings=get_settings()
    monkeypatch.setattr(settings, 'ollama_connection_enabled', True)
    monkeypatch.setattr(settings, 'ollama_base_url', 'https://example.invalid')
    monkeypatch.setattr(settings, 'ollama_bearer_token', 'test-only-key')
    real_client=httpx.AsyncClient
    def handler(request):
        assert str(request.url)=='https://example.invalid/api/tags'
        assert request.headers['Authorization']=='Bearer test-only-key'
        return httpx.Response(200,json={'models':[{'name':'gemma4:12b'}]})
    def client(**kw):
        assert kw['follow_redirects'] is False
        return real_client(transport=httpx.MockTransport(handler),**kw)
    monkeypatch.setattr(ollama.httpx,'AsyncClient',client)
    assert asyncio.run(ollama.list_models())==['gemma4:12b']


def test_missing_remote_key_and_http_are_rejected(monkeypatch):
    settings=get_settings()
    monkeypatch.setattr(settings,'ollama_connection_enabled',True)
    monkeypatch.setattr(settings,'ollama_base_url','https://example.invalid')
    monkeypatch.setattr(settings,'ollama_bearer_token','')
    assert asyncio.run(ollama.list_models()) is None
    monkeypatch.setattr(settings,'ollama_bearer_token','test-only-key')
    monkeypatch.setattr(settings,'ollama_base_url','http://example.invalid')
    assert asyncio.run(ollama.list_models()) is None


def test_probe_failure_does_not_break_web_status(monkeypatch):
    monkeypatch.setattr(get_settings(),'ollama_connection_enabled',True)
    async def fail():
        raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(ollama,'_fetch_models',fail)
    assert asyncio.run(ollama.list_models()) is None


def test_natural_conversation_preserves_model_text_and_thinking(monkeypatch):
    import json
    settings = get_settings()
    monkeypatch.setattr(settings, 'ollama_connection_enabled', True)
    monkeypatch.setattr(settings, 'ollama_base_url', 'https://example.invalid')
    monkeypatch.setattr(settings, 'ollama_bearer_token', 'test-only-key')
    monkeypatch.setattr(ollama, '_sem', None)
    real_client = httpx.AsyncClient
    messages = [{'role':'user','content':'게임 추천해줘'}]
    def handler(request):
        assert request.headers['Authorization']=='Bearer test-only-key'
        payload=json.loads(request.content)
        assert 'format' not in payload
        assert payload['think'] is True
        assert payload['messages']==messages
        return httpx.Response(200,json={'message':{'content':'**Elden Ring** 추천합니다.'}})
    monkeypatch.setattr(ollama.httpx,'AsyncClient',lambda **kw:real_client(transport=httpx.MockTransport(handler),**kw))
    assert asyncio.run(ollama.conversation(messages))=='**Elden Ring** 추천합니다.'


def test_natural_chat_cards_never_replace_or_reorder_model_titles():
    from app.services.gemma_natural import extract_titles, match_cards
    reply = '추천할게요.\n### 1. 레드 데드 리뎀션 2 (Red Dead Redemption 2)\n* **특징:** 오픈월드입니다.\n### 2. **The Witcher 3: Wild Hunt**\n- **추천 이유:** 풍부한 서사\n### 3. Unknown Game'
    titles=extract_titles(reply,'오픈월드 게임 3개 추천')
    assert titles==['Red Dead Redemption 2','The Witcher 3: Wild Hunt','Unknown Game']
    games=[{'id':'wrong','title':'POSTAL 2'},{'id':'witcher','title':'The Witcher 3: Wild Hunt'},{'id':'rdr','title':'Red Dead Redemption 2'}]
    results=asyncio.run(match_cards(titles,games,external=False))
    assert [r['game']['id'] for r in results]==['rdr','witcher']
    assert extract_titles('1. **Vigor** 스탯 올리세요.','엘든 링 초보 팁 알려줘')==[]


def test_natural_cards_are_positioned_after_individual_descriptions():
    from app.services.gemma_natural import extract_entries, match_cards, place_cards
    reply = '평가 좋은 게임입니다.\n\n1. **엘든 링 (Elden Ring)**\n설명 첫째.\n\n2. **더 위쳐 3: 와일드 헌트 (The Witcher 3: Wild Hunt)**\n설명 둘째.\n\n3. **고스트 오브 쓰시마 (Ghost of Tsushima)**\n설명 셋째.\n\n4. **젤다의 전설 브레스 오브 더 와일드 (The Legend of Zelda: Breath of the Wild)**\n설명 넷째.\n\n혹시 더 필요하신가요?'
    entries = extract_entries(reply, '평가 좋은 오픈월드 게임 추천')
    assert [e['after_line'] for e in entries] == [3,6,9,12]
    games = [{'id':'elden','title':'ELDEN RING'}, {'id':'witcher','title':'The Witcher 3: Wild Hunt - Complete Edition'}, {'id':'ghost','title':"Ghost of Tsushima DIRECTOR'S CUT"}, {'id':'wrong','title':'The Legend of Zelda: Tears of the Kingdom'}]
    results=asyncio.run(match_cards([e['title'] for e in entries],games,external=False))
    cards=place_cards(entries,results)
    assert [c['game']['id'] for c in cards[:3]]==['elden','witcher','ghost']
    assert cards[3]['unverified'] is True
    assert cards[3]['game']['title']=='The Legend of Zelda: Breath of the Wild'
    assert [c['after_line'] for c in cards]==[3,6,9,12]


def test_chat_matches_known_steam_ids_and_renamed_editions():
    from app.services.gemma_natural import choose_game, place_cards, extract_entries
    games = [
        {'id':'witcher','steam_app_id':292030,'title':'The Witcher 3: Wild Hunt — Remastered'},
        {'id':'ghost','steam_app_id':2215430,'title':"Ghost of Tsushima DIRECTOR’S CUT"},
        {'id':'other','steam_app_id':999,'title':'Ghost of Yotei'},
    ]
    assert choose_game('The Witcher 3: Wild Hunt',games)['id']=='witcher'
    assert choose_game('Ghost of Tsushima',games)['id']=='ghost'
    assert choose_game('The Witcher 2',games) is None
    entries=extract_entries('1. **The Witcher 3: Wild Hunt**\n설명\n2. **Ghost of Tsushima**\n설명','추천해줘')
    cards=place_cards(entries,[])
    assert [c['game']['steam_app_id'] for c in cards]==[292030,2215430]
    assert all('unverified' not in c for c in cards)
    assert all(c['game']['cover_url'].endswith('/header.jpg') for c in cards)


def test_chat_resolves_localized_db_and_roman_title_without_replacing_games():
    from app.services.gemma_natural import TitleIndex, extract_titles, match_cards
    games = [
        {'id':'metro','title':'메트로 엑소더스','steam_app_id':412020,'steam_name':'Metro Exodus'},
        {'id':'bf5','title':'Battlefield™ V','steam_app_id':1238810},
        {'id':'bf1','title':'Battlefield™ 1','steam_app_id':1238840},
        {'id':'bf6','title':'Battlefield™ 6','steam_app_id':2807960},
        {'id':'other','title':'Sid Meier’s Civilization VI','steam_app_id':289070},
    ]
    index=TitleIndex(games)
    assert index.choose('Metro Exodus')['id']=='metro'
    assert index.choose('Battlefield 5')['id']=='bf5'
    assert index.choose('Battlefield 1')['id']=='bf1'
    assert index.choose('Battlefield 6')['id']=='bf6'
    assert index.choose('Battlefield 4') is None
    assert index.choose('Battlefield') is None
    assert index.choose('Sid Meier’s Civilization 6')['id']=='other'
    assert extract_titles('1. Metro: Last Light\n설명','추천해줘')==['Metro: Last Light']
    results=asyncio.run(match_cards(['Metro Exodus','Battlefield 5'],games,external=False))
    assert [r['game']['steam_app_id'] for r in results]==[412020,1238810]
    assert all(r['game']['cover_url'].endswith('/header.jpg') for r in results)


def test_shipped_catalog_all_unique_titles_are_indexed():
    import json
    from app.services.gemma_natural import ROOT, TitleIndex, catalog_rows, app_id, key
    raw=json.loads((ROOT/'data/catalog_apps.json').read_text(encoding='utf-8'))['games']
    rows=[{'id':name,'steam_app_id':row['app'],'title':row['title']} for name,row in raw.items()]
    index=TitleIndex(rows)
    assert len(index.by_app)==len(rows)
    assert len(rows)>=622
    for row in rows:
        assert app_id(index.by_app[str(row['steam_app_id'])])==str(row['steam_app_id'])
        if len({app_id(g) for g in index.exact[key(row['title'])]})==1:
            assert app_id(index.choose(row['title']))==str(row['steam_app_id'])
    assert set(index.by_app).issubset(catalog_rows())


def test_chat_catalog_merges_live_localized_names_with_same_app(monkeypatch):
    from app.services import gemma_natural as gn
    monkeypatch.setattr(gn,'catalog_rows',lambda:{'412020':{'id':'steam-412020','steam_app_id':412020,'title':'Metro Exodus','steam_name':'Metro Exodus'}})
    merged=gn.merge_catalog([{'id':'db-uuid','steam_app_id':412020,'title':'메트로 엑소더스','cover_url':'https://example.com/metro.jpg'}])
    result=gn.TitleIndex(merged).choose('Metro Exodus')
    assert result['id']=='db-uuid'
    assert result['cover_url']=='https://example.com/metro.jpg'


def test_chat_korean_keys_remain_distinct_and_resolve_aliases():
    from app.services.gemma_natural import key, TitleIndex
    assert key('한글 게임') != key('다른 게임')
    index = TitleIndex([{'id':'metro','title':'Metro Exodus','steam_app_id':412020},{'id':'bf5','title':'Battlefield™ V','steam_app_id':1238810}])
    assert index.choose('메트로 엑소더스')['id']=='metro'
    assert index.choose('배틀필드 5')['id']=='bf5'


def test_chat_title_index_preserves_non_latin_titles():
    from app.services.gemma_natural import TitleIndex
    games=[{'id':'jp','title':'麻雀一番街','steam_app_id':1954420},{'id':'cn','title':'墲人之境-无人之境','steam_app_id':1242700}]
    index=TitleIndex(games)
    for game in games:
        assert index.choose(game['title'])['id']==game['id']


def _verified_game(title, app, image=True):
    return {'id':f'db-{app}', 'title':title, 'steam_app_id':app,
            'cover_url':f'https://example.com/{app}.jpg' if image else None}

def test_chat_gate_leaves_valid_natural_answer_unchanged():
    from app.services import gemma_natural as gn
    reply='추천합니다.\n1. **Elden Ring**\n기존 설명입니다.\n\n2. **Metro Exodus**\n기존 설명 두 번째입니다.'
    async def forbidden(*args):
        raise AssertionError('valid answer must not call the model again')
    actual,cards=asyncio.run(gn.verify_recommendations(reply,'게임 2개 추천',[],[
        _verified_game('Elden Ring',1245620),_verified_game('Metro Exodus',412020)],forbidden))
    assert actual==reply
    assert [c['game']['steam_app_id'] for c in cards]==[1245620,412020]

def test_chat_gate_replaces_only_missing_games_and_retains_original_explanation():
    from app.services import gemma_natural as gn
    reply='5개입니다.\n1. **Elden Ring**\n기존 설명.\n\n2. **No DB Game**\n없는 게임 설명.\n\n3. **Metro Exodus**\n이미지가 없는 게임 설명.'
    games=[_verified_game('Elden Ring',1245620),_verified_game('Metro Exodus',412020,False),
           _verified_game('Battlefield V',1238810),_verified_game('The Witcher 3: Wild Hunt',292030)]
    calls=[]
    async def repair(messages):
        calls.append(messages)
        return '1. **Battlefield V**\n대체 설명 A.\n\n2. **The Witcher 3: Wild Hunt**\n대체 설명 B.'
    actual,cards=asyncio.run(gn.verify_recommendations(reply,'게임 3개 추천',[],games,repair))
    assert len(calls)==1
    assert 'No DB Game' not in actual and 'Metro Exodus' not in actual
    assert '기존 설명.' in actual and '대체 설명 A.' in actual and '대체 설명 B.' in actual
    assert [c['game']['steam_app_id'] for c in cards]==[1245620,1238810,292030]
    lines=actual.split('\n')
    assert all(lines[c['after_line']].endswith('설명.') or lines[c['after_line']].startswith('대체 설명') for c in cards)

def test_chat_gate_does_not_leak_invalid_or_duplicate_repair_results():
    from app.services import gemma_natural as gn
    games=[_verified_game('Elden Ring',1245620),_verified_game('Metro Exodus',412020,False)]
    async def repair(messages):
        return '1. **Elden Ring**\n중복.\n2. **Metro Exodus**\n없는 사진.\n3. **Unknown**\n없는 게임.'
    actual,cards=asyncio.run(gn.verify_recommendations('1. **Elden Ring**\n기존 설명.\n2. **Unknown**\n설명.','게임 2개 추천',[],games,repair))
    assert [c['game']['steam_app_id'] for c in cards]==[1245620]
    assert 'Unknown' not in actual and 'Metro Exodus' not in actual
    assert '현재 DB' not in actual

def test_database_only_catalog_never_certifies_snapshot_only_rows_or_images(monkeypatch):
    from app.services import gemma_natural as gn
    monkeypatch.setattr(gn,'catalog_rows',lambda:{
        '1':{'id':'steam-1','steam_app_id':1,'title':'Example','cover_url':'https://example.com/1.jpg'},
        '2':{'id':'steam-2','steam_app_id':2,'title':'Snapshot','cover_url':'https://example.com/2.jpg'}})
    rows=gn.merge_catalog([{'id':'db-1','steam_app_id':1,'title':'Example','cover_url':None}],database_only=True)
    assert len(rows)==1 and not gn.eligible_game(rows[0])
    assert gn.eligible_game(_verified_game('Game',123))
    assert not gn.eligible_game({'id':'db-1','title':'Game','steam_app_id':1,'cover_url':'https://example.com/placeholder.jpg'})

def test_chat_gate_general_advice_is_not_a_game_recommendation():
    from app.services import gemma_natural as gn
    assert not gn.is_recommendation('엘든 링 초보 팁')
    assert not gn.is_recommendation('엘든 링 무기 추천')
    assert gn.is_recommendation('평가 좋은 오픈월드 게임 5개 추천해줘')
    assert gn.is_recommendation('지금 게임은 빼고 다른 5개',[{'role':'user','content':'게임 추천해줘'}])


def _tagged_game(title,app,tags,genres=("Action",)):
    return {**_verified_game(title,app),"tags":list(tags),"genres":list(genres),"platforms":["PC"]}

def test_chat_fallback_fills_five_tps_without_unrelated_fps_or_action_games():
    from app.services import gemma_natural as gn
    games=[_tagged_game(f'TPS {i}',i,['Third Person','Shooter','Co-op']) for i in range(1,6)]
    games += [_tagged_game('FPS only',10,['First Person','Shooter']),
              _tagged_game('Sword action',11,['Third Person','Melee']),
              _tagged_game('Unrelated',12,['Puzzle'],('Puzzle',))]
    async def repair(messages):
        return '1. **FPS only**\n설명.\n2. **Sword action**\n설명.'
    reply='1. **TPS 1**\n원래 추천 이유.\n2. **Missing**\n설명.'
    actual,cards=asyncio.run(gn.verify_recommendations(reply,'3인칭 총게임 5개만 추천해줘',[],games,repair))
    assert len(cards)==5
    assert {c['game']['steam_app_id'] for c in cards}==set(range(1,6))
    assert '원래 추천 이유.' in actual and '현재 DB' not in actual
    assert 'FPS only' not in actual and 'Sword action' not in actual
    assert all(c['after_line']<len(actual.splitlines()) for c in cards)

def test_chat_fallback_never_pads_unrelated_games_when_no_close_match():
    from app.services import gemma_natural as gn
    games=[_tagged_game('FPS only',10,['First Person','Shooter']),_tagged_game('Sword action',11,['Third Person','Melee'])]
    async def repair(messages):
        return '1. **FPS only**\n설명.'
    actual,cards=asyncio.run(gn.verify_recommendations('1. **Missing**\n설명.','3인칭 총게임 5개 추천',[],games,repair))
    assert cards==[] and '현재 DB' not in actual and 'FPS only' not in actual

def test_chat_fallback_prefers_specific_shared_features_over_generic_action():
    from app.services import gemma_natural as gn
    games=[_tagged_game('Original',1,['Open World','Stealth','Story Rich']),
           _tagged_game('Close',2,['Open World','Stealth','Story Rich']),
           _tagged_game('Generic',3,['Multiplayer']),
           _tagged_game('Less close',4,['Open World'])]
    async def repair(messages):
        raise TimeoutError()
    reply='1. **Original**\n원본 설명.\n2. **Missing**\n설명.'
    actual,cards=asyncio.run(gn.verify_recommendations(reply,'게임 2개 추천',[],games,repair))
    assert [c['game']['steam_app_id'] for c in cards]==[1,2]
    assert '현재 DB' not in actual

def test_chat_fallback_inherits_tps_and_excludes_previous_titles():
    from app.services import gemma_natural as gn
    games=[_tagged_game('Previous',1,['Third Person Shooter']),_tagged_game('New',2,['Third Person Shooter']),_tagged_game('FPS',3,['FPS'])]
    history=[{'role':'user','content':'3인칭 총게임 추천해줘'},{'role':'assistant','content':'1. **Previous**\n설명.'},{'role':'user','content':'다른 1개 추천해줘'}]
    async def repair(messages):
        return '1. **Previous**\n설명.'
    actual,cards=asyncio.run(gn.verify_recommendations('1. **Missing**\n설명.','다른 1개 추천해줘',history,games,repair))
    assert [c['game']['steam_app_id'] for c in cards]==[2]

def test_chat_fallback_can_fill_explicit_request_without_parseable_first_reply():
    from app.services import gemma_natural as gn
    games=[_tagged_game('TPS A',1,['Third Person Shooter']),_tagged_game('TPS B',2,['Third Person','Shooter'])]
    async def repair(messages):
        raise TimeoutError()
    actual,cards=asyncio.run(gn.verify_recommendations('추천을 찾고 있어요.','3인칭 총게임 2개 추천',[],games,repair))
    assert len(cards)==2
