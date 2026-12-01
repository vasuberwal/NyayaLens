import csv
import hashlib
import json

from sqlalchemy import select, func

from backend.app import main
from backend.app.models import Annotation, SentencePair


def test_groq_batch_generates_one_pending_candidate_and_is_idempotent(client, tokens, tmp_path, monkeypatch):
    original = "The tenant shall pay rent within 30 days, unless the parties agree otherwise."
    record_id = "groq-batch-isolated-en-1"
    source_file = tmp_path / "source.pdf"
    source_file.write_bytes(b"%PDF-nyayalens-test-source")
    source_hash = hashlib.sha256(source_file.read_bytes()).hexdigest()
    original_hash = hashlib.sha256(original.encode("utf-8")).hexdigest()

    seed = {
        "record_id": record_id,
        "document_id": "doc-en-1",
        "document_title": "Test judgment",
        "source_name": "Test source",
        "source_url": "https://example.test/source.pdf",
        "source_file": str(source_file),
        "source_sha256": source_hash,
        "language": "English",
        "license": "CC BY 4.0",
        "license_status": "reviewed_approved",
        "attribution": "Test attribution",
        "license_evidence_url": "https://example.test/license",
        "source_language_status": "English judgment text",
        "translation_of": None,
        "original": original,
        "original_sha256": original_hash,
        "candidate_simplification": None,
        "legal_domain": None,
    }
    # The endpoint requires the known complete 300-record inventory. The other
    # records already contain candidate sentinels and therefore are never queued.
    staged = [seed]
    for n in range(2, 301):
        staged.append({**seed, "record_id": f"already-has-candidate-{n}",
                       "candidate_simplification": "existing candidate", "original": f"Source {n}",
                       "original_sha256": hashlib.sha256(f"Source {n}".encode()).hexdigest()})
    staged_path = tmp_path / "sources.jsonl"
    staged_path.write_text("\n".join(json.dumps(row) for row in staged), encoding="utf-8")

    csv_path = tmp_path / "verification.csv"
    fieldnames = ["record_id", "language", "original_clause", "original_sha256",
                  "simplified_candidate", "machine_candidate_status", "simplification_provenance",
                  "human_verification_status", "reviewer_decision", "reviewer_comments",
                  "reviewer_id", "verification_timestamp"]
    rows = []
    for row in staged:
        rows.append({"record_id": row["record_id"], "language": row["language"],
                     "original_clause": row["original"], "original_sha256": row["original_sha256"],
                     "simplified_candidate": row.get("candidate_simplification") or "",
                     "machine_candidate_status": "NOT_GENERATED" if row is seed else "EXISTING",
                     "simplification_provenance": "", "human_verification_status": "PENDING",
                     "reviewer_decision": "", "reviewer_comments": "", "reviewer_id": "",
                     "verification_timestamp": ""})
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    monkeypatch.setattr(main, "_STAGED_SOURCES", staged_path)
    monkeypatch.setattr(main, "_VERIFICATION_CSV", csv_path)
    monkeypatch.setattr(main, "_GENERATION_PROGRESS", tmp_path / "progress.json")
    monkeypatch.setattr(main, "_GENERATION_FAILURES", tmp_path / "failures.jsonl")
    monkeypatch.setattr(main, "provider_configured", lambda: True)
    monkeypatch.setattr(main, "configured_provider", lambda: "groq")
    monkeypatch.setattr(main, "configured_model", lambda: "test-groq-model")
    monkeypatch.setattr(main, "simplify_candidate", lambda text, language: {
        "simplified": "The tenant must pay rent within 30 days, unless both parties agree otherwise.",
        "mode": "hosted_model", "provider": "groq", "model": "test-groq-model",
        "language_check": {"status": "PASS", "language": language}})

    before_pairs = client.get("/api/v1/pairs?limit=200", headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()
    before_annotations = client.get("/api/v1/annotations/progress", headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()["annotation_submissions"]
    assert client.post("/api/v1/research/candidates/generate", json={"batch_size": 1},
                       headers={"Authorization": f"Bearer {tokens['annotator']}"}).status_code == 403

    generated = client.post("/api/v1/research/candidates/generate", json={"batch_size": 1},
                            headers={"Authorization": f"Bearer {tokens['researcher']}"})
    assert generated.status_code == 200, generated.text
    result = generated.json()
    assert result["processed"] == 1
    assert result["results"][0]["status"] == "generated_pending_human_review"

    pair = client.get("/api/v1/pairs?limit=200", headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()
    created = [p for p in pair["items"] if p["group_key"] == record_id]
    assert len(created) == 1
    assert created[0]["original"] == original
    assert created[0]["provenance"] == "machine_generated_unverified:groq:test-groq-model"
    assert created[0]["status"] == "llm_assisted_candidate"
    assert hashlib.sha256(created[0]["original"].encode()).hexdigest() == original_hash
    assert client.get("/api/v1/annotations/progress", headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()["annotation_submissions"] == before_annotations

    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        updated = next(row for row in csv.DictReader(handle) if row["record_id"] == record_id)
    assert updated["simplified_candidate"].startswith("The tenant must pay")
    assert updated["human_verification_status"] == "PENDING"
    assert updated["reviewer_decision"] == updated["reviewer_comments"] == updated["reviewer_id"] == updated["verification_timestamp"] == ""

    again = client.post("/api/v1/research/candidates/generate", json={"batch_size": 1},
                        headers={"Authorization": f"Bearer {tokens['researcher']}"})
    assert again.status_code == 200
    assert again.json()["processed"] == 0
    pair_ids = client.get("/api/v1/pairs?limit=200", headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()
    assert sum(p["group_key"] == record_id for p in pair_ids["items"]) == 1


def test_batch_endpoint_refuses_demo_when_groq_is_unavailable(client, tokens, monkeypatch):
    monkeypatch.setattr(main, "provider_configured", lambda: False)
    before = client.get("/api/v1/annotations/progress",
                        headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()["pairs_collected"]
    response = client.post("/api/v1/research/candidates/generate", json={"batch_size": 1},
                           headers={"Authorization": f"Bearer {tokens['researcher']}"})
    assert response.status_code == 503
    assert "no fallback generation" in response.json()["detail"]
    after = client.get("/api/v1/annotations/progress",
                       headers={"Authorization": f"Bearer {tokens['researcher']}"}).json()["pairs_collected"]
    assert after == before
