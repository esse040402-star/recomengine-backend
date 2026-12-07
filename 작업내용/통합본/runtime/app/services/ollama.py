import asyncio
import json
import re

import httpx

from app.config import get_settings

_sem: asyncio.Semaphore | None = None


def _semaphore() -> asyncio.Semaphore:
    """로컬 PC가 과부하되지 않도록 Ollama 동시 요청 수를 제한한다."""
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(max(1, get_settings().ollama_concurrency))
    return _sem


# 프론트는 /api/status 를 2.5초만 기다린다. 넘기면 feeds 까지 못 받아 스팀 실시간 기능이 꺼지므로 전체를 이 안에 끝낸다
LIST_MODELS_TIMEOUT = 1.8


def _connection():
    from urllib.parse import urlsplit
    s = get_settings()
    base = s.ollama_base_url.rstrip('/')
    parsed = urlsplit(base)
    local = parsed.hostname in ('localhost', '127.0.0.1', '::1')
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Ollama URL 형식 오류')
    if not local and (parsed.scheme != 'https' or not s.ollama_bearer_token):
        raise ValueError('원격 Ollama는 HTTPS와 Bearer 인증이 필요합니다.')
    headers = {'Authorization': f'Bearer {s.ollama_bearer_token}'} if s.ollama_bearer_token else {}
    return base, headers


async def _fetch_models() -> list[str]:
    base, headers = _connection()
    async with httpx.AsyncClient(timeout=LIST_MODELS_TIMEOUT, follow_redirects=False) as client:
        r = await client.get(f'{base}/api/tags', headers=headers)
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, dict) or not isinstance(payload.get('models'), list):
            raise ValueError('모델 목록 응답 형식 오류')
        return [m['name'] for m in payload['models'] if isinstance(m, dict) and isinstance(m.get('name'), str)]


async def list_models() -> list[str] | None:
    if not get_settings().ollama_connection_enabled:
        return None
    try:
        return await asyncio.wait_for(_fetch_models(), timeout=LIST_MODELS_TIMEOUT)
    except (httpx.HTTPError, ValueError, asyncio.TimeoutError):
        return None


def model_installed(configured: str, installed: list[str]) -> bool:
    """'llama3' 처럼 태그를 생략해도 'llama3:latest' 와 같은 모델로 본다."""
    return any(n == configured or (":" not in configured and n == f"{configured}:latest") for n in installed)


async def is_up() -> bool:
    return await list_models() is not None


async def model_ready() -> bool:
    models = await list_models()
    return models is not None and model_installed(get_settings().ollama_model, models)


def parse_json_object(text: str) -> dict:
    """모델이 JSON 앞뒤에 말을 붙이거나 코드펜스를 쳐도 첫 JSON 객체를 꺼낸다."""
    text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise ValueError("JSON 객체를 찾지 못했습니다.")
        data = json.loads(m.group(0))
    if not isinstance(data, dict):
        raise ValueError("JSON 객체가 아닙니다.")
    return data


async def chat_json(system: str, user: str, temperature: float = 0.4, max_tokens: int | None = None) -> dict:
    """Authenticated Ollama JSON response for the existing AI recommendation API."""
    s = get_settings()
    if not s.ollama_connection_enabled:
        raise RuntimeError("AI 연결이 비활성화되어 있습니다.")
    base, headers = _connection()
    async with asyncio.timeout(120), _semaphore():
        async with httpx.AsyncClient(timeout=httpx.Timeout(min(max(s.ollama_timeout, 5), 120), connect=10), follow_redirects=False) as client:
            res = await client.post(f'{base}/api/chat', headers=headers, json={
                'model': s.ollama_model, 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                'stream': False, 'format': 'json', 'think': False, 'keep_alive': s.ollama_keep_alive,
                'options': {'temperature': temperature, 'num_predict': max_tokens or 700, 'num_ctx': max(4096, min(s.ollama_survey_num_ctx, 16384))},
            })
            res.raise_for_status()
            payload = res.json()
            if payload.get('done_reason') == 'length':
                raise ValueError('AI 출력 토큰 한도 초과')
            return parse_json_object(payload['message']['content'])


async def survey_chat_json(system: str, user: str, max_tokens: int = 2800, schema: dict | None = None) -> dict:
    """심층 설문만 인증된 Ollama 프록시에 연결한다. 일반 채팅 기능은 활성화하지 않는다."""
    s = get_settings()
    if not s.ollama_survey_enabled:
        raise RuntimeError("심층 설문 AI가 비활성화되어 있습니다.")
    return await _survey_request(system,user,max_tokens,schema)


async def probe_chat_json(system: str, user: str, max_tokens: int = 2800, schema: dict | None = None) -> dict:
    if not get_settings().ollama_smoke_test:
        raise RuntimeError('진단 모드가 비활성화되어 있습니다.')
    return await _survey_request(system,user,max_tokens,schema)


async def _survey_request(system: str, user: str, max_tokens: int, schema: dict | None = None) -> dict:
    s = get_settings()
    base, headers = _connection()
    async with _semaphore():
        async with httpx.AsyncClient(timeout=httpx.Timeout(min(max(s.ollama_timeout, 5), 120), connect=10), follow_redirects=False) as client:
            res = await client.post(f'{base}/api/chat', headers=headers, json={
                'model': s.ollama_model, 'stream': False, 'format': schema or 'json', 'keep_alive': s.ollama_keep_alive,
                'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                'think': False,
                'options': {'temperature': 0.25, 'num_predict': max_tokens, 'num_ctx': max(4096,min(s.ollama_survey_num_ctx,16384))},
            })
            res.raise_for_status()
            payload = res.json()
            if payload.get('done_reason') == 'length':
                raise ValueError('AI 출력 토큰 한도 초과')
            return parse_json_object(payload['message']['content'])


async def conversation(messages):
    s = get_settings()
    if not s.ollama_connection_enabled:
        raise RuntimeError("AI 연결이 비활성화되어 있습니다.")
    base, headers = _connection()
    async with asyncio.timeout(120), _semaphore():
        async with httpx.AsyncClient(timeout=120) as client:
            res = await client.post(f'{base}/api/chat', headers=headers, json={
                'model': s.ollama_model, 'messages': messages, 'stream': False,
                'keep_alive': s.ollama_keep_alive,
            })
            res.raise_for_status()
            content = res.json()['message']['content']
            if not isinstance(content, str) or not content.strip():
                raise ValueError('빈 응답')
            return content.strip()
