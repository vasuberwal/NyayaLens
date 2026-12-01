import io
import json

from backend.app.simplifier import GROQ_API_BASE, GROQ_DEFAULT_MODEL, provider_configured, simplify_candidate
from ml.groq_connectivity_test import API_BASE, EXPECTED, MODEL, main as connectivity_main, run_chat_probe
from ml.groq_pilot import classify
from ml.provider_settings import resolve_provider


def test_groq_env_selects_fixed_endpoint_and_never_requires_legacy_api_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "account-selected-model")
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_API_KEY", raising=False)
    settings = resolve_provider()
    assert settings["provider"] == "groq"
    assert settings["base_url"] == GROQ_API_BASE
    assert settings["model"] == "account-selected-model"
    assert provider_configured()


def test_groq_model_defaults_to_the_playground_confirmed_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    settings = resolve_provider()
    assert settings["model"] == "openai/gpt-oss-120b" == GROQ_DEFAULT_MODEL
    assert provider_configured()


def test_groq_candidate_call_uses_bearer_env_key_without_logging_it(monkeypatch, capsys):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "account-selected-model")
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    seen = {}

    class Response(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *args): self.close()

    def fake_open(req, timeout):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return Response(json.dumps({"choices": [{"message": {"content": "The party must give notice."}}]}).encode())

    monkeypatch.setattr("backend.app.simplifier.urllib.request.urlopen", fake_open)
    out = simplify_candidate("The party shall give notice.", "English")
    assert seen["url"] == GROQ_API_BASE + "/chat/completions"
    assert seen["auth"] == "Bearer unit-test-secret"
    assert seen["body"]["model"] == "account-selected-model"
    assert out["provider"] == "groq"
    assert out["mode"] == "hosted_model"
    assert "unit-test-secret" not in capsys.readouterr().out


def test_groq_key_without_selected_model_does_not_activate_provider(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "")
    assert not provider_configured()


def test_connectivity_command_fails_safely_when_key_is_absent(monkeypatch, capsys):
    import sys
    monkeypatch.setattr(sys, "argv", ["groq_connectivity_test"])
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert connectivity_main() == 2
    text = capsys.readouterr().out
    assert "GROQ_API_KEY is not set" in text
    assert "unit-test-secret" not in text


def test_connectivity_posts_directly_to_configured_chat_model(monkeypatch, capsys):
    import sys
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setattr(sys, "argv", ["groq_connectivity_test"])
    seen = {}

    class Response(io.BytesIO):
        status = 200
        def getcode(self): return 200
        def __enter__(self): return self
        def __exit__(self, *args): self.close()

    def fake_open(req, timeout):
        seen["url"] = req.full_url
        seen["method"] = req.get_method()
        seen["auth"] = req.get_header("Authorization")
        seen["ua"] = req.get_header("User-agent")
        seen["payload"] = json.loads(req.data)
        return Response(json.dumps({"choices": [{"message": {"content": EXPECTED}}]}).encode())

    monkeypatch.setattr("ml.groq_connectivity_test.urllib.request.urlopen", fake_open)
    assert connectivity_main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["http_status"] == 200
    assert output["response"] == EXPECTED
    assert seen["url"] == API_BASE + "/chat/completions"
    assert seen["method"] == "POST"
    assert seen["auth"] == "Bearer unit-test-secret"
    assert seen["ua"] == "NyayaLens/0.1 (legal text research prototype)"
    assert seen["payload"]["model"] == MODEL
    assert seen["payload"]["messages"][0]["content"] == "Reply exactly: Hello NyayaLens"
    assert "/models" not in seen["url"]
    assert "unit-test-secret" not in json.dumps(output)


def test_http_error_body_is_reported_with_credentials_redacted(monkeypatch):
    import urllib.error
    secret = "gsk_unit_test_secret_123456"

    def forbidden(req, timeout):
        body = json.dumps({"error": {"message": f"Denied for token {secret}", "code": "permission_denied"}}).encode()
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {"Content-Type": "application/json", "x-request-id": "req-test"}, io.BytesIO(body))

    monkeypatch.setattr("ml.groq_connectivity_test.urllib.request.urlopen", forbidden)
    result = run_chat_probe(secret)
    text = json.dumps(result)
    assert result["http_status"] == 403
    assert result["authorization_scheme"] == "Bearer"
    assert result["request_id"] == "req-test"
    assert "permission_denied" in text
    assert secret not in text
    assert "<redacted>" in text
    assert result["tls_verification"] == "enabled (urllib default)"


def test_pilot_classification_keeps_surface_risks_for_human_review():
    status, checks = classify(
        "The tenant shall pay within 30 days except during a good-faith dispute.",
        "The tenant may pay within 60 days.", "English",
    )
    assert status == "NEEDS HUMAN REVIEW"
    assert checks["invariants"]["obligations"]["status"] == "DIFFERENCE_DETECTED"
    assert checks["dates_amounts_numbers"]["status"] == "DIFFERENCE_DETECTED"


def test_pilot_rejects_identical_or_wrong_language_outputs():
    assert classify("The party shall pay.", "The party shall pay.", "English")[0] == "FAIL"
    assert classify("यह पक्ष भुगतान करेगा।", "The party shall pay.", "Hindi")[0] == "FAIL"
