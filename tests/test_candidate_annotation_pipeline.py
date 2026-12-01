"""End-to-end candidate import/annotation tests use only the isolated test database."""
import csv
import hashlib
import io
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def headers(token):
    return {"Authorization": "Bearer " + token}


def test_source_inventory_and_annotation_readiness_counts_are_honest(client, tokens):
    response = client.get("/api/v1/research/status", headers=headers(tokens["researcher"]))
    assert response.status_code == 200
    result = response.json()
    assert result["staged_source_records"] == 300
    assert result["staged_by_language"] == {"English": 150, "Hindi": 150}
    assert result["staged_candidate_records"] == 0
    assert result["candidate_records"] == 32
    assert result["candidate_records_by_language"] == {"English": 24, "Hindi": 8}
    verification = result["verification"]
    assert verification["total"] == 300
    assert verification["pending"] == 300
    assert verification["candidate_not_generated"] == 268
    assert verification["candidate_awaiting_review"] == 32
    assert verification["reviewed"] == verification["pass"] == verification["fail"] == 0
    assert verification["needs_human_review"] == 0
    assert verification["retained_decisions_missing_candidate"] == 38
    assert verification["by_language"]["English"]["candidate_not_generated"] == 126
    assert verification["by_language"]["Hindi"]["candidate_not_generated"] == 142
    assert verification["by_language"]["English"]["candidate_awaiting_review"] == 24
    assert verification["by_language"]["Hindi"]["candidate_awaiting_review"] == 8


