#!/usr/bin/env python3
"""Make a tiny authenticated Groq chat request without querying /models.

Reads GROQ_API_KEY only from the environment and never prints credentials.
TLS certificate verification is left enabled (urllib's default SSL context).
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

API_BASE = "https://api.groq.com/openai/v1"
MODEL = "openai/gpt-oss-120b"
TEST_PROMPT = "Reply exactly: Hello NyayaLens"
EXPECTED = "Hello NyayaLens"
APP_USER_AGENT = "NyayaLens/0.1 (legal text research prototype)"


def redact(text: str, key: str) -> str:
    """Remove keys/tokens from response text before it can be printed."""
    if key:
        text = text.replace(key, "<redacted>")
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1<redacted>", text)
    text = re.sub(r"\bgsk_[A-Za-z0-9_-]{8,}\b", "<redacted>", text)
    text = re.sub(r'(?i)("(?:api[_-]?key|token|authorization)"\s*:\s*")[^"]+', r"\1<redacted>", text)
    return text[:1600]


def run_chat_probe(key: str, timeout: int = 30) -> dict:
    """POST the exact connectivity prompt and return safe status/details."""
    url = API_BASE + "/chat/completions"
    payload = json.dumps({
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 20,
        "messages": [{"role": "user", "content": TEST_PROMPT}],
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": APP_USER_AGENT},
        method="POST",
    )
    try:
        # Do not pass an unverified SSL context: urllib uses certificate checks.
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status = getattr(response, "status", response.getcode())
            body = json.load(response)
            text = str(body.get("choices", [{}])[0].get("message", {}).get("content", "")).strip()
            return {
                "http_status": status,
                "ok": status == 200 and text == EXPECTED,
                "endpoint": url,
                "method": "POST",
                "model": MODEL,
                "authorization_scheme": "Bearer",
                "key_present": bool(key),
                "key_prefix_format_valid": key.startswith("gsk_"),
                "tls_verification": "enabled (urllib default)",
                "response": redact(text, key),
                "error_body": None,
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read(8192).decode("utf-8", errors="replace")
        try:
            raw = json.dumps(json.loads(raw), ensure_ascii=False)
        except (json.JSONDecodeError, TypeError):
            pass
        headers = exc.headers or {}
        return {
            "http_status": exc.code,
            "ok": False,
            "endpoint": url,
            "method": "POST",
            "model": MODEL,
            "authorization_scheme": "Bearer",
            "key_present": bool(key),
            "key_prefix_format_valid": key.startswith("gsk_"),
            "tls_verification": "enabled (urllib default)",
            "content_type": headers.get("Content-Type"),
            "request_id": headers.get("x-request-id") or headers.get("x-groq-request-id"),
            "error_body": redact(raw, key),
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "http_status": None,
            "ok": False,
            "endpoint": url,
            "method": "POST",
            "model": MODEL,
            "authorization_scheme": "Bearer",
            "key_present": bool(key),
            "key_prefix_format_valid": key.startswith("gsk_"),
            "tls_verification": "enabled (urllib default)",
            "error_body": None,
            "error": redact(str(getattr(exc, "reason", exc)), key),
        }


def main() -> int:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        print(json.dumps({"ok": False, "http_status": None,
                          "blocker": "GROQ_API_KEY is not set in this process environment."}))
        return 2
    result = run_chat_probe(key)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
