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
LIST_MODELS_TIMEOUT = 1.0


async def _fetch_models() -> list[str]:
    async with httpx.AsyncClient(timeout=LIST_MODELS_TIMEOUT) as client:
        r = await client.get(f"{get_settings().ollama_base_url}/api/tags")
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]


async def list_models() -> list[str] | None:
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
    raise RuntimeError("이 배포본은 로컬 AI를 사용하지 않습니다.")
