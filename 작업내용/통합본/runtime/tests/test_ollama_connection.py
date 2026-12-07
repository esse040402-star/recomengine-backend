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
