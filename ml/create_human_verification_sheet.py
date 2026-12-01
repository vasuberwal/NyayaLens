"""Create blank human verification templates from the immutable 300-source stage."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
DEFAULT_OUT = ROOT / "data/verification"

VERIFICATION_FIELDS = [
    "meaning_preserved", "obligations_preserved", "exceptions_conditions_preserved",
    "dates_amounts_preserved", "parties_entities_preserved", "missing_or_added_information",
    "reviewer_decision", "reviewer_comments", "reviewer_id", "verification_timestamp",
    "verification_reason",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate(source: Path, out: Path) -> dict:
    source_hash = sha256(source.read_bytes())
    records = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen = set()
    source_hash_cache: dict[str, str] = {}
    output = []
    integrity_issues = []
    lang_counts = Counter()
    for row in records:
        rid = row.get("record_id", "")
        if not rid or rid in seen:
            integrity_issues.append({"record_id": rid or None, "issue": "missing_or_duplicate_record_id"})
        seen.add(rid)
        lang = row.get("language", "")
        lang_counts[lang] += 1
        original = row.get("original", "")
        original_hash = sha256(original.encode("utf-8"))
        if not original or original_hash != row.get("original_sha256"):
            integrity_issues.append({"record_id": rid, "issue": "original_empty_or_hash_mismatch"})
        src_path = ROOT / row.get("source_file", "")
        if not src_path.is_file():
            integrity_issues.append({"record_id": rid, "issue": "source_file_missing"})
            actual_source_hash = ""
        else:
            key = str(src_path.resolve())
            if key not in source_hash_cache:
                source_hash_cache[key] = sha256(src_path.read_bytes())
            actual_source_hash = source_hash_cache[key]
            if actual_source_hash != row.get("source_sha256"):
                integrity_issues.append({"record_id": rid, "issue": "source_file_hash_mismatch"})
        candidate = row.get("candidate_simplification") or row.get("simplified") or ""
        candidate_status = "AVAILABLE_MACHINE_CANDIDATE" if candidate else "NOT_GENERATED"
        entry = {
            "record_id": rid,
            "language": lang,
            "document_title": row.get("document_title", ""),
            "source_name": row.get("source_name", ""),
            "source_url": row.get("source_url", ""),
            "source_page": row.get("source_page", ""),
            "section_number": row.get("section_number") or row.get("paragraph_number", ""),
            "document_id": row.get("document_id", ""),
            "translation_of": row.get("translation_of") or "",
            "license": row.get("license", ""),
            "original_clause": original,
            "original_sha256": original_hash,
            "source_file": row.get("source_file", ""),
            "source_sha256_recorded": row.get("source_sha256", ""),
            "source_sha256_rechecked": actual_source_hash,
            "source_extraction_status": row.get("source_extract_status", "NEEDS HUMAN REVIEW"),
            "machine_candidate_status": candidate_status,
            "simplified_candidate": candidate,
            "simplification_provenance": row.get("simplified_provenance") or "",
            "human_verification_status": "PENDING",
            "verification_blocker": "SIMPLIFIED_CANDIDATE_NOT_AVAILABLE" if not candidate else "",
            "verification_reason": (
                "Simplified candidate not generated; meaning preservation cannot be assessed."
                if not candidate else ""
            ),
        }
        entry.update({field: "" for field in VERIFICATION_FIELDS})
        entry["verification_reason"] = (
            "Simplified candidate not generated; meaning preservation cannot be assessed."
            if not candidate else ""
        )
        output.append(entry)

    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "human_verification_template.csv"
    jsonl_path = out / "human_verification_template.jsonl"
    fields = list(output[0]) if output else []
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output)
    jsonl_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in output), encoding="utf-8")
    counts = Counter(item["human_verification_status"] for item in output)
    candidate_counts = Counter(item["machine_candidate_status"] for item in output)
    report = {
        "source_file": str(source.relative_to(ROOT) if source.is_relative_to(ROOT) else source),
        "source_file_sha256_before": source_hash,
        "source_file_sha256_after": sha256(source.read_bytes()),
        "records_inspected": len(records),
        "unique_record_ids": len(seen),
        "by_language": dict(lang_counts),
        "machine_candidate_status_counts": dict(candidate_counts),
        "human_verification_status_counts": dict(counts),
        "candidate_not_generated_count": candidate_counts.get("NOT_GENERATED", 0),
        "candidate_available_awaiting_review_count": sum(
            1 for item in output
            if item["machine_candidate_status"] == "AVAILABLE_MACHINE_CANDIDATE"
            and not item["reviewer_decision"]
        ),
        "human_reviewed_count": 0,
        "verification_decisions_filled": 0,
        "reviewer_comments_filled": 0,
        "verification_timestamps_filled": 0,
        "integrity_issue_count": len(integrity_issues),
        "integrity_issues": integrity_issues,
        "reviewer_decisions_allowed": ["PASS", "FAIL", "NEEDS HUMAN REVIEW"],
        "verification_fields": VERIFICATION_FIELDS,
        "csv": str(csv_path.relative_to(ROOT) if csv_path.is_relative_to(ROOT) else csv_path),
        "jsonl": str(jsonl_path.relative_to(ROOT) if jsonl_path.is_relative_to(ROOT) else jsonl_path),
        "note": "All human verification fields are blank. PASS/FAIL statuses must be entered only by an actual reviewer. Source hash integrity does not establish page-level extraction accuracy.",
    }
    (out / "human_verification_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    print(json.dumps(generate(args.source, args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
