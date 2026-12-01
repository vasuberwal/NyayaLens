import csv
import hashlib
import json
import pytest

from ml.create_dual_reviewer_annotation_template import DEFAULT_INPUT, DEFAULT_SOURCES, build_template
from ml.export_adjudicated_gold import export_gold


def _read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def test_template_contains_300_immutable_bilingual_rows_with_blank_human_fields(tmp_path):
    output = tmp_path / "annotation.csv"
    summary = build_template(DEFAULT_INPUT, output, tmp_path / "summary.json", DEFAULT_SOURCES)
    rows = _read(output)
    assert summary["records"] == 300
    assert summary["languages"] == {"English": 150, "Hindi": 150}
    assert summary["candidate_available"] == 32
    assert summary["candidate_not_generated"] == 268
    assert summary["human_ratings_submitted"] == summary["adjudicated_records"] == 0
    assert all(row["source_verification_status"] == "PENDING" for row in rows)
    assert all(row[field] == "" for row in rows for field in (
        "reviewer_1_id", "reviewer_1_lmp_score_1_to_10", "reviewer_1_timestamp",
        "reviewer_2_id", "reviewer_2_lmp_score_1_to_10", "reviewer_2_timestamp",
        "adjudicator_id", "adjudicated_lmp_score_1_to_10", "adjudication_timestamp",
    ))
    for row in rows:
        assert hashlib.sha256(row["original_clause"].encode("utf-8")).hexdigest() == row["original_sha256"]
    missing = next(row for row in rows if not row["simplified_clause"])
    assert missing["candidate_status"] == "CANDIDATE_NOT_GENERATED"
    assert missing["adjudication_status"] == "CANDIDATE_NOT_GENERATED"


def test_gold_export_accepts_only_complete_human_adjudicated_rows(tmp_path):
    template = tmp_path / "annotation.csv"
    build_template(DEFAULT_INPUT, template, source_jsonl=DEFAULT_SOURCES)
    rows = _read(template)
    row = rows[0]
    row.update({
        "pair_id": "test-pair-1",
        "language": "English",
        "legal_domain": "contracts",
        "judgment_group_key": "verified-judgment-test",
        "group_level": "judgment",
        "group_verification_status": "VERIFIED",
        "group_verification_reviewer_id": "group-reviewer-test",
        "group_verification_timestamp": "2026-01-01T00:00:00+00:00",
        "source_verification_status": "VERIFIED",
        "source_verification_reviewer_id": "source-reviewer-test",
        "source_verification_timestamp": "2026-01-01T00:01:00+00:00",
        "source_extraction_status": "VERIFIED",
        "license_status": "reviewed_approved",
        "source_document_sha256": "a" * 64,
        "source_document_id": "source-doc-test",
        "license": "CC BY 4.0",
        "simplified_clause": "A party must give notice within 30 days.",
        "candidate_status": "AVAILABLE_MACHINE_GENERATED_UNVERIFIED",
        "candidate_provenance": "machine_generated_test_fixture_only",
        "reviewer_1_id": "reviewer-one-test",
        "reviewer_1_lmp_score_1_to_10": "8",
        "reviewer_1_decision": "PASS",
        "reviewer_1_timestamp": "2026-01-01T00:02:00+00:00",
        "reviewer_2_id": "reviewer-two-test",
        "reviewer_2_lmp_score_1_to_10": "7",
        "reviewer_2_decision": "NEEDS HUMAN REVIEW",
        "reviewer_2_timestamp": "2026-01-01T00:03:00+00:00",
        "adjudication_status": "ADJUDICATED",
        "adjudicator_id": "adjudicator-test",
        "adjudicated_lmp_score_1_to_10": "8",
        "adjudication_rationale": "Reviewed both independent ratings.",
        "adjudication_timestamp": "2026-01-01T00:04:00+00:00",
    })
    with template.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    result_path = tmp_path / "gold.jsonl"
    summary = export_gold(template, result_path, tmp_path / "summary.json")
    assert summary["eligible_adjudicated_gold"] == 1
    assert summary["excluded_records"] == 299
    gold = json.loads(result_path.read_text(encoding="utf-8").splitlines()[0])
    assert gold["gold_label_source"] == "human_adjudication"
    assert gold["gold_score_scale"] == "1-10"
    assert gold["reviewer_1_id"] != gold["reviewer_2_id"]
    assert gold["adjudicator_id"] not in {gold["reviewer_1_id"], gold["reviewer_2_id"]}


def test_template_refuses_to_overwrite_human_work(tmp_path):
    output = tmp_path / "annotation.csv"
    build_template(DEFAULT_INPUT, output, source_jsonl=DEFAULT_SOURCES)
    rows = _read(output)
    rows[0]["reviewer_1_id"] = "actual-reviewer-placeholder-in-test-only"
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Refusing to overwrite human review"):
        build_template(DEFAULT_INPUT, output, source_jsonl=DEFAULT_SOURCES)
