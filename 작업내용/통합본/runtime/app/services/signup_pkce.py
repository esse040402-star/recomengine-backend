"""Email signup PKCE; the one-time verifier stays in a signed HttpOnly cookie."""
import base64
import hashlib
import hmac
import secrets

import httpx

from app import session_cookie
from app.auth import session_secret
from app.config import get_settings
from app.services.accounts import AccountError

COOKIE = 'recom_signup_pending'
COOKIE_PATH = '/api/account'
TTL = 3600


def new_verifier():
    return secrets.token_urlsafe(48)


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')


def _secret():
    return hmac.new(session_secret().encode(), b'recomengine-signup-pkce-v1', hashlib.sha256).hexdigest()


def seal(user, verifier):
    return session_cookie.sign({'uid': user['id'], 'email': user['email'], 'verifier': verifier}, _secret(), TTL)


def unseal(token):
    data = session_cookie.verify(token, _secret())
    if not data or not isinstance(data.get('verifier'), str) or not isinstance(data.get('email'), str):
        return None
    return data


async def _post(path, body):
    s = get_settings()
    if not s.supabase_anon_key:
        raise AccountError(503, '인증 서버가 설정되지 않았어요.')
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            res = await client.post(s.supabase_url.rstrip('/') + '/auth/v1/' + path,
                                    headers={'apikey': s.supabase_anon_key}, json=body)
        data = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AccountError(502, '인증 서버에 연결하지 못했어요.') from exc
    if not isinstance(data, dict):
        raise AccountError(502, '인증 서버 응답을 확인할 수 없어요.')
    if not res.is_success:
        code = str(data.get('error_code') or data.get('code') or '')
        msg = str(data.get('msg') or data.get('message') or '').lower()
        if res.status_code == 429:
            raise AccountError(429, '이메일 발송 또는 인증 요청 한도를 초과했어요. 잠시 후 다시 시도해 주세요.')
        if path == 'signup':
            if code in ('email_exists', 'user_already_exists') or 'already registered' in msg:
                raise AccountError(409, '이미 가입된 이메일이에요. 로그인해 주세요.')
            if code == 'email_address_invalid' or ('email address' in msg and 'invalid' in msg):
                raise AccountError(400, '이메일 주소를 다시 확인해 주세요.')
            if code == 'weak_password':
                raise AccountError(400, '비밀번호가 인증 서버의 보안 조건을 충족하지 않아요.')
            raise AccountError(502, '계정을 만들지 못했어요. 잠시 후 다시 시도해 주세요.')
        raise AccountError(400, '인증 코드가 만료되었거나 유효하지 않아요. 이메일 인증 후 직접 로그인해 주세요.')
    return data


def _user(raw):
    if not isinstance(raw, dict) or not raw.get('id') or not raw.get('email'):
        raise AccountError(502, '인증 사용자 정보를 확인할 수 없어요.')
    meta = raw.get('user_metadata') or {}
    email = str(raw['email']).lower()
    return {'id': str(raw['id']), 'email': email, 'name': meta.get('name') or email.split('@')[0]}


async def signup(name, email, password, verifier):
    data = await _post('signup', {'email': email, 'password': password, 'data': {'name': name},
                                  'code_challenge': challenge(verifier), 'code_challenge_method': 's256'})
    raw = data.get('user') or data
    if isinstance(raw, dict) and raw.get('identities') == []:
        raise AccountError(409, '이미 가입된 이메일이에요. 로그인해 주세요.')
    user = _user(raw)
    if user['email'] != email.lower():
        raise AccountError(502, '가입 계정 정보를 확인할 수 없어요.')
    return user, not bool(data.get('access_token'))


async def exchange(code, pending):
    data = await _post('token?grant_type=pkce', {'auth_code': code, 'code_verifier': pending['verifier']})
    raw = data.get('user') or {}
    user = _user(raw)
    if (not data.get('access_token') or not (raw.get('email_confirmed_at') or raw.get('confirmed_at'))
            or user['id'] != pending['uid'] or user['email'] != pending['email']):
        raise AccountError(403, '가입 요청과 인증 계정이 일치하지 않아요. 직접 로그인해 주세요.')
    return user
