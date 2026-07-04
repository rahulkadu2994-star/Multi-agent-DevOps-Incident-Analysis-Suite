"""LLM service with mock fallback for 1-day MVP demo without API keys."""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import get_settings


def get_llm():
    settings = get_settings()
    if settings.llm_provider == "openai" and settings.openai_api_key:
        try:
            from langchain_openai import ChatOpenAI

            kwargs: dict = {
                "model": settings.openai_model,
                "api_key": settings.openai_api_key,
                "temperature": 0.2,
            }
            if settings.openai_api_base:
                kwargs["base_url"] = settings.openai_api_base
            return ChatOpenAI(**kwargs)
        except ImportError:
            return None
    if settings.llm_provider == "vertex" and settings.gcp_project_id:
        try:
            from langchain_google_vertexai import ChatVertexAI

            return ChatVertexAI(model_name=settings.vertex_model, project=settings.gcp_project_id, temperature=0.2)
        except ImportError:
            return None
    return None


def invoke_json_prompt(prompt: str, fallback: dict[str, Any]) -> dict[str, Any]:
    llm = get_llm()
    if llm is None:
        return fallback

    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    return fallback
