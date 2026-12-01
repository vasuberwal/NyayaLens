#!/usr/bin/env python3
"""Mark candidate-missing verification rows pending without changing source data."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data/verification/human_verification_template.csv"
REASON = "Simplified candidate not generated; meaning preservation cannot be assessed."


def has_candidate(row: dict[str, str]) -> bool:
    value = (row.get("simplified_candidate") or "").strip()
    return bool(value) and value.upper() != "NOT_GENERATED"


def is_valid_review(row: dict[str, str]) -> bool:
    return (
        has_candidate(row)
        and row.get("reviewer_decision") in {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}
        and row.get("human_verification_status") in {"HUMAN_VERIFIED", "HUMAN_FAILED", "NEEDS HUMAN REVIEW"}
        and bool((row.get("reviewer_id") or "").strip())
        and bool((row.get("verification_timestamp") or "").strip())
    )


def original_hash(row: dict[str, str]) -> str:
    return hashlib.sha256((row.get("original_clause") or "").encode("utf-8")).hexdigest()


def normalize(path: Path) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if len(rows) != 300:
        raise ValueError(f"Expected 300 records; found {len(rows)}")
    if not fields:
        raise ValueError("CSV has no header")
    ids = [row.get("record_id", "") for row in rows]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("CSV has missing or duplicate record IDs")
    required = {"original_clause", "original_sha256", "source_sha256_recorded", "source_sha256_rechecked"}
    if not required.issubset(fields):
        raise ValueError("CSV is missing source integrity fields")

    # Refuse to write if immutable source text or recorded source checks already fail.
    for row in rows:
        if original_hash(row) != row.get("original_sha256"):
            raise ValueError(f"Original clause hash mismatch: {row.get('record_id')}")
        recorded = (row.get("source_sha256_recorded") or "").strip()
        checked = (row.get("source_sha256_rechecked") or "").strip()
        if not recorded or recorded != checked:
            raise ValueError(f"Source file hash mismatch or missing: {row.get('record_id')}")

    if "verification_reason" not in fields:
        fields.append("verification_reason")
    missing_count = 0
    available_count = 0
    retained_decisions = 0
    for row in rows:
        if has_candidate(row):
            available_count += 1
            row.setdefault("verification_reason", "")
            continue
        missing_count += 1
        # A prior action on an unavailable candidate is retained for audit; it does
        # not establish meaning preservation and is excluded from reviewed counts.
        retained_decisions += bool((row.get("reviewer_decision") or "").strip())
        row["human_verification_status"] = "PENDING"
        row["verification_blocker"] = "SIMPLIFIED_CANDIDATE_NOT_AVAILABLE"
        row["verification_reason"] = REASON

    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)

    # Re-read and verify immutable fields survived the atomic rewrite.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        written = list(csv.DictReader(handle))
    for before, after in zip(rows, written):
        if before["original_clause"] != after["original_clause"] or before["original_sha256"] != after["original_sha256"]:
            raise ValueError(f"Original text changed while writing: {before['record_id']}")
        if before["source_sha256_recorded"] != after["source_sha256_recorded"] or before["source_sha256_rechecked"] != after["source_sha256_rechecked"]:
            raise ValueError(f"Source hash changed while writing: {before['record_id']}")

    decisions = Counter((row.get("reviewer_decision") or "").strip() or "BLANK" for row in written)
    statuses = Counter((row.get("human_verification_status") or "").strip() or "BLANK" for row in written)
    candidate_statuses = Counter((row.get("machine_candidate_status") or "UNKNOWN").strip() or "UNKNOWN" for row in written)
    report = {
        "records_inspected": len(written),
        "candidate_not_generated": missing_count,
        "candidate_available": available_count,
        "candidate_generation_status_counts": dict(candidate_statuses),
        "dashboard_counts": {
            "total": len(written),
            "candidate_not_generated_label": "Candidate Not Generated — Meaning Preservation Not Assessed",
            "candidate_not_generated": missing_count,
            "candidate_available_awaiting_human_review": sum(
                has_candidate(row) and not is_valid_review(row)
                for row in written
            ),
            "human_reviewed_candidates": sum(
                is_valid_review(row)
                for row in written
            ),
            "pass": sum(is_valid_review(row) and row.get("reviewer_decision") == "PASS" for row in written),
            "fail": sum(is_valid_review(row) and row.get("reviewer_decision") == "FAIL" for row in written),
            "needs_human_review_on_candidate": sum(
                is_valid_review(row) and row.get("reviewer_decision") == "NEEDS HUMAN REVIEW"
                for row in written
            ),
            "retained_prior_entries_on_missing_candidates": retained_decisions,
        },
        "human_verification_status_counts": dict(statuses),
        "existing_decision_entries_preserved_on_missing_candidates": retained_decisions,
        "reviewer_decision_counts_including_retained_entries": dict(decisions),
        "reason": REASON,
        "original_and_source_hashes_verified": True,
        "csv": str(path),
    }
    summary_path = path.with_name("human_verification_queue_summary.json")
    report["summary_json"] = str(summary_path)
    summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args()
    print(json.dumps(normalize(args.csv), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
