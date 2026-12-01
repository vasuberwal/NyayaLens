import csv
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from tools.human_review_dashboard import PAGE, read_records, save_review, summarize_records
from tools.normalize_human_verification_queue import normalize, REASON
from ml.automated_candidate_review import run as run_automated_review, compare


def copy_template(tmp_path):
    source = Path(__file__).resolve().parents[1] / "data/verification/human_verification_template.csv"
    target = tmp_path / "review.csv"
    with source.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        fields = list(reader.fieldnames or [])
    if "candidate_origin" not in fields:
        fields.append("candidate_origin")
    # Baseline tests must not depend on the live candidate queue, which now
    # correctly contains pre-existing database candidates for 32 records.
    for row in rows:
        row["simplified_candidate"] = ""
        row["machine_candidate_status"] = ""
        row["candidate_origin"] = ""
    with target.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    return target


def test_missing_candidate_cannot_be_reviewed_or_passed(tmp_path):
    path = copy_template(tmp_path)
    before = read_records(path)[0]
    with pytest.raises(ValueError, match="candidate not generated"):
        save_review(path, before["record_id"], "reviewer-1", "PASS", "Tried PASS")
    with pytest.raises(ValueError, match="record remains pending"):
        save_review(path, before["record_id"], "reviewer-1", "NEEDS HUMAN REVIEW", "Candidate absent.")
    after = read_records(path)[0]
    assert after["original_clause"] == before["original_clause"]
    assert after["original_sha256"] == before["original_sha256"]
    assert after["reviewer_decision"] == before["reviewer_decision"]
    assert after["verification_timestamp"] == before["verification_timestamp"]


def test_pass_requires_candidate_and_nonpass_requires_comment(tmp_path):
    path = copy_template(tmp_path)
    record_id = read_records(path)[0]["record_id"]
    with pytest.raises(ValueError, match="Comments are required"):
        save_review(path, record_id, "reviewer-1", "FAIL", "")
    rows = read_records(path)
    rows[0]["simplified_candidate"] = "Demonstration candidate only."
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    saved = save_review(path, record_id, "reviewer-1", "PASS", "Reviewed candidate.")
    assert saved["human_verification_status"] == "HUMAN_VERIFIED"
    assert saved["reviewer_id"] == "reviewer-1"
    assert saved["verification_timestamp"].endswith("+00:00")


def test_modified_original_hash_refuses_to_save(tmp_path):
    path = copy_template(tmp_path)
    rows = read_records(path)
    rows[0]["original_clause"] += "changed"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    with pytest.raises(ValueError, match="hash mismatch"):
        save_review(path, rows[0]["record_id"], "reviewer-1", "NEEDS HUMAN REVIEW", "Testing hash guard.")


def test_normalizer_sets_pending_reason_without_touching_originals_or_audit_fields(tmp_path):
    path = copy_template(tmp_path)
    before = read_records(path)
    prior_entries = sum(bool(row["reviewer_decision"]) for row in before)
    report = normalize(path)
    after = read_records(path)
    assert report["candidate_not_generated"] == 300
    assert report["existing_decision_entries_preserved_on_missing_candidates"] == prior_entries
    for old, new in zip(before, after):
        assert new["original_clause"] == old["original_clause"]
        assert new["original_sha256"] == old["original_sha256"]
        assert new["source_sha256_recorded"] == old["source_sha256_recorded"]
        assert new["source_sha256_rechecked"] == old["source_sha256_rechecked"]
        assert new["reviewer_decision"] == old["reviewer_decision"]
        assert new["reviewer_comments"] == old["reviewer_comments"]
        assert new["reviewer_id"] == old["reviewer_id"]
        assert new["verification_timestamp"] == old["verification_timestamp"]
        assert new["human_verification_status"] == "PENDING"
        assert new["verification_reason"] == REASON


