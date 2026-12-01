"""Environment-only LLM settings. Secret values must never be serialized or logged."""
from __future__ import annotations

import os

GROQ_API_BASE = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"


def resolve_provider() -> dict[str, str]:
    """Prefer Groq when its explicit key is present; otherwise retain legacy config."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        return {
            "provider": "groq",
            "base_url": GROQ_API_BASE,
            "model": os.getenv("GROQ_MODEL", GROQ_DEFAULT_MODEL).strip(),
            "api_key": groq_key,
        }
    return {
        "provider": "openai_compatible",
        "base_url": os.getenv("NYAYALENS_LLM_BASE_URL", "").strip().rstrip("/"),
        "model": os.getenv("NYAYALENS_LLM_MODEL", "").strip(),
        "api_key": os.getenv("NYAYALENS_LLM_API_KEY", "").strip(),
    }
