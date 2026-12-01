"""Validate two independent ratings and adjudications before XLM-R gold export."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import unicodedata
from datetime import datetime
from pathlib import Path

from .data import read_gold

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/templates/dual_reviewer_annotation_300.csv"
DEFAULT_OUTPUT = ROOT / "data/exports/adjudicated_gold.jsonl"
DECISIONS = {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}


def _timestamp_ok(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except (ValueError, TypeError):
        return False


def _integer(value: str, low: int, high: int) -> bool:
    try:
        number = int(value)
        return str(number) == value.strip() and low <= number <= high
    except (ValueError, TypeError):
        return False


def _rejection(row: dict) -> str | None:
    if not row.get("pair_id", "").strip():
        return "missing_database_pair_id"
    if not row.get("simplified_clause", "").strip():
        return "candidate_not_generated"
    if row.get("source_verification_status") != "VERIFIED":
        return "source_not_human_verified"
    if not row.get("source_verification_reviewer_id", "").strip() or not _timestamp_ok(row.get("source_verification_timestamp", "")):
        return "source_verification_attribution_or_timestamp_missing"
    if row.get("group_verification_status") != "VERIFIED":
        return "judgment_group_not_verified"
    if not row.get("group_verification_reviewer_id", "").strip() or not _timestamp_ok(row.get("group_verification_timestamp", "")):
        return "group_verification_attribution_or_timestamp_missing"
    if row.get("license_status") != "reviewed_approved":
        return "source_license_not_approved"
    if row.get("source_extraction_status") != "VERIFIED":
        return "source_extraction_not_verified"
    if not row.get("legal_domain", "").strip():
        return "legal_domain_missing"
    if row.get("language") not in {"English", "Hindi"}:
        return "language_missing_or_invalid"
    if not row.get("judgment_group_key", "").strip() or row.get("group_level") not in {"judgment", "document"}:
        return "judgment_document_group_missing"
    original = row.get("original_clause", "")
    if not original.strip() or hashlib.sha256(original.encode("utf-8")).hexdigest() != row.get("original_sha256", "").strip().lower():
        return "original_text_hash_mismatch"
    source_hash = row.get("source_document_sha256", "").strip()
    if len(source_hash) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in source_hash):
        return "source_document_hash_missing_or_invalid"
    if not row.get("source_url", "").strip() or not row.get("source_document_id", "").strip() or not row.get("license", "").strip():
        return "source_provenance_incomplete"
    if not row.get("candidate_provenance", "").strip():
        return "candidate_provenance_missing"
    reviewers = [row.get("reviewer_1_id", "").strip(), row.get("reviewer_2_id", "").strip()]
    if not all(reviewers) or reviewers[0] == reviewers[1]:
        return "two_distinct_reviewer_ids_required"
    if not _integer(row.get("reviewer_1_lmp_score_1_to_10", ""), 1, 10) or not _integer(row.get("reviewer_2_lmp_score_1_to_10", ""), 1, 10):
        return "both_independent_lmp_scores_1_to_10_required"
    for number in (1, 2):
        if row.get(f"reviewer_{number}_decision") not in DECISIONS:
            return f"reviewer_{number}_decision_missing_or_invalid"
        if not _timestamp_ok(row.get(f"reviewer_{number}_timestamp", "")):
            return f"reviewer_{number}_timestamp_invalid"
    if row.get("adjudication_status") != "ADJUDICATED":
        return "not_adjudicated"
    if not row.get("adjudicator_id", "").strip() or row["adjudicator_id"].strip() in reviewers:
        return "independent_adjudicator_required"
    if not _integer(row.get("adjudicated_lmp_score_1_to_10", ""), 1, 10):
        return "adjudicated_lmp_score_1_to_10_required"
    if len(row.get("adjudication_rationale", "").strip()) < 5:
        return "adjudication_rationale_required"
    if not _timestamp_ok(row.get("adjudication_timestamp", "")):
        return "adjudication_timestamp_invalid"
    return None


def _gold_row(row: dict) -> dict:
    pair_id = row["pair_id"].strip()
    return {
        "pair_id": pair_id,
        "original": row["original_clause"],
        "simplified": row["simplified_clause"],
        "language": row["language"],
        "domain": row["legal_domain"].strip(),
        "group_key": row["judgment_group_key"].strip(),
        "group_level": row["group_level"],
        "gold_score": int(row["adjudicated_lmp_score_1_to_10"]),
        "gold_score_scale": "1-10",
        "status": "adjudicated",
        "provenance": row["candidate_provenance"],
        "source_verified": True,
        "group_verified": True,
        "source_extraction_status": "VERIFIED",
        "original_sha256": row["original_sha256"].strip().lower(),
        "source_document_id": row["source_document_id"].strip(),
        "source_document_sha256": row["source_document_sha256"].strip().lower(),
        "source_url": row["source_url"].strip(),
        "license": row["license"].strip(),
        "license_status": "reviewed_approved",
        "adjudication_id": pair_id,
        "independent_rater_count": 2,
        "gold_label_source": "human_adjudication",
        "source_record_id": row["source_record_id"],
        "source_page": row["source_page"],
        "provision_number": row["provision_number"],
        "source_language_status": row["source_language_status"],
        "translation_of": row["translation_of"],
        "candidate_generation_provenance": row["candidate_provenance"],
        "reviewer_1_id": row["reviewer_1_id"].strip(),
        "reviewer_1_score": int(row["reviewer_1_lmp_score_1_to_10"]),
        "reviewer_1_decision": row["reviewer_1_decision"],
        "reviewer_1_critical_errors": row["reviewer_1_critical_legal_meaning_errors"],
        "reviewer_1_timestamp": row["reviewer_1_timestamp"],
        "reviewer_2_id": row["reviewer_2_id"].strip(),
        "reviewer_2_score": int(row["reviewer_2_lmp_score_1_to_10"]),
        "reviewer_2_decision": row["reviewer_2_decision"],
        "reviewer_2_critical_errors": row["reviewer_2_critical_legal_meaning_errors"],
        "reviewer_2_timestamp": row["reviewer_2_timestamp"],
        "adjudicator_id": row["adjudicator_id"].strip(),
        "adjudication_rationale": row["adjudication_rationale"].strip(),
        "adjudication_timestamp": row["adjudication_timestamp"],
        "source_verification_reviewer_id": row["source_verification_reviewer_id"].strip(),
        "source_verification_timestamp": row["source_verification_timestamp"],
        "group_verification_reviewer_id": row["group_verification_reviewer_id"].strip(),
        "group_verification_timestamp": row["group_verification_timestamp"],
    }


def export_gold(input_csv: Path, output_jsonl: Path, report_path: Path | None = None, overwrite: bool = False):
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    source_ids = [row.get("source_record_id", "").strip() for row in rows]
    if len(rows) != 300 or len(set(source_ids)) != 300 or any(not item for item in source_ids):
        raise ValueError("Expected the 300-row dual-review template with unique source IDs")

    eligible, rejected = [], []
    for row in rows:
        reason = _rejection(row)
        if reason:
            rejected.append({"source_record_id": row.get("source_record_id", ""), "reason": reason})
        else:
            eligible.append(_gold_row(row))

    ids = {}
    pairs = {}
    for row in eligible:
        pair_key = row["language"], " ".join(unicodedata.normalize("NFC", row["original"]).casefold().split()), " ".join(unicodedata.normalize("NFC", row["simplified"]).casefold().split())
        ids.setdefault(row["pair_id"], []).append(row)
        pairs.setdefault(pair_key, []).append(row)
    duplicated = {id(row) for group in ids.values() if len(group) > 1 for row in group}
    duplicated |= {id(row) for group in pairs.values() if len(group) > 1 for row in group}
    if duplicated:
        for row in eligible:
            if id(row) in duplicated:
                rejected.append({"source_record_id": row.get("source_record_id", ""), "reason": "duplicate_pair_or_normalized_text"})
        eligible = [row for row in eligible if id(row) not in duplicated]

    # Run the same strict gate used by training; don't emit a permissive alternate schema.
    if eligible:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="nyayalens-gold-check-") as tmp:
            validation_file = Path(tmp) / "candidate_gold.jsonl"
            validation_file.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in eligible) + "\n", encoding="utf-8")
            validated = read_gold(validation_file)
        eligible = validated

    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    output_text = "\n".join(json.dumps(row, ensure_ascii=False) for row in eligible) + ("\n" if eligible else "")
    if output_jsonl.exists() and output_jsonl.read_text(encoding="utf-8") != output_text and not overwrite:
        raise ValueError(f"Refusing to replace existing gold export {output_jsonl}; use a new versioned path or pass --overwrite after review")
    output_jsonl.write_text(output_text, encoding="utf-8")
    excluded_path = output_jsonl.with_name(output_jsonl.stem + ".excluded.csv")
    with excluded_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source_record_id", "reason"])
        writer.writeheader()
        writer.writerows(rejected)
    summary = {
        "input_records": len(rows), "eligible_adjudicated_gold": len(eligible),
        "excluded_records": len(rejected), "output_jsonl": str(output_jsonl),
        "exclusions_csv": str(excluded_path),
        "language_counts": {lang: sum(row.get("language") == lang for row in eligible) for lang in ("English", "Hindi")},
        "metrics": None,
        "note": "Export is data preparation only. It does not train a model or create human review fields.",
    }
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=ROOT / "reports/adjudicated_gold_readiness.json")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing derived gold export after you have reviewed the changes")
    args = parser.parse_args()
    print(json.dumps(export_gold(args.input, args.output, args.report, args.overwrite), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