def test_dashboard_counts_are_mutually_exclusive_for_missing_and_reviewed_candidates():
    summary = summarize_records([
        {"simplified_candidate": "", "reviewer_decision": "NEEDS HUMAN REVIEW"},
        {"simplified_candidate": "NOT_GENERATED", "reviewer_decision": ""},
        {"simplified_candidate": "Candidate text", "reviewer_decision": ""},
        {"simplified_candidate": "Candidate text", "reviewer_decision": "PASS", "human_verification_status": "HUMAN_VERIFIED", "reviewer_id": "reviewer-1", "verification_timestamp": "2026-11-30T00:00:00+00:00"},
    ])
    assert summary == {
        "total": 4,
        "candidate_not_generated": 2,
        "candidate_awaiting_human_review": 1,
        "human_reviewed": 1,
        "retained_decisions_on_missing_candidates": 1,
        "pass": 1,
        "fail": 0,
        "needs_human_review": 0,
    }


def test_decision_without_reviewer_or_timestamp_is_not_counted_as_human_verified():
    summary = summarize_records([{
        "simplified_candidate": "Candidate text",
        "reviewer_decision": "PASS",
        "reviewer_id": "",
        "verification_timestamp": "",
    }])
    assert summary["human_reviewed"] == 0
    assert summary["candidate_awaiting_human_review"] == 1
    assert summary["pass"] == 0


def test_human_review_dashboard_shows_automated_suggestion_and_prioritizes_missing_records():
    assert 'id="automatedReview"' in PAGE
    assert 'id="autoDecision"' in PAGE
    assert 'id="autoExplanation"' in PAGE
    assert 'option value="awaiting" selected' in PAGE
    assert "Source-boundary priority records appear first" in PAGE
    assert "not a human decision" in PAGE


def test_bulk_automated_review_marks_all_missing_candidates_without_touching_human_history(tmp_path):
    path = copy_template(tmp_path)
    before = read_records(path)
    output = tmp_path / "reports"
    report = run_automated_review(
        path,
        Path(__file__).resolve().parents[1] / "reports/source_boundary_review_39.json",
        output / "summary.json",
        output / "report.csv",
        output / "report.jsonl",
    )
    after = read_records(path)
    assert report["records_inspected"] == 300
    assert report["candidate_generation"]["candidate_not_generated"] == 300
    assert report["automated_suggestions"] == {"CANDIDATE NOT GENERATED": 300}
    assert report["human_verification"]["human_fields_modified"] is False
    assert report["human_verification"]["retained_decisions_on_missing_candidates"] == 70
    assert report["integrity"]["originals_modified"] == 0
    assert report["integrity"]["original_hashes_match"] == 300
    assert report["integrity"]["source_pdf_hashes_match"] == 300
    assert len(report["high_priority_source_boundary_records"]) == 38
    assert report["database"]["database_modified"] is False
    assert len((output / "report.jsonl").read_text(encoding="utf-8").splitlines()) == 300
    for old, new in zip(before, after):
        for key in ("original_clause", "original_sha256", "source_sha256_recorded", "source_sha256_rechecked"):
            assert new[key] == old[key]
        for key in ("human_verification_status", "reviewer_decision", "reviewer_comments", "reviewer_id", "verification_timestamp"):
            assert new[key] == old[key]
        assert new["automated_suggested_decision"] == "CANDIDATE NOT GENERATED"
        assert "cannot be compared" in new["automated_suggestion_explanation"]
    assert sum(r["automated_review_priority"] == "HIGH — SOURCE BOUNDARY REVIEW" for r in after) == 38


def test_surface_comparison_flags_legal_marker_changes_without_claiming_legal_validation():
    result = compare(
        "The tenant shall pay within 30 days, except during a good-faith dispute.",
        "The tenant may pay within 60 days.",
        "English",
    )
    assert result["invariants"]["obligations"]["status"] == "DIFFERENCE_DETECTED"
    assert result["invariants"]["permissions"]["status"] == "DIFFERENCE_DETECTED"
    assert result["invariants"]["exceptions"]["status"] == "DIFFERENCE_DETECTED"
    assert result["dates_amounts_numbers"]["status"] == "DIFFERENCE_DETECTED"
    assert result["meaning_preservation"] == "NOT_VALIDATED_BY_HEURISTICS"
