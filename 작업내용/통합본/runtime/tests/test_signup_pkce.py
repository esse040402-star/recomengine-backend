import os
os.environ['USE_MOCK_DB'] = 'true'
os.environ.setdefault('SESSION_SECRET', 'test-session-secret-1234567890')

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services import signup_pkce as pkce, accounts, throttle

USER = {'id': '6d322df6-1e25-4cf0-bfc1-cd56a1c7d921', 'email': 'pkce@example.com', 'name': 'QA'}
RAW = {'id': USER['id'], 'email': USER['email'], 'user_metadata': {'name': 'QA'}, 'identities': [{'id': 'identity'}]}


def test_pkce_challenge_is_rfc7636_and_pending_is_signed():
    verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'
    assert pkce.challenge(verifier) == 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
    token = pkce.seal(USER, verifier)
    assert pkce.unseal(token)['verifier'] == verifier
    assert pkce.unseal(token + 'x') is None
    assert pkce.unseal(None) is None


@pytest.mark.asyncio
async def test_signup_exchange_uses_challenge_and_verifies_returned_identity(monkeypatch):
    verifier = pkce.new_verifier()
    calls = []
    async def fake(path, body):
        calls.append((path, body))
        if path == 'signup': return RAW
        return {'access_token': 'fake-token', 'user': {**RAW, 'email_confirmed_at': '2026-12-03'}}
    monkeypatch.setattr(pkce, '_post', fake)
    assert await pkce.signup('QA', USER['email'], 'password123', verifier) == (USER, True)
    assert calls[0][1]['code_challenge'] == pkce.challenge(verifier)
    assert 'code_verifier' not in calls[0][1]
    pending = pkce.unseal(pkce.seal(USER, verifier))
    assert await pkce.exchange('code', pending) == USER
    assert calls[-1][1] == {'auth_code': 'code', 'code_verifier': verifier}
    with pytest.raises(accounts.AccountError) as e:
        await pkce.exchange('code', {**pending, 'uid': 'different'})
    assert e.value.status == 403


@pytest.mark.asyncio
async def test_unconfirmed_identity_and_duplicate_rejected(monkeypatch):
    async def fake(path, body):
        return {**RAW, 'identities': []} if path == 'signup' else {'access_token': 'fake', 'user': RAW}
    monkeypatch.setattr(pkce, '_post', fake)
    with pytest.raises(accounts.AccountError) as e:
        await pkce.signup('QA', USER['email'], 'password123', pkce.new_verifier())
    assert e.value.status == 409
    with pytest.raises(accounts.AccountError) as e:
        await pkce.exchange('code', pkce.unseal(pkce.seal(USER, pkce.new_verifier())))
    assert e.value.status == 403


def test_signup_callback_creates_real_app_session_only_after_exchange(monkeypatch):
    throttle._failures.clear()
    async def create(*args): return USER, True
    calls = []
    async def exchange(code, pending):
        calls.append(code)
        assert pending['uid'] == USER['id'] and pending['email'] == USER['email']
        if code == 'bad': raise accounts.AccountError(400, 'invalid')
        return USER
    monkeypatch.setattr(accounts, 'create_account', create)
    monkeypatch.setattr(pkce, 'exchange', exchange)
    with TestClient(app) as c:
        assert c.post('/api/account/confirm', json={'code': 'code'}).status_code == 400
        r = c.post('/api/account/signup', json={'name':'QA','email':USER['email'],'password':'password123'})
        assert r.status_code == 201 and r.json()['email_confirmation_required'] is True
        assert pkce.COOKIE in r.cookies and 'httponly' in r.headers['set-cookie'].lower()
        assert c.get('/api/account/session').json() == {'user':None}
        assert c.post('/api/account/confirm', json={'code':'bad'}).status_code == 400
        assert c.get('/api/account/session').json() == {'user':None}
        r = c.post('/api/account/confirm', json={'code':'valid'})
        assert r.status_code == 200 and r.json()['user'] == USER
        assert c.get('/api/account/session').json()['user'] == USER
        assert c.post('/api/account/confirm', json={'code':'valid'}).status_code == 400
        assert calls == ['bad','valid']
