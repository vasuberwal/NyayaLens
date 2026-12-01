"""Build a blank two-reviewer LMP sheet from the immutable 300-row review export."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/verification/human_verification_template.csv"
DEFAULT_SOURCES = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
DEFAULT_OUTPUT = ROOT / "data/templates/dual_reviewer_annotation_300.csv"


def build_template(source_csv: Path, output_csv: Path, summary_path: Path | None = None,
                   source_jsonl: Path = DEFAULT_SOURCES):
    with source_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        source_rows = list(csv.DictReader(handle))
    ids = [row.get("record_id", "").strip() for row in source_rows]
    if len(source_rows) != 300 or len(set(ids)) != 300 or any(not value for value in ids):
        raise ValueError("Expected exactly 300 unique source records with nonblank record_id values")
    languages = {language: sum(row.get("language") == language for row in source_rows)
                 for language in ("English", "Hindi")}
    if languages != {"English": 150, "Hindi": 150}:
        raise ValueError(f"Expected 150 English and 150 Hindi rows; found {languages}")
    source_records = [json.loads(line) for line in source_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    source_by_id = {row.get("record_id"): row for row in source_records}
    if len(source_by_id) != 300 or set(source_by_id) != set(ids):
        raise ValueError("Source JSONL and verification CSV must contain the same 300 unique record IDs")

    fields = [
        "source_record_id", "pair_id", "language", "document_title", "source_name",
        "source_url", "source_page", "provision_number", "source_document_id",
        "source_case_id", "source_record_group_id", "translation_of", "source_language_status",
        "legal_domain", "judgment_group_key", "group_level", "group_verification_status", "license", "license_status",
        "source_file", "source_document_sha256", "original_clause", "original_sha256",
        "source_extraction_status", "source_verification_status",
        "source_verification_reviewer_id", "source_verification_timestamp",
        "source_verification_comments", "simplified_clause", "candidate_status",
        "candidate_provenance", "reviewer_1_id", "reviewer_1_lmp_score_1_to_10",
        "reviewer_1_decision", "reviewer_1_critical_legal_meaning_errors",
        "reviewer_1_comment", "reviewer_1_timestamp", "reviewer_2_id",
        "reviewer_2_lmp_score_1_to_10", "reviewer_2_decision",
        "reviewer_2_critical_legal_meaning_errors", "reviewer_2_comment",
        "reviewer_2_timestamp", "adjudication_status", "adjudicator_id",
        "adjudicated_lmp_score_1_to_10", "adjudication_rationale", "adjudication_timestamp",
        "group_verification_reviewer_id", "group_verification_timestamp",
        "group_verification_comments",
    ]
    output_rows = []
    candidates = 0
    candidate_missing = 0
    pending_source = 0
    for row in source_rows:
        original = row.get("original_clause", "")
        source = source_by_id[row["record_id"]]
        digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
        if digest != row.get("original_sha256", "").strip().lower():
            raise ValueError(f"Original text hash mismatch for source record {row['record_id']}")
        if digest != source.get("original_sha256") or original != source.get("original"):
            raise ValueError(f"Staged source text/hash differs from verification record {row['record_id']}")
        if row.get("source_sha256_recorded") != row.get("source_sha256_rechecked"):
            raise ValueError(f"Source document hash mismatch for source record {row['record_id']}")
        if row.get("source_sha256_rechecked") != source.get("source_sha256"):
            raise ValueError(f"Source PDF hash differs from staged metadata for {row['record_id']}")
        candidate = (row.get("simplified_candidate") or "").strip()
        has_candidate = bool(candidate)
        candidates += int(has_candidate)
        candidate_missing += int(not has_candidate)
        source_status = row.get("source_extraction_status", "NEEDS HUMAN REVIEW")
        pending_source += int(source_status != "VERIFIED")
        output_rows.append({
            "source_record_id": row["record_id"],
            "pair_id": row.get("candidate_database_pair_id", ""),
            "language": row.get("language", ""),
            "document_title": row.get("document_title", ""),
            "source_name": row.get("source_name", ""),
            "source_url": row.get("source_url", ""),
            "source_page": row.get("source_page", ""),
            "provision_number": row.get("section_number", ""),
            "source_document_id": row.get("document_id", ""),
            "source_case_id": source.get("case_id", ""),
            "source_record_group_id": source.get("record_group_id", ""),
            "translation_of": source.get("translation_of") or "",
            "source_language_status": source.get("source_language_status", ""),
            "legal_domain": row.get("legal_domain", ""),
            "judgment_group_key": source.get("case_id", ""),
            "group_level": "judgment" if source.get("case_id") else "",
            "license": source.get("license", row.get("license", "")),
            "license_status": source.get("license_status", ""),
            "source_file": row.get("source_file", ""),
            "source_document_sha256": source.get("source_document_sha256") or row.get("source_sha256_rechecked", ""),
            "original_clause": original,
            "original_sha256": digest,
            "source_extraction_status": source_status,
            "source_verification_status": "PENDING",
            "group_verification_status": "PENDING",
            "source_verification_reviewer_id": "",
            "source_verification_timestamp": "",
            "source_verification_comments": "",
            "group_verification_reviewer_id": "",
            "group_verification_timestamp": "",
            "group_verification_comments": "",
            "simplified_clause": candidate,
            "candidate_status": "AVAILABLE_MACHINE_GENERATED_UNVERIFIED" if has_candidate else "CANDIDATE_NOT_GENERATED",
            "candidate_provenance": row.get("simplification_provenance", "") if has_candidate else "",
            "reviewer_1_id": "", "reviewer_1_lmp_score_1_to_10": "", "reviewer_1_decision": "",
            "reviewer_1_critical_legal_meaning_errors": "", "reviewer_1_comment": "",
            "reviewer_1_timestamp": "", "reviewer_2_id": "", "reviewer_2_lmp_score_1_to_10": "",
            "reviewer_2_decision": "", "reviewer_2_critical_legal_meaning_errors": "",
            "reviewer_2_comment": "", "reviewer_2_timestamp": "",
            "adjudication_status": "CANDIDATE_NOT_GENERATED" if not has_candidate else "PENDING_SOURCE_VERIFICATION",
            "adjudicator_id": "", "adjudicated_lmp_score_1_to_10": "",
            "adjudication_rationale": "", "adjudication_timestamp": "",
        })

    if output_csv.exists():
        with output_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            prior_rows = list(csv.DictReader(handle))
        if len(prior_rows) != len(output_rows):
            raise ValueError(f"Refusing to overwrite existing template with {len(prior_rows)} rows; expected {len(output_rows)}")
        by_id = {row.get("source_record_id", ""): row for row in output_rows}
        for prior in prior_rows:
            current = by_id.get(prior.get("source_record_id", ""))
            if not current:
                raise ValueError("Refusing to overwrite template with unrecognized source IDs")
            for field in ("original_clause", "original_sha256", "source_document_sha256", "simplified_clause", "candidate_provenance"):
                if prior.get(field, "") != current.get(field, ""):
                    raise ValueError(f"Refusing to overwrite changed {field} for source {prior['source_record_id']}; preserve the reviewed file and use a new output path")
            protected_fields = (
                "reviewer_1_id", "reviewer_1_lmp_score_1_to_10", "reviewer_1_decision",
                "reviewer_1_critical_legal_meaning_errors", "reviewer_1_comment", "reviewer_1_timestamp",
                "reviewer_2_id", "reviewer_2_lmp_score_1_to_10", "reviewer_2_decision",
                "reviewer_2_critical_legal_meaning_errors", "reviewer_2_comment", "reviewer_2_timestamp",
                "adjudicator_id", "adjudicated_lmp_score_1_to_10", "adjudication_rationale", "adjudication_timestamp",
                "source_verification_reviewer_id", "source_verification_timestamp", "source_verification_comments",
                "group_verification_reviewer_id", "group_verification_timestamp", "group_verification_comments",
            )
            if any((prior.get(field) or "").strip() for field in protected_fields):
                raise ValueError(f"Refusing to overwrite human review or verification fields for source {prior['source_record_id']}; choose a new output path")
            if prior.get("source_verification_status", "PENDING") != "PENDING" or prior.get("group_verification_status", "PENDING") != "PENDING":
                raise ValueError(f"Refusing to overwrite a verified source/group record {prior['source_record_id']}; choose a new output path")

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(output_rows)
    summary = {
        "template": str(output_csv), "records": len(output_rows), "languages": languages,
        "candidate_available": candidates, "candidate_not_generated": candidate_missing,
        "source_verification_pending": pending_source, "human_ratings_submitted": 0,
        "adjudicated_records": 0,
        "judgment_groups_from_source_metadata": len({row.get("case_id") for row in source_records if row.get("case_id")}),
        "judgments_with_both_languages": sum(
            1 for case_id in {row.get("case_id") for row in source_records if row.get("case_id")}
            if {row.get("language") for row in source_records if row.get("case_id") == case_id} == {"English", "Hindi"}
        ),
        "note": "Blank reviewer/adjudication fields are not human judgments. Source text and hashes were copied unchanged.",
    }
    if summary_path:
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary", type=Path, default=ROOT / "data/templates/dual_reviewer_annotation_300_summary.json")
    args = parser.parse_args()
    print(json.dumps(build_template(args.input, args.output, args.summary, args.sources), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
