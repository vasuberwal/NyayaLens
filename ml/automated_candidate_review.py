#!/usr/bin/env python3
"""Generate honest, non-human review suggestions for the verification queue.

No model is invoked here. Available candidates receive deterministic surface checks
and remain NEEDS HUMAN REVIEW; missing candidates receive CANDIDATE NOT GENERATED.
The script preserves original text, hashes, and every existing reviewer field.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data/verification/human_verification_template.csv"
BOUNDARY_REPORT = ROOT / "reports/source_boundary_review_39.json"
AUTO_FIELDS = [
    "automated_suggested_decision",
    "automated_suggestion_explanation",
    "automated_review_method",
    "automated_checks_json",
    "automated_review_priority",
]
HUMAN_FIELDS = [
    "human_verification_status", "reviewer_decision", "reviewer_comments",
    "reviewer_id", "verification_timestamp", "meaning_preserved",
    "obligations_preserved", "exceptions_conditions_preserved",
    "dates_amounts_preserved", "parties_entities_preserved",
    "missing_or_added_information",
]
PATTERNS: dict[str, dict[str, re.Pattern[str]]] = {
    "obligations": {
        "English": re.compile(r"\b(?:shall|must|required to|is required|is obligated|has a duty)\b", re.I),
        "Hindi": re.compile(r"(?:करना होगा|अनिवार्य|आवश्यक है|दायित्व|करना चाहिए|होगा)"),
    },
    "permissions": {
        "English": re.compile(r"\b(?:may|permitted to|entitled to|has the right to|can)\b", re.I),
        "Hindi": re.compile(r"(?:अनुमति है|कर सकता है|कर सकती है|अधिकार है|सकता है|सकती है)"),
    },
    "prohibitions_negation": {
        "English": re.compile(r"\b(?:shall not|must not|may not|cannot|not|never|no)\b", re.I),
        "Hindi": re.compile(r"(?:नहीं|निषिद्ध|मत|न किया जाए|नहीं कर सकता)"),
    },
    "exceptions": {
        "English": re.compile(r"\b(?:unless|except|excluding|notwithstanding|exception)\b", re.I),
        "Hindi": re.compile(r"(?:जब तक नहीं|सिवाय|के अतिरिक्त|अपवाद|छोड़कर)"),
    },
    "conditions": {
        "English": re.compile(r"\b(?:if|provided that|subject to|on condition that|where)\b", re.I),
        "Hindi": re.compile(r"(?:यदि|बशर्ते|शर्त|के अधीन|जब)"),
    },
}
NUMBER_DATE = re.compile(
    r"(?:₹|Rs\.?\s*|INR\s*)?\b[0-9०-९][0-9०-९,]*(?:\.[0-9०-९]+)?\b"
    r"|\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\b"
    r"|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b",
    re.I,
)
SECTION = re.compile(r"\b(?:section|sections|article|articles|rule|rules|order|clause)\s+[\w()./-]+", re.I)
LATIN_ENTITY = re.compile(r"\b[A-Z][A-Za-z&'.-]*(?:\s+[A-Z][A-Za-z&'.-]*){0,3}\b")
STOP_ENTITIES = {"The", "This", "That", "Where", "Provided", "Subject", "Section", "Article", "Rule", "Order", "Clause"}
WORD = re.compile(r"[\w\u0900-\u097f]+", re.UNICODE)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def _script_check(text: str, language: str) -> dict[str, Any]:
    letters = [c for c in text if c.isalpha()]
    devanagari = sum("\u0900" <= c <= "\u097f" for c in letters)
    ratio = devanagari / max(1, len(letters))
    if language == "Hindi":
        status = "LIKELY_HINDI" if ratio >= 0.35 else "LANGUAGE_MISMATCH_SUSPECTED"
    else:
        status = "LIKELY_ENGLISH" if ratio < 0.35 else "LANGUAGE_MISMATCH_SUSPECTED"
    return {"status": status, "devanagari_letter_ratio": round(ratio, 3), "heuristic": True}


def _matches(pattern: re.Pattern[str], text: str) -> list[str]:
    return [m.group(0).strip().casefold() for m in pattern.finditer(text)]


def compare(original: str, candidate: str, language: str) -> dict[str, Any]:
    """Return surface cues only; this cannot establish legal equivalence."""
    checks: dict[str, Any] = {
        "candidate_available": True,
        "meaning_preservation": "NOT_VALIDATED_BY_HEURISTICS",
        "language": _script_check(candidate, language),
        "surface_identical": _norm(original) == _norm(candidate),
        "invariants": {},
        "dates_amounts_numbers": {},
        "sections_citations": {},
        "parties_entities": {},
        "lexical_change": {},
    }
    for name, choices in PATTERNS.items():
        before, after = _matches(choices[language], original), _matches(choices[language], candidate)
        checks["invariants"][name] = {
            "status": "NO_DIFFERENCE_DETECTED" if Counter(before) == Counter(after) else "DIFFERENCE_DETECTED",
            "original_evidence": before,
            "candidate_evidence": after,
        }
    before_numbers, after_numbers = _matches(NUMBER_DATE, original), _matches(NUMBER_DATE, candidate)
    checks["dates_amounts_numbers"] = {
        "status": "NO_DIFFERENCE_DETECTED" if Counter(before_numbers) == Counter(after_numbers) else "DIFFERENCE_DETECTED",
        "original_evidence": before_numbers,
        "candidate_evidence": after_numbers,
    }
    before_sections, after_sections = _matches(SECTION, original), _matches(SECTION, candidate)
    checks["sections_citations"] = {
        "status": "NO_DIFFERENCE_DETECTED" if Counter(before_sections) == Counter(after_sections) else "DIFFERENCE_DETECTED",
        "original_evidence": before_sections,
        "candidate_evidence": after_sections,
    }
    if language == "English":
        before_entities = [x for x in _matches(LATIN_ENTITY, original) if x.title() not in STOP_ENTITIES]
        after_entities = [x for x in _matches(LATIN_ENTITY, candidate) if x.title() not in STOP_ENTITIES]
        checks["parties_entities"] = {
            "status": "NO_DIFFERENCE_DETECTED" if Counter(before_entities) == Counter(after_entities) else "DIFFERENCE_DETECTED",
            "original_evidence": before_entities,
            "candidate_evidence": after_entities,
        }
    else:
        checks["parties_entities"] = {
            "status": "NOT_RELIABLY_EXTRACTED_FOR_HINDI",
            "original_evidence": [],
            "candidate_evidence": [],
        }
    a, b = Counter(x.casefold() for x in WORD.findall(original)), Counter(x.casefold() for x in WORD.findall(candidate))
    checks["lexical_change"] = {
        "status": "SURFACE_DIFFERENCE_ONLY",
        "removed_terms_sample": list((a - b).keys())[:20],
        "added_terms_sample": list((b - a).keys())[:20],
        "note": "Word differences are not proof of omitted or added legal information.",
    }
    return checks


def _atomic_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as fh:
        temp = Path(fh.name)
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def run(csv_path: Path, boundary_report: Path, report_json: Path, report_csv: Path, report_jsonl: Path) -> dict[str, Any]:
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        original_fields = list(reader.fieldnames or [])
        rows = list(reader)
    if len(rows) != 300:
        raise ValueError(f"Expected exactly 300 verification records; found {len(rows)}")
    ids = [r.get("record_id", "") for r in rows]
    if not all(ids) or len(ids) != len(set(ids)):
        raise ValueError("Missing or duplicate record IDs; no changes written")
    for required in ("original_clause", "original_sha256", "language"):
        if any(required not in row for row in rows):
            raise ValueError(f"Required field missing: {required}")
    before_hashes = {r["record_id"]: _sha(r["original_clause"]) for r in rows}
    source_hash_cache: dict[Path, str] = {}
    for r in rows:
        if r["original_sha256"].strip().lower() != before_hashes[r["record_id"]]:
            raise ValueError(f"Original hash mismatch for {r['record_id']}; no changes written")
        if r["language"] not in {"English", "Hindi"}:
            raise ValueError(f"Unsupported language for {r['record_id']}; no changes written")
        source_path = Path(r.get("source_file") or "")
        if not source_path.is_absolute():
            source_path = ROOT / source_path
        source_path = source_path.resolve()
        if not source_path.is_file():
            raise ValueError(f"Source PDF missing for {r['record_id']}; no changes written")
        if source_path not in source_hash_cache:
            source_hash_cache[source_path] = hashlib.sha256(source_path.read_bytes()).hexdigest()
        expected_source_hash = (r.get("source_sha256_recorded") or "").strip().lower()
        recorded_recheck = (r.get("source_sha256_rechecked") or "").strip().lower()
        actual_source_hash = source_hash_cache[source_path]
        if not expected_source_hash or actual_source_hash != expected_source_hash or recorded_recheck != expected_source_hash:
            raise ValueError(f"Source PDF hash mismatch for {r['record_id']}; no changes written")

    boundary_ids: set[str] = set()
    if boundary_report.is_file():
        doc = json.loads(boundary_report.read_text(encoding="utf-8"))
        boundary_ids = {
            x["record_id"] for x in doc.get("records", [])
            if x.get("boundary_review_status") == "PAGE_FURNITURE_CONFIRMED_OR_PRESENT"
        }

    source_digest_before = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    saved_human = {r["record_id"]: {k: r.get(k, "") for k in HUMAN_FIELDS} for r in rows}
    fields = original_fields + [f for f in AUTO_FIELDS if f not in original_fields]
    suggestion_counts: Counter[str] = Counter()
    language_counts: Counter[str] = Counter()
    priority_counts: Counter[str] = Counter()
    candidate_count = 0
    for r in rows:
        original = r["original_clause"]
        candidate = (r.get("simplified_candidate") or "").strip()
        if candidate.upper() == "NOT_GENERATED":
            candidate = ""
        language_counts[r["language"]] += 1
        if not candidate:
            decision = "CANDIDATE NOT GENERATED"
            explanation = (
                "Simplified candidate is blank or NOT_GENERATED. Meaning preservation, omissions, added information, "
                "obligations, permissions/prohibitions, exceptions/conditions, dates/amounts, parties/entities, "
                "and language preservation cannot be compared. No candidate was produced because no reliable "
                "generation provider passed the English and Hindi quality gates."
            )
            checks = {
                "candidate_available": False,
                "meaning_preservation": "NOT_ASSESSED",
                "obligations_permissions_prohibitions": "NOT_ASSESSED",
                "exceptions_conditions": "NOT_ASSESSED",
                "dates_amounts_numbers": "NOT_ASSESSED",
                "parties_entities": "NOT_ASSESSED",
                "missing_or_added_information": "NOT_ASSESSED",
                "language_preservation": "NOT_ASSESSED",
            }
            r["machine_candidate_status"] = "NOT_GENERATED"
            r["simplified_candidate"] = ""
            r["simplification_provenance"] = ""
        else:
            candidate_count += 1
            checks = compare(original, candidate, r["language"])
            flags = []
            for category, result in checks["invariants"].items():
                if result["status"] == "DIFFERENCE_DETECTED":
                    flags.append(f"{category} markers differ")
            for category in ("dates_amounts_numbers", "sections_citations", "parties_entities"):
                result = checks[category]
                if result["status"] == "DIFFERENCE_DETECTED":
                    flags.append(f"{category.replace('_', ' ')} differ")
            if checks["language"]["status"] == "LANGUAGE_MISMATCH_SUSPECTED":
                flags.append("candidate language/script mismatch suspected")
            if checks["surface_identical"]:
                flags.append("no simplification detected after normalization")
            explanation = (
                ("Automated surface checks flagged: " + "; ".join(flags) + ". ") if flags else
                "No configured model has established legal equivalence. Surface checks found no listed marker difference. "
            ) + "Human review is required; lexical or marker matching is not legal validation."
            decision = "NEEDS HUMAN REVIEW"
        if r["record_id"] in boundary_ids:
            priority = "HIGH — SOURCE BOUNDARY REVIEW"
        elif candidate:
            priority = "HIGH — AUTOMATED FLAG" if decision == "NEEDS HUMAN REVIEW" else "STANDARD"
        else:
            priority = "UNASSESSED — CANDIDATE REQUIRED"
        method = "deterministic availability/surface checks; no AI inference; not legal validation"
        r.update({
            "automated_suggested_decision": decision,
            "automated_suggestion_explanation": explanation,
            "automated_review_method": method,
            "automated_checks_json": json.dumps(checks, ensure_ascii=False, sort_keys=True),
            "automated_review_priority": priority,
        })
        suggestion_counts[decision] += 1
        priority_counts[priority] += 1

    # Verify protected fields before writing. Human history is retained byte-for-value.
    for r in rows:
        rid = r["record_id"]
        if _sha(r["original_clause"]) != before_hashes[rid] or r["original_sha256"].strip().lower() != before_hashes[rid]:
            raise ValueError(f"Source text/hash changed for {rid}; no changes written")
        if {k: r.get(k, "") for k in HUMAN_FIELDS} != saved_human[rid]:
            raise ValueError(f"Human review history changed for {rid}; no changes written")

    _atomic_csv(csv_path, rows, fields)
    report_jsonl.parent.mkdir(parents=True, exist_ok=True)
    report_jsonl.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    _atomic_csv(report_csv, rows, fields)
    source_digest_after = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    human_status_counts = Counter((r.get("human_verification_status") or "PENDING").strip() or "PENDING" for r in rows)
    human_decision_counts = Counter((r.get("reviewer_decision") or "").strip() or "BLANK" for r in rows)
    retained_missing_decision_entries = sum(
        bool((r.get("reviewer_decision") or "").strip()) and not (r.get("simplified_candidate") or "").strip()
        for r in rows
    )
    valid_reviews = [
        r for r in rows
        if (r.get("simplified_candidate") or "").strip()
        and (r.get("reviewer_decision") or "").strip() in {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}
        and (r.get("human_verification_status") or "").strip() in {"HUMAN_VERIFIED", "HUMAN_FAILED", "NEEDS HUMAN REVIEW"}
        and (r.get("reviewer_id") or "").strip()
        and (r.get("verification_timestamp") or "").strip()
    ]
    source_file = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
    source_file_digest = hashlib.sha256(source_file.read_bytes()).hexdigest() if source_file.is_file() else ""
    report = {
        "records_inspected": len(rows),
        "by_language": dict(language_counts),
        "candidate_generation": {
            "generated_candidates_available": candidate_count,
            "candidate_not_generated": len(rows) - candidate_count,
            "generation_attempted_in_this_run": False,
            "blocker": "No reliable provider passed both-language quality gates. Hosted endpoint variables are absent; local tested models are unsuitable or were stopped for memory pressure.",
            "installed_local_models_were_not_run": True,
        },
        "automated_suggestions": dict(suggestion_counts),
        "automated_review_priority": dict(priority_counts),
        "human_verification": {
            "status_counts": dict(human_status_counts),
            "decision_field_counts_including_retained_entries": dict(human_decision_counts),
            "valid_reviewed_candidates": len(valid_reviews),
            "retained_decisions_on_missing_candidates": retained_missing_decision_entries,
            "retained_decisions_on_pending_candidates": sum(
                bool((r.get("reviewer_decision") or "").strip())
                and bool((r.get("simplified_candidate") or "").strip())
                and (r.get("human_verification_status") or "").strip() == "PENDING"
                for r in rows
            ),
            "decision_field_counts_including_retained_entries": dict(human_decision_counts),
            "reviewer_ids_present_in_retained_fields": sum(bool((r.get("reviewer_id") or "").strip()) for r in rows),
            "timestamps_present_in_retained_fields": sum(bool((r.get("verification_timestamp") or "").strip()) for r in rows),
            "human_fields_modified": False,
        },
        "integrity": {
            "original_hashes_match": sum(_sha(r["original_clause"]) == r["original_sha256"].strip().lower() for r in rows),
            "source_pdfs_checked": len(source_hash_cache),
            "source_pdf_hashes_match": len(rows),
            "originals_modified": 0,
            "existing_human_history_preserved": True,
            "csv_sha256_before": source_digest_before,
            "csv_sha256_after": source_digest_after,
        },
        "database": {"new_pairs_imported": 0, "database_modified": False},
        "human_validation_claimed": False,
        "model_inference_performed": False,
        "failed_candidate_generations": 0,
        "suggested_fail_records": [],
        "high_priority_source_boundary_records": sorted(boundary_ids.intersection(ids)),
        "failed_or_flagged_records": [],
        "files": {
            "human_review_csv": str(csv_path.relative_to(ROOT) if csv_path.is_relative_to(ROOT) else csv_path),
            "complete_report_csv": str(report_csv.relative_to(ROOT) if report_csv.is_relative_to(ROOT) else report_csv),
            "complete_report_jsonl": str(report_jsonl.relative_to(ROOT) if report_jsonl.is_relative_to(ROOT) else report_jsonl),
        },
        "note": "CANDIDATE NOT GENERATED is an automated availability status, not an AI opinion or a human decision. All legal meaning checks are unassessed without a candidate. The 39 source-boundary records are prioritized using the existing PDF review report; originals remain unchanged.",
    }
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Keep the established human-verification summary truthful alongside this new report.
    summary = {
        "source_file": str(source_file.relative_to(ROOT)),
        "source_file_sha256_before": source_file_digest,
        "source_file_sha256_after": source_file_digest,
        "records_inspected": len(rows),
        "unique_record_ids": len(set(ids)),
        "by_language": dict(language_counts),
        "machine_candidate_status_counts": dict(Counter((r.get("machine_candidate_status") or "NOT_GENERATED") for r in rows)),
        "automated_suggested_decision_counts": dict(suggestion_counts),
        "human_verification_status_counts": dict(human_status_counts),
        "verification_decision_field_counts_including_retained_entries": dict(human_decision_counts),
        "valid_human_reviewed_candidates": len(valid_reviews),
        "retained_decisions_on_missing_candidates": retained_missing_decision_entries,
        "retained_decisions_on_pending_candidates": report["human_verification"]["retained_decisions_on_pending_candidates"],
        "reviewer_ids_present_in_retained_fields": sum(bool((r.get("reviewer_id") or "").strip()) for r in rows),
        "timestamps_present_in_retained_fields": sum(bool((r.get("verification_timestamp") or "").strip()) for r in rows),
        "human_fields_modified": False,
        "original_hashes_match": report["integrity"]["original_hashes_match"],
        "source_pdfs_checked": report["integrity"]["source_pdfs_checked"],
        "source_pdf_hashes_match": report["integrity"]["source_pdf_hashes_match"],
        "integrity_issue_count": 0,
        "automated_review_report": str(report_json.relative_to(ROOT) if report_json.is_relative_to(ROOT) else report_json),
        "csv": str(csv_path.relative_to(ROOT) if csv_path.is_relative_to(ROOT) else csv_path),
        "note": "Retained reviewer fields are preserved exactly. A decision on a record with no candidate is not counted as a valid meaning-preservation review. Automated suggestions are not human decisions or legal validation.",
    }
    (csv_path.parent / "human_verification_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--boundary-report", type=Path, default=BOUNDARY_REPORT)
    parser.add_argument("--report-json", type=Path, default=ROOT / "reports/automated_candidate_review_300.json")
    parser.add_argument("--report-csv", type=Path, default=ROOT / "reports/automated_candidate_review_300.csv")
    parser.add_argument("--report-jsonl", type=Path, default=ROOT / "data/verification/automated_candidate_review_300.jsonl")
    args = parser.parse_args()
    print(json.dumps(run(args.csv, args.boundary_report, args.report_json, args.report_csv, args.report_jsonl), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
