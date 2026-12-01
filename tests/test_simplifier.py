import hashlib
import json
from pathlib import Path

from backend.app.simplifier import simplify_candidate


ROOT = Path(__file__).resolve().parents[1]


def test_demo_simplifier_is_labeled_and_never_claims_model_inference(monkeypatch):
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    monkeypatch.setattr("backend.app.simplifier.urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network must not be called")))
    en = simplify_candidate("A party shall file prior to the deadline.", "English")
    hi = simplify_candidate("इस संबंध में धारा 5 लागू है।", "Hindi")
    assert en["mode"] == hi["mode"] == "demo"
    assert en["simplified"] == "A party must file before the deadline."
    assert hi["simplified"] == "इस बारे में धारा 5 लागू है।"
    assert en["provenance"] == "rule_based_demo_candidate_not_model_inference"
    assert "not model inference" in en["notice"]
    assert en["language_check"]["status"] == hi["language_check"]["status"] == "PASS"


def test_no_demo_rule_returns_original_unchanged():
    source = "इस वाक्य के लिए कोई demo replacement उपलब्ध नहीं है।"
    out = simplify_candidate(source, "Hindi")
    assert out["simplified"] == source
    assert out["unchanged"] is True


def test_configured_provider_path_uses_mock_and_marks_machine_candidate(monkeypatch):
    import io

    monkeypatch.setenv("NYAYALENS_LLM_BASE_URL", "https://provider.invalid/v1")
    monkeypatch.setenv("NYAYALENS_LLM_MODEL", "test-model")
    monkeypatch.setenv("NYAYALENS_LLM_API_KEY", "test-only-secret")
    seen = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.close()

    def fake_open(req, timeout):
        seen["url"] = req.full_url
        seen["authorization"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return Response(json.dumps({"choices": [{"message": {"content": "The tenant must pay."}}]}).encode())

    monkeypatch.setattr("backend.app.simplifier.urllib.request.urlopen", fake_open)
    original = "Tenant shall pay."
    out = simplify_candidate(original, "English")
    assert out["mode"] == "hosted_model"
    assert out["simplified"] == "The tenant must pay."
    assert out["provenance"] == "machine_generated_hosted_llm_candidate"
    assert out["language_check"]["status"] == "PASS"
    assert seen["url"] == "https://provider.invalid/v1/chat/completions"
    assert seen["authorization"] == "Bearer test-only-secret"
    assert original == "Tenant shall pay."


def test_ten_prior_examples_are_real_unchanged_hash_checked_bilingual_inputs(client, tokens, monkeypatch):
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    headers = {"Authorization": "Bearer " + tokens["annotator"]}
    rows = client.get("/api/v1/demo-examples", headers=headers).json()
    assert len(rows) == 10
    assert sum(row["language"] == "English" for row in rows) == 5
    assert sum(row["language"] == "Hindi" for row in rows) == 5
    for row in rows:
        assert hashlib.sha256(row["original"].encode()).hexdigest() == row["original_sha256"]
        assert row["provenance"] == "historical_machine_generated_pilot_candidate"
        assert row["candidate_model"]
    headers = {"Authorization": "Bearer " + tokens["researcher"]}
    for row in rows:
        draft = client.post("/api/v1/simplify", headers=headers,
                            json={"original": row["original"], "language": row["language"]})
        assert draft.status_code == 200
        body = draft.json()
        assert body["original"] == row["original"]
        assert body["mode"] == "demo"
        result = client.post("/api/v1/analyze", headers=headers, json={
            "original": row["original"], "simplified": body["simplified"], "language": row["language"]})
        assert result.status_code == 200
        assert result.json()["evaluation_status"] in {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}


def test_dashboard_research_counts_are_separate_from_database(client, tokens):
    headers = {"Authorization": "Bearer " + tokens["researcher"]}
    status = client.get("/api/v1/research/status", headers=headers).json()
    assert status["staged_source_records"] == 300
    assert status["staged_by_language"] == {"English": 150, "Hindi": 150}
    assert status["staged_human_review_pending"] == 300
    # Pre-existing database candidates are mirrored into the verification CSV;
    # they count as candidates while remaining distinct from reviewed outcomes.
    assert status["candidate_records"] == 32
    assert status["database_imported"] is (status["database_pairs"] > 0)


def test_protected_simplifier_and_status_endpoints(client, tokens):
    assert client.get("/api/v1/simplifier/status").status_code == 401
    headers = {"Authorization": "Bearer " + tokens["annotator"]}
    status = client.get("/api/v1/simplifier/status", headers=headers).json()
    assert status["mode"] in {"demo", "hosted_model_configured"}
    out = client.post("/api/v1/simplify", headers=headers, json={"original": "A party shall pay.", "language": "English"})
    assert out.status_code == 200
    body = out.json()
    assert body["original"] == "A party shall pay."
    assert body["simplified"]
    assert body["mode"] in {"demo", "hosted_model", "provider_declined"}
    assert client.post("/api/v1/simplify", headers=headers, json={"original": "", "language": "Hindi"}).status_code == 422


def test_fresh_candidate_api_uses_current_english_and_hindi_originals(client, tokens, monkeypatch):
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    headers = {"Authorization": "Bearer " + tokens["researcher"]}
    examples = [
        ("English", "The tenant shall file prior to the 30-day deadline unless an invoice is disputed in good faith.",
         "The tenant must file before the 30-day deadline unless an invoice is disputed in good faith."),
        ("Hindi", "इस संबंध में किरायेदार को 30 दिनों के भीतर भुगतान करना होगा।",
         "इस बारे में किरायेदार को 30 दिनों के भीतर भुगतान करना होगा।"),
    ]
    for language, original, expected in examples:
        response = client.post("/api/v1/simplify", headers=headers,
                               json={"original": original, "language": language})
        assert response.status_code == 200
        result = response.json()
        assert result["original"] == original  # exact source echo, not normalized or rewritten
        assert result["simplified"] == expected
        assert result["mode"] == "demo"
        assert result["provenance"] == "rule_based_demo_candidate_not_model_inference"
        assert result["language_check"]["status"] == "PASS"
        assert "not model inference" in result["notice"]
        analysis = client.post("/api/v1/analyze", headers=headers, json={
            "original": original, "simplified": result["simplified"], "language": language,
        })
        assert analysis.status_code == 200
        assert analysis.json()["evaluation_status"] in {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}


def test_simplifier_provider_failure_is_a_clear_api_error(client, tokens, monkeypatch):
    monkeypatch.setenv("NYAYALENS_LLM_BASE_URL", "https://provider.invalid/v1")
    monkeypatch.setenv("NYAYALENS_LLM_MODEL", "test-model")
    monkeypatch.setattr("backend.app.simplifier.urllib.request.urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("provider unavailable")))
    response = client.post("/api/v1/simplify", headers={"Authorization": "Bearer " + tokens["researcher"]},
                           json={"original": "A party shall pay.", "language": "English"})
    assert response.status_code == 502
    assert "Simplification provider failed" in response.json()["detail"]
    assert "provider unavailable" in response.json()["detail"]


def test_frontend_fresh_generation_replaces_history_and_shows_review_status(client):
    home = client.get("/")
    script = client.get("/site/app.js")
    assert home.status_code == 200 and "20261201-lmp-score-scale" in home.text
    assert script.status_code == 200
    assert "Generate fresh candidate" in script.text
    assert "The previous candidate was cleared" in script.text
    assert "FRESH DEMO CANDIDATE — RULE-BASED, NOT MODEL INFERENCE" in script.text
    assert "PENDING HUMAN REVIEW" in script.text
    assert "api('/api/v1/analyze'" in script.text
