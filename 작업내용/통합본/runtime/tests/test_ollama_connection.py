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

    
def test_chat_json_uses_authenticated_remote_model(monkeypatch):
    import json
    settings = get_settings()
    monkeypatch.setattr(settings, 'ollama_connection_enabled', True)
    monkeypatch.setattr(settings, 'ollama_base_url', 'https://example.invalid')
    monkeypatch.setattr(settings, 'ollama_bearer_token', 'test-only-key')
    monkeypatch.setattr(ollama, '_sem', None)
    real_client = httpx.AsyncClient
    def handler(request):
        assert str(request.url) == 'https://example.invalid/api/chat'
        assert request.headers['Authorization'] == 'Bearer test-only-key'
        payload = json.loads(request.content)
        assert payload['model'] == settings.ollama_model
        assert payload['format'] == 'json'
        assert payload['stream'] is False
        return httpx.Response(200, json={'message': {'content': '{"ready":true,"reply":"추천"}'}, 'done_reason': 'stop'})
    def client(**kw):
        assert kw['follow_redirects'] is False
        return real_client(transport=httpx.MockTransport(handler), **kw)
    monkeypatch.setattr(ollama.httpx, 'AsyncClient', client)
    assert asyncio.run(ollama.chat_json('system', 'user')) == {'ready': True, 'reply': '추천'}


def test_chat_json_disabled_does_not_contact_ollama(monkeypatch):
    import pytest
    monkeypatch.setattr(get_settings(), 'ollama_connection_enabled', False)
    def fail(**kw):
        raise AssertionError('disabled connection must not make a request')
    monkeypatch.setattr(ollama.httpx, 'AsyncClient', fail)
    with pytest.raises(RuntimeError):
        asyncio.run(ollama.chat_json('system', 'user'))
