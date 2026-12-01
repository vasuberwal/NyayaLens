"""Candidate simplification helpers. Demo output is never represented as model inference."""
from __future__ import annotations

import json
import os
import re
import urllib.request

GROQ_API_BASE = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
APP_USER_AGENT = "NyayaLens/0.1 (legal text research prototype)"


DEMO_REWRITES = {
    "English": [
        (r"\bin the event that\b", "if"),
        (r"\bprior to\b", "before"),
        (r"\bsubsequent to\b", "after"),
        (r"\bshall not\b", "must not"),
        (r"\bshall\b", "must"),
        (r"\bis entitled to\b", "has the right to"),
    ],
    "Hindi": [
        (r"इस संबंध में", "इस बारे में"),
        (r"के संबंध में", "के बारे में"),
        (r"निम्नलिखित तालिका में", "नीचे दी गई तालिका में"),
    ],
}


def _language_check(text: str, language: str) -> dict:
    letters = [char for char in text if char.isalpha()]
    devanagari = sum("\u0900" <= char <= "\u097f" for char in letters)
    ratio = devanagari / max(1, len(letters))
    passed = ratio >= 0.35 if language == "Hindi" else ratio < 0.35
    return {"status": "PASS" if passed else "FAIL", "language": language,
            "devanagari_letter_ratio": round(ratio, 3), "heuristic_only": True}


def provider_settings() -> dict[str, str]:
    """Resolve provider settings without ever returning/logging a key to the UI."""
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


def provider_configured() -> bool:
    settings = provider_settings()
    if settings["provider"] == "groq":
        return bool(settings["api_key"] and settings["model"])
    return bool(settings["base_url"] and settings["model"])


def configured_model() -> str:
    return provider_settings()["model"]


def configured_provider() -> str:
    return provider_settings()["provider"]


def simplify_candidate(original: str, language: str, timeout: int = 60) -> dict:
    """Return a draft and explicit provenance, without storing or changing the input."""
    if language not in DEMO_REWRITES:
        raise ValueError("language must be English or Hindi")
    if provider_configured():
        settings = provider_settings()
        base = settings["base_url"].rstrip("/")
        model = settings["model"]
        api_key = settings["api_key"]
        if language == "Hindi":
            system = "आप हिंदी कानूनी पाठ के सरलीकरण का मसौदा तैयार करते हैं। मूल कानूनी अर्थ, पक्ष, अधिकार, दायित्व, अनुमति, निषेध, शर्त, अपवाद, तारीख, रकम, संख्या और कानूनी परिणाम न बदलें। केवल सरल हिंदी में मसौदा दें। असुरक्षित हो तो CANNOT_SIMPLIFY लिखें।"
            user = "इस हिंदी कानूनी अंश को सरल हिंदी में लिखें; सभी कानूनी प्रभाव ज्यों के त्यों रखें। केवल मसौदा दें।\n\n" + original
        else:
            system = "Draft a plain-language legal candidate in the same language. Preserve parties, rights, duties, permissions, prohibitions, negation, conditions, exceptions, dates, amounts, citations and legal effect. Add nothing. If unsafe, return CANNOT_SIMPLIFY. This is not legal advice."
            user = "Rewrite this English legal clause in simpler English without changing its legal effect. Return only the draft.\n\n" + original
        payload = json.dumps({
            "model": model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": APP_USER_AGENT}
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        req = urllib.request.Request(base + "/chat/completions", data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = json.load(response)
        candidate = str(body["choices"][0]["message"]["content"]).strip()
        if not candidate:
            raise RuntimeError("Configured provider returned empty output")
        declined = candidate == "CANNOT_SIMPLIFY"
        check = _language_check(original if declined else candidate, language)
        return {
            "simplified": original if declined else candidate,
            "mode": "hosted_model_language_mismatch" if check["status"] == "FAIL" else "hosted_model" if not declined else "provider_declined",
            "model": model,
            "provider": settings["provider"],
            "provenance": "machine_generated_hosted_llm_candidate" if not declined else "source_unchanged_provider_declined",
            "unchanged": declined,
            "language_check": check,
            "notice": ("Model candidate appears to use the wrong language/script; do not accept it without review." if check["status"] == "FAIL" else "Machine-generated candidate; requires human review and is not legal advice.") if not declined else "The configured model declined to simplify safely; the original is shown unchanged.",
        }

    candidate = original
    applied = []
    for pattern, replacement in DEMO_REWRITES[language]:
        candidate, count = re.subn(pattern, replacement, candidate, flags=re.IGNORECASE)
        if count:
            applied.append({"pattern": pattern, "count": count})
    if language == "English":
        candidate = re.sub(r"\s+", " ", candidate).strip()
    return {
        "simplified": candidate,
        "mode": "demo",
        "model": "rule-based phrase demo",
        "provenance": "rule_based_demo_candidate_not_model_inference",
        "unchanged": candidate == original,
        "applied_rules": applied,
        "language_check": _language_check(candidate, language),
        "notice": "DEMO MODE: limited phrase substitutions only; not model inference, not a legal simplification guarantee, and not legal validation. Review every change.",
    }
