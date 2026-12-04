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