def test_candidate_template_is_source_locked_and_has_no_candidate_or_human_labels(client, tokens):
    response = client.get("/api/v1/dataset/candidate-template", headers=headers(tokens["researcher"]))
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    staged = [json.loads(line) for line in (ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == len(staged) == 300
    assert sum(row["language"] == "English" for row in rows) == 150
    assert sum(row["language"] == "Hindi" for row in rows) == 150
    for row, source in zip(rows, staged):
        assert row["record_id"] == source["record_id"]
        assert row["original"] == source["original"]
        assert hashlib.sha256(row["original"].encode("utf-8")).hexdigest() == row["original_sha256"] == source["original_sha256"]
        assert row["source_url"] == source["source_url"]
        assert row["simplified"] == ""
        assert row["generation_method"] == ""
        assert "human_score" not in row and "annotator_id" not in row


def test_annotator_is_denied_import_but_researcher_gets_template_validation(client, tokens):
    template = ROOT / "data/templates/candidate_pair_import_template.csv"
    before = client.get("/api/v1/pairs", headers=headers(tokens["researcher"])).json()["items"]
    file_data = {"file": (template.name, template.read_bytes(), "text/csv")}
    forbidden = client.post("/api/v1/dataset/import", headers=headers(tokens["annotator"]), files=file_data)
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "Insufficient role"
    allowed = client.post("/api/v1/dataset/import", headers=headers(tokens["researcher"]), files=file_data)
    assert allowed.status_code == 422
    assert "Invalid candidate row 1" in allowed.json()["detail"]
    assert "simplified candidate is required" in allowed.json()["detail"]
    after = client.get("/api/v1/pairs", headers=headers(tokens["researcher"])).json()["items"]
    assert len(after) == len(before)


def test_dataset_import_ui_displays_validation_near_file_picker(client):
    script = client.get("/site/app.js")
    assert script.status_code == 200
    assert 'id="importmsg" role="status" aria-live="polite"' in script.text
    assert "Checking ${f.name}" in script.text
    assert "Invalid candidate row" not in script.text  # API detail is surfaced dynamically, not hard-coded
    assert "No candidate rows were added." in script.text


def test_annotation_ui_distinguishes_empty_queue_from_missing_imports(client):
    script = client.get("/site/app.js")
    assert script.status_code == 200
    assert "No unrated candidate pairs remain for this account." in script.text
    assert "No candidate pairs have been imported yet." in script.text
    assert "Clear filters" in script.text
    assert "FILE CANDIDATES / IMPORTED PAIRS" in script.text
    assert "Annotation queue is empty because there are no imported original–candidate pairs." not in script.text


def test_source_locked_candidate_import_queue_and_annotation_persistence(client, tokens):
    source = json.loads((ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl").read_text(encoding="utf-8").splitlines()[0])
    # This deliberately labeled test fixture exercises persistence only; it is not a research candidate.
    row = {
        "record_id": "test-only-" + source["record_id"],
        "source_name": source["source_name"],
        "source_url": source["source_url"],
        "language": source["language"],
        "domain": "test-only",
        "group_key": "test-only-" + source["record_id"],
        "original": source["original"],
        "simplified": "TEST FIXTURE ONLY; not a legal simplification.",
        "generation_method": "test_fixture_no_research_use",
        "license": source["license"],
        "license_status": source["license_status"],
        "attribution": source["attribution"],
        "source_sha256": source["source_sha256"],
        "original_sha256": source["original_sha256"],
        "status": "candidate",
    }
    csv_buffer = io.StringIO()
    writer = csv.DictWriter(csv_buffer, fieldnames=row.keys())
    writer.writeheader(); writer.writerow(row)
    imported = client.post("/api/v1/dataset/import", headers=headers(tokens["researcher"]),
                           files={"file": ("candidate-test.csv", csv_buffer.getvalue().encode("utf-8"), "text/csv")})
    assert imported.status_code == 200, imported.text
    assert imported.json()["imported"] == 1
    pair_id = imported.json()["ids"][0]
    queue = client.get("/api/v1/annotations/queue", headers=headers(tokens["annotator"])).json()["items"]
    pair = next(item for item in queue if item["id"] == pair_id)
    source_document_id=pair["source_document_id"]
    assert pair["original"] == source["original"]
    assert pair["source_url"] == source["source_url"]
    assert pair["source_name"] == source["source_name"]
    assert pair["status"] == "candidate"
    assert pair["provenance"] == "machine_generated_unverified:test_fixture_no_research_use"

    annotation = {"pair_id": pair_id, "meaning_score": 2, "score_scale": "LMP_1_10", "readability_score": 3,
                  "legal_accuracy_score": 2, "rationale": "Automated persistence test fixture only.",
                  "critical_error": False, "critical_error_categories": [], "tags": [], "confidence": 3}
    saved = client.post("/api/v1/annotations", headers=headers(tokens["annotator"]), json=annotation)
    assert saved.status_code == 201
    refreshed = client.get("/api/v1/annotations/mine", headers=headers(tokens["annotator"])).json()
    persisted = next(item for item in refreshed if item["id"] == saved.json()["id"])
    assert persisted["pair_id"] == pair_id and persisted["meaning_score"] == 2
    # Re-importing the same batch row is idempotent and cannot replace a review.
    repeated = client.post("/api/v1/dataset/import", headers=headers(tokens["researcher"]),
                           files={"file": ("candidate-test-repeat.csv", csv_buffer.getvalue().encode("utf-8"), "text/csv")})
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["imported"] == 0 and repeated.json()["skipped_identical"] == 1
    pair_after = client.get("/api/v1/pairs/" + pair_id, headers=headers(tokens["researcher"])).json()
    mine_after = client.get("/api/v1/annotations/mine", headers=headers(tokens["annotator"])).json()
    assert pair_after["status"] == "human_annotated"
    assert pair_after["simplified"] == row["simplified"]
    assert len([item for item in mine_after if item["pair_id"] == pair_id]) == 1
    assert all(item["id"] != pair_id for item in client.get("/api/v1/annotations/queue", headers=headers(tokens["annotator"])).json()["items"])
    # Leave the shared test-session database unchanged for the other API tests.
    removed = client.delete("/api/v1/pairs/" + pair_id, headers=headers(tokens["admin"]))
    assert removed.status_code == 204
    if source_document_id:
        assert client.delete("/api/v1/documents/" + source_document_id, headers=headers(tokens["admin"])).status_code == 204


def test_english_and_hindi_imported_pairs_complete_independent_review_workflow(client, tokens):
    """Bilingual review persistence test; all records and ratings are isolated test fixtures."""
    staged = [json.loads(line) for line in (ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    sources = [next(row for row in staged if row["language"] == language) for language in ("English", "Hindi")]
    rows = []
    for source in sources:
        rows.append({
            "record_id": "test-only-bilingual-" + source["record_id"],
            "source_name": source["source_name"],
            "source_url": source["source_url"],
            "language": source["language"],
            "domain": "test-only",
            "group_key": "test-only-bilingual-" + source["record_id"],
            "original": source["original"],
            "simplified": "TEST FIXTURE ONLY; not a legal simplification.",
            "generation_method": "test_fixture_no_research_use",
            "license": source["license"],
            "license_status": source["license_status"],
            "attribution": source["attribution"],
            "source_sha256": source["source_sha256"],
            "original_sha256": source["original_sha256"],
            "status": "candidate",
        })
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys())
    writer.writeheader(); writer.writerows(rows)
    imported = client.post("/api/v1/dataset/import", headers=headers(tokens["researcher"]),
                           files={"file": ("bilingual-test-only.csv", out.getvalue().encode("utf-8"), "text/csv")})
    assert imported.status_code == 200, imported.text
    assert imported.json()["imported"] == 2
    pair_ids = imported.json()["ids"]
    source_doc_ids = set()
    try:
        queue = client.get("/api/v1/annotations/queue?limit=100", headers=headers(tokens["annotator"])).json()["items"]
        fixture_pairs = [item for item in queue if item["id"] in pair_ids]
        assert {item["language"] for item in fixture_pairs} == {"English", "Hindi"}
        assert len(fixture_pairs) == 2
        source_by_language = {source["language"]: source for source in sources}
        for pair in fixture_pairs:
            source = source_by_language[pair["language"]]
            assert pair["original"] == source["original"]
            assert hashlib.sha256(pair["original"].encode("utf-8")).hexdigest() == source["original_sha256"]
            assert pair["source_url"] == source["source_url"]
            assert pair["source_document_id"]
            assert pair["provenance"] == "machine_generated_unverified:test_fixture_no_research_use"
            source_doc_ids.add(pair["source_document_id"])
            saved = client.post("/api/v1/annotations", headers=headers(tokens["annotator"]), json={
                "pair_id": pair["id"], "meaning_score": 3, "score_scale": "LMP_1_10", "readability_score": 3,
                "legal_accuracy_score": 3, "rationale": "Automated test fixture only.",
                "confidence": 3, "critical_error": False, "critical_error_categories": [], "tags": [],
            })
            assert saved.status_code == 201, saved.text
            assert saved.json()["annotator_id"] == "ann1"
            assert saved.json()["created_at"]
        mine = client.get("/api/v1/annotations/mine", headers=headers(tokens["annotator"])).json()
        saved_for_pairs = [a for a in mine if a["pair_id"] in pair_ids]
        assert len(saved_for_pairs) == 2
        assert {a["pair_id"] for a in saved_for_pairs} == set(pair_ids)
        assert all(a["meaning_score"] == 3 for a in saved_for_pairs)
        remaining = client.get("/api/v1/annotations/queue?limit=100", headers=headers(tokens["annotator"])).json()["items"]
        assert not any(item["id"] in pair_ids for item in remaining)
        # A different annotator still sees the pairs, confirming per-reviewer queue eligibility.
        second_reviewer_queue = client.get("/api/v1/annotations/queue?limit=100", headers=headers(tokens["annotator2"])).json()["items"]
        assert {item["id"] for item in second_reviewer_queue if item["id"] in pair_ids} == set(pair_ids)
    finally:
        for pair_id in pair_ids:
            removed = client.delete("/api/v1/pairs/" + pair_id, headers=headers(tokens["admin"]))
            assert removed.status_code == 204
        for doc_id in source_doc_ids:
            removed = client.delete("/api/v1/documents/" + doc_id, headers=headers(tokens["admin"]))
            assert removed.status_code == 204


def test_candidate_import_rejects_blank_candidate_and_changed_original_hash(client, tokens):
    source = json.loads((ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl").read_text(encoding="utf-8").splitlines()[0])
    base = {"record_id":"test-validation", "source_name":source["source_name"], "source_url":source["source_url"],
            "language":source["language"], "domain":"test-only", "group_key":"test-validation", "original":source["original"],
            "simplified":"", "generation_method":"test_fixture", "license":source["license"],
            "license_status":source["license_status"], "attribution":source["attribution"], "original_sha256":source["original_sha256"]}
    def upload(row):
        out=io.StringIO();writer=csv.DictWriter(out,fieldnames=row.keys());writer.writeheader();writer.writerow(row)
        return client.post("/api/v1/dataset/import",headers=headers(tokens["researcher"]),files={"file":("invalid.csv",out.getvalue().encode(),"text/csv")})
    before = len(client.get("/api/v1/pairs",headers=headers(tokens["researcher"])).json()["items"])
    assert upload(base).status_code == 422
    changed={**base,"simplified":"TEST ONLY","original":"Changed source text"}
    assert upload(changed).status_code == 422
    assert len(client.get("/api/v1/pairs",headers=headers(tokens["researcher"])).json()["items"]) == before
