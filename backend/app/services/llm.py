"""统一 LLM 客户端：OpenAI 兼容接口（DeepSeek / 通义千问），带超时与错误提示。"""

import json
import re

import httpx

from app.core.config import settings


def _endpoint() -> str:
    return settings.LLM_BASE_URL.rstrip("/") + "/chat/completions"


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.LLM_API_KEY}", "Content-Type": "application/json"}


def chat(messages: list[dict], temperature: float = 0.3, max_tokens: int = 1024) -> str:
    """非流式对话，返回文本内容。"""
    payload = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    with httpx.Client(timeout=60) as client:
        resp = client.post(_endpoint(), headers=_headers(), json=payload)
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"]


def chat_json(messages: list[dict], temperature: float = 0.1) -> dict:
    """调用 LLM 并要求返回 JSON，自动剥离 markdown 代码块包裹。"""
    text = chat(messages, temperature=temperature).strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        text = m.group(0)
    return json.loads(text)
