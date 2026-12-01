#!/usr/bin/env python3
"""Process a source-ordered candidate batch without overwriting human review.

The default batch is source records 1–100. Existing database candidates are
reused as prior imported candidates and are never regenerated or re-imported.
New generation requires an explicitly passed English+Hindi quality-gate report
and a configured OpenAI-compatible provider. No database writes are performed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.automated_candidate_review import compare
from ml.prepare_candidates import generate
from ml.provider_settings import resolve_provider

SOURCE_JSONL = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
VERIFICATION_CSV = ROOT / "data/verification/human_verification_template.csv"
DATABASE = ROOT / "backend/data/nyayalens-dev.sqlite3"
HUMAN_FIELDS = (
    "human_verification_status", "reviewer_decision", "reviewer_comments", "reviewer_id",
    "verification_timestamp", "meaning_preserved", "obligations_preserved",
    "exceptions_conditions_preserved", "dates_amounts_preserved", "parties_entities_preserved",
    "missing_or_added_information",
)
BATCH_FIELDS = [
    "batch_position", "record_id", "language", "document_title", "source_name", "source_url",
    "source_file", "source_page", "section_number", "translation_of", "license", "license_status",
    "attribution", "legal_domain", "legal_domain_status", "original", "original_sha256",
    "source_sha256", "simplified_candidate", "candidate_origin", "generation_method",
    "candidate_generation_status", "existing_database_pair_id", "existing_database_pair_status",
    "existing_database_annotation_count", "automated_suggested_decision",
    "automated_suggestion_explanation", "automated_checks_json", "candidate_database_importable",
    "candidate_import_blocker",
    "human_verification_status",
    "prior_reviewer_decision", "human_verified",
]
IMPORT_FIELDS = [
    "record_id", "source_name", "source_url", "language", "domain", "group_key", "original",
    "simplified", "generation_method", "license", "license_status", "attribution", "document_id",
    "source_sha256", "original_sha256", "source_page", "section_number", "translation_of",
    "license_evidence_url", "source_language_status",
]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_csv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader), list(reader.fieldnames or [])


def load_db_pairs(db_path: Path) -> dict[tuple[str, str], list[dict[str, Any]]]:
    if not db_path.is_file():
        return {}
    uri = f"file:{db_path.resolve()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        query = """SELECT p.id,p.group_key,p.language,p.original,p.simplified,p.source_url,p.domain,
            p.source_document_id,p.provenance,p.status,p.created_at,d.title AS source_title,
            d.language AS document_language,d.sha256 AS document_sha256,d.license,
            COUNT(a.id) AS annotation_count
            FROM sentence_pairs p
            LEFT JOIN source_documents d ON d.id=p.source_document_id
            LEFT JOIN annotations a ON a.pair_id=p.id
            GROUP BY p.id"""
        pairs: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for row in con.execute(query):
            item = dict(row)
            pairs.setdefault((item["group_key"], item["language"]), []).append(item)
        return pairs
    finally:
        con.close()


def provider_gate(model: str, gate_path: Path | None) -> tuple[bool, str]:
    settings = resolve_provider()
    if not settings["base_url"] or not model:
        return False, "No hosted AI provider endpoint and model are configured."
    if settings["provider"] == "groq" and not settings["api_key"]:
        return False, "GROQ_API_KEY is not configured."
    if not gate_path or not gate_path.is_file():
        return False, "No persisted bilingual model quality-gate report was supplied."
    try:
        report = json.loads(gate_path.read_text(encoding="utf-8"))
    except Exception:
        return False, "The model quality-gate report is unreadable."
    language_status = report.get("language_quality_gate", {})
    samples = report.get("samples_by_language", {})
    passes = (
        report.get("model") == model
        and language_status.get("English") == "PASS"
        and language_status.get("Hindi") == "PASS"
        and int(samples.get("English", 0)) >= 5
        and int(samples.get("Hindi", 0)) >= 5
    )
    if not passes:
        return False, "The configured model has not passed the required 5-English and 5-Hindi quality gate."
    return True, "Provider configured and both language quality gates passed."


def _atomic_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as fh:
        temp = Path(fh.name)
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def run_batch(
    source_path: Path = SOURCE_JSONL,
    verification_path: Path = VERIFICATION_CSV,
    database_path: Path = DATABASE,
    start: int = 1,
    size: int = 100,
    gate_path: Path | None = None,
    out_dir: Path | None = None,
    do_generate: bool = True,
) -> dict[str, Any]:
    if start < 1 or size < 1 or size > 100:
        raise ValueError("start must be >=1; batch size must be between 1 and 100 (maximum 100)")
    source_rows = read_jsonl(source_path)
    if len(source_rows) != 300:
        raise ValueError(f"Expected 300 staged source records; found {len(source_rows)}")
    if len({row.get("record_id") for row in source_rows}) != len(source_rows):
        raise ValueError("Duplicate or missing source record IDs")
    verification_rows, verification_fields = read_csv(verification_path)
    if len(verification_rows) != len(source_rows):
        raise ValueError("Verification CSV and source set have different row counts")
    verification = {row["record_id"]: row for row in verification_rows}
    for src, row in zip(source_rows, verification_rows):
        if src["record_id"] != row["record_id"] or src["original"] != row["original_clause"]:
            raise ValueError("Verification CSV ordering/originals do not match immutable source JSONL")
        if sha(src["original"]) != src["original_sha256"] or row["original_sha256"] != src["original_sha256"]:
            raise ValueError(f"Original hash mismatch for {src['record_id']}")
        source_path_for_row = (ROOT / src["source_file"]).resolve()
        if not source_path_for_row.is_file():
            raise ValueError(f"Missing source document for {src['record_id']}")
        if hashlib.sha256(source_path_for_row.read_bytes()).hexdigest() != src["source_sha256"]:
            raise ValueError(f"Source PDF hash mismatch for {src['record_id']}")

    end = min(len(source_rows), start - 1 + size)
    selected = source_rows[start - 1:end]
    if not selected:
        raise ValueError("Batch range starts beyond the available source records")
    db_pairs = load_db_pairs(database_path)
    provider_settings = resolve_provider()
    model = provider_settings["model"]
    ready, gate_reason = provider_gate(model, gate_path) if do_generate else (False, "Candidate generation disabled by caller.")
    if not ready and do_generate:
        blocker = gate_reason
    elif ready:
        blocker = ""
    else:
        blocker = gate_reason

    batch_rows: list[dict[str, Any]] = []
    verification_updates: dict[str, dict[str, str]] = {}
    import_rows: list[dict[str, Any]] = []
    generation_attempts = 0
    generation_failures = 0
    reused_db = 0
    conflicts: list[dict[str, str]] = []
    import_metadata_blockers: list[dict[str, str]] = []
    decision_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    human_pending = 0
    retained_review_fields = 0

    for position, src in enumerate(selected, start=start):
        record_id = src["record_id"]
        sheet = verification[record_id]
        matches = db_pairs.get((record_id, src["language"]), [])
        candidate = (sheet.get("simplified_candidate") or "").strip()
        origin = "verification_csv" if candidate else ""
        method = (sheet.get("simplification_provenance") or "").strip()
        domain = ""
        db_item: dict[str, Any] | None = None
        row_status = ""
        error = ""
        import_blocker = ""

        if len(matches) > 1:
            row_status = "CONFLICT_DUPLICATE_DATABASE_PAIRS"
            error = f"Found {len(matches)} database pairs for one source ID; no candidate selected."
            conflicts.append({"record_id": record_id, "reason": error})
        elif matches:
            item = matches[0]
            valid_db_pair = (
                item["original"] == src["original"]
                and item["source_url"] == src["source_url"]
                and item["language"] == src["language"]
                and bool((item["simplified"] or "").strip())
                and bool(item["source_document_id"])
                and item["source_title"] == src["source_name"]
            )
            if not valid_db_pair:
                row_status = "CONFLICT_DATABASE_SOURCE_MISMATCH"
                error = "Existing database pair does not exactly match staged original/source metadata."
                conflicts.append({"record_id": record_id, "reason": error})
            elif candidate and candidate != item["simplified"]:
                row_status = "CONFLICT_CANDIDATE_TEXT_MISMATCH"
                error = "Verification CSV and database contain different candidate text; no overwrite performed."
                conflicts.append({"record_id": record_id, "reason": error})
            else:
                db_item = item
                domain = item["domain"] or ""
                reused_db += 1
                origin = "existing_database_pair"
                method = method or item["provenance"]
                if not candidate:
                    candidate = item["simplified"]
                    method = item["provenance"]
                    row_status = "EXISTING_DATABASE_CANDIDATE"
                    updated = dict(sheet)
                    updated["simplified_candidate"] = candidate
                    updated["machine_candidate_status"] = "EXISTING_DATABASE_CANDIDATE"
                    updated["simplification_provenance"] = method
                    updated["candidate_origin"] = "existing_database_pair"
                    updated["verification_blocker"] = ""
                    updated["candidate_database_pair_id"] = item["id"]
                    updated["candidate_database_pair_status"] = item["status"]
                    updated["candidate_database_annotation_count"] = str(item["annotation_count"])
                    updated["legal_domain"] = domain
                    updated["legal_domain_status"] = "FROM_EXISTING_DATABASE_PAIR"
                    updated["candidate_sync_note"] = "Reused existing database candidate; no regeneration or rating edits. Kept in PENDING until explicit verification of this candidate."
                    if (updated.get("verification_reason") or "").strip():
                        updated["prior_verification_reason"] = updated["verification_reason"]
                        updated["verification_reason"] = "Existing database candidate is now available; explicit human verification of this candidate is still required."
                    verification_updates[record_id] = updated
                else:
                    row_status = "EXISTING_VERIFICATION_AND_DATABASE_CANDIDATE"
                    if sheet.get("candidate_origin") != origin:
                        updated = dict(sheet)
                        updated["candidate_origin"] = origin
                        verification_updates[record_id] = updated
        elif candidate:
            origin = sheet.get("candidate_origin") or "verification_csv"
            row_status = "EXISTING_DATABASE_CANDIDATE" if origin == "existing_database_pair" else "EXISTING_VERIFICATION_CSV_CANDIDATE"
            method = method or (sheet.get("generation_method") or "")
        else:
            source_candidate = (src.get("candidate_simplification") or "").strip()
            if source_candidate:
                candidate = source_candidate
                origin = "staged_source_candidate"
                method = src.get("simplified_provenance") or "staged_source_candidate"
                row_status = "EXISTING_STAGED_CANDIDATE"
            elif ready and do_generate:
                generation_attempts += 1
                try:
                    generated = generate(src["original"], src["language"], src)
                    candidate = (generated or "").strip()
                    checks = compare(src["original"], candidate, src["language"]) if candidate and candidate != "CANNOT_SIMPLIFY" else None
                    if not candidate or candidate == "CANNOT_SIMPLIFY" or checks["surface_identical"]:
                        generation_failures += 1
                        candidate = ""
                        row_status = "GENERATION_DECLINED_OR_UNCHANGED"
                        error = "Provider declined, returned empty text, or made no simplification; no candidate accepted."
                    elif checks["language"]["status"] == "LANGUAGE_MISMATCH_SUSPECTED":
                        generation_failures += 1
                        candidate = ""
                        row_status = "GENERATION_LANGUAGE_MISMATCH"
                        error = "Output language/script did not match the source; candidate excluded."
                    else:
                        origin = "generated_this_batch"
                        method = model
                        row_status = "GENERATED_THIS_BATCH"
                        updated = dict(sheet)
                        updated["simplified_candidate"] = candidate
                        updated["machine_candidate_status"] = "GENERATED_THIS_BATCH"
                        updated["simplification_provenance"] = f"machine_generated_unverified:{model}"
                        updated["verification_blocker"] = ""
                        updated["candidate_sync_note"] = "Generated in this batch; candidate remains unverified and PENDING."
                        verification_updates[record_id] = updated
                        source_for_import = {
                            "record_id": record_id, "source_name": src["source_name"], "source_url": src["source_url"],
                            "language": src["language"], "domain": domain,
                            "group_key": record_id, "original": src["original"], "simplified": candidate,
                            "generation_method": model, "license": src.get("license", ""),
                            "license_status": src.get("license_status", ""), "attribution": src.get("attribution", ""),
                            "document_id": src.get("document_id", ""), "source_sha256": src.get("source_sha256", ""),
                            "original_sha256": src["original_sha256"], "source_page": src.get("source_page", ""),
                            "section_number": src.get("section_number", ""), "translation_of": src.get("translation_of", ""),
                            "license_evidence_url": src.get("license_evidence_url", ""),
                            "source_language_status": src.get("source_language_status", ""),
                        }
                        required_import_fields = {
                            "source_name": src.get("source_name"), "source_url": src.get("source_url"),
                            "language": src.get("language"), "domain": domain, "group_key": record_id,
                            "generation_method": model, "license": src.get("license"),
                            "license_status": src.get("license_status"), "attribution": src.get("attribution"),
                            "original_sha256": src.get("original_sha256"),
                        }
                        missing_import_fields = [key for key, value in required_import_fields.items() if not str(value or "").strip()]
                        if src.get("license_status") != "reviewed_approved":
                            missing_import_fields.append("license_status=reviewed_approved")
                        if not missing_import_fields:
                            import_rows.append(source_for_import)
                        else:
                            import_blocker = "Required import metadata missing/unapproved: " + ", ".join(missing_import_fields)
                            import_metadata_blockers.append({"record_id": record_id, "missing": import_blocker})
                except Exception as exc:
                    generation_failures += 1
                    row_status = "GENERATION_FAILED"
                    error = f"Provider call failed: {type(exc).__name__}: {str(exc)[:220]}"
                    candidate = ""
            else:
                row_status = "CANDIDATE_NOT_GENERATED_PROVIDER_BLOCKED"
                error = blocker or "No reliable provider was available."

        if candidate:
            checks = compare(src["original"], candidate, src["language"])
            decision = "NEEDS HUMAN REVIEW"
            explanation = (
                ("Existing candidate has surface markers requiring review. " if any(
                    x.get("status") == "DIFFERENCE_DETECTED"
                    for x in [*checks["invariants"].values(), checks["dates_amounts_numbers"], checks["sections_citations"], checks["parties_entities"]]
                ) else "No listed marker difference was detected. ")
                + "Automated surface checks cannot establish legal meaning preservation; reviewer must assess the full text."
            )
        else:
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
            decision = "CANDIDATE NOT GENERATED" if not row_status.startswith("CONFLICT") else "NEEDS HUMAN REVIEW"
            explanation = error or "Simplified candidate is unavailable; meaning preservation cannot be assessed."

        status = sheet.get("human_verification_status") or "PENDING"
        human_verified = (
            status in {"HUMAN_VERIFIED", "HUMAN_FAILED", "NEEDS HUMAN REVIEW"}
            and sheet.get("reviewer_decision") in {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}
            and bool((sheet.get("reviewer_id") or "").strip())
            and bool((sheet.get("verification_timestamp") or "").strip())
        )
        human_pending += not human_verified
        retained_review_fields += bool((sheet.get("reviewer_decision") or "").strip())
        record = {
            "batch_position": position,
            "record_id": record_id,
            "language": src["language"],
            "document_title": src.get("document_title", ""),
            "source_name": src.get("source_name", ""),
            "source_url": src.get("source_url", ""),
            "source_file": src.get("source_file", ""),
            "source_page": src.get("source_page", ""),
            "section_number": src.get("section_number") or src.get("paragraph_number", ""),
            "translation_of": src.get("translation_of", ""),
            "license": src.get("license", ""),
            "license_status": src.get("license_status", ""),
            "attribution": src.get("attribution", ""),
            "legal_domain": domain or "",
            "legal_domain_status": "FROM_EXISTING_DATABASE_PAIR" if domain else "NOT_RECORDED_IN_SOURCE",
            "original": src["original"],
            "original_sha256": src["original_sha256"],
            "source_sha256": src["source_sha256"],
            "simplified_candidate": candidate,
            "candidate_origin": origin,
            "generation_method": method,
            "candidate_generation_status": row_status,
            "existing_database_pair_id": db_item["id"] if db_item else "",
            "existing_database_pair_status": db_item["status"] if db_item else "",
            "existing_database_annotation_count": db_item["annotation_count"] if db_item else 0,
            "automated_suggested_decision": decision,
            "automated_suggestion_explanation": explanation,
            "automated_checks_json": json.dumps(checks, ensure_ascii=False, sort_keys=True),
            "candidate_database_importable": (
                "ALREADY_IN_DATABASE — DO NOT REIMPORT" if db_item else
                "READY_FOR_API_IMPORT" if row_status == "GENERATED_THIS_BATCH" and not import_blocker else
                "BLOCKED — REQUIRED SOURCE METADATA/APPROVED LICENSE MISSING" if row_status == "GENERATED_THIS_BATCH" else "NO"
            ),
            "candidate_import_blocker": import_blocker,
            "human_verification_status": status,
            "prior_reviewer_decision": sheet.get("reviewer_decision", ""),
            "human_verified": "YES" if human_verified else "NO",
        }
        batch_rows.append(record)
        decision_counts[decision] += 1
        status_counts[row_status] += 1

    # Apply only candidate fields to the verification CSV. Preserve every review field verbatim.
    if verification_updates:
        backup = verification_path.with_suffix(verification_path.suffix + ".pre_batch_backup")
        if not backup.exists():
            backup.write_bytes(verification_path.read_bytes())
        new_fields = list(verification_fields)
        for key in ("candidate_database_pair_id", "candidate_database_pair_status", "candidate_database_annotation_count", "candidate_sync_note", "prior_verification_reason", "candidate_origin", "legal_domain", "legal_domain_status"):
            if key not in new_fields:
                new_fields.append(key)
        human_before = {rid: {k: verification[rid].get(k, "") for k in HUMAN_FIELDS} for rid in verification}
        for rid, update in verification_updates.items():
            verification[rid].update(update)
        for rid, row in verification.items():
            if {k: row.get(k, "") for k in HUMAN_FIELDS} != human_before[rid]:
                raise ValueError(f"Human review history changed while syncing {rid}")
            if sha(row["original_clause"]) != row["original_sha256"]:
                raise ValueError(f"Original text/hash changed while syncing {rid}")
        _atomic_csv(verification_path, new_fields, verification_rows)

    if out_dir is None:
        out_dir = ROOT / "data/candidates/batches"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"batch_{start:03d}_{end:03d}"
    batch_csv = out_dir / f"{stem}_candidate_review.csv"
    batch_json = out_dir / f"{stem}_candidate_review.json"
    import_csv = out_dir / f"{stem}_new_candidate_import.csv"
    _atomic_csv(batch_csv, BATCH_FIELDS, batch_rows)
    _atomic_csv(import_csv, IMPORT_FIELDS, import_rows)
    generated = sum(r["candidate_generation_status"] == "GENERATED_THIS_BATCH" for r in batch_rows)
    reused = sum(r["candidate_generation_status"] in {"EXISTING_DATABASE_CANDIDATE", "EXISTING_VERIFICATION_AND_DATABASE_CANDIDATE", "EXISTING_VERIFICATION_CSV_CANDIDATE", "EXISTING_STAGED_CANDIDATE"} for r in batch_rows)
    report = {
        "batch_id": stem,
        "source_range_1_based": {"start": start, "end": end, "rows": len(selected)},
        "dataset_total": len(source_rows),
        "language_distribution": dict(Counter(r["language"] for r in batch_rows)),
        "provider": {"name": provider_settings["provider"],
                     "configured": bool(provider_settings["base_url"] and model and (provider_settings["provider"] != "groq" or provider_settings["api_key"])), "model": model or None,
                     "quality_gate_passed": ready, "quality_gate_reason": gate_reason,
                     "generation_attempts": generation_attempts, "generation_failures": generation_failures},
        "candidate_counts": {"reused_existing": reused, "generated_this_batch": generated,
                              "candidate_not_generated": sum(not r["simplified_candidate"] for r in batch_rows),
                              "available_for_automated_checks": sum(bool(r["simplified_candidate"]) for r in batch_rows)},
        "automated_suggested_decisions": dict(decision_counts),
        "candidate_record_statuses": dict(status_counts),
        "database": {"read_only": True, "new_pairs_imported": 0,
                     "existing_batch_pairs": sum(bool(r["existing_database_pair_id"]) for r in batch_rows),
                     "existing_annotation_submissions_preserved": sum(int(r["existing_database_annotation_count"] or 0) for r in batch_rows),
                     "new_candidate_import_csv_rows": len(import_rows),
                     "conflicts": conflicts, "new_candidate_import_metadata_blockers": import_metadata_blockers},
        "human_verification": {"rows_still_pending_or_unverified": human_pending,
                               "preexisting_decision_fields_preserved": retained_review_fields,
                               "human_fields_modified": False,
                               "valid_human_verifications": sum(r["human_verified"] == "YES" for r in batch_rows)},
        "integrity": {"originals_modified": 0,
                      "original_hashes_match": sum(sha(r["original"]) == r["original_sha256"] for r in batch_rows),
                      "source_pdfs_checked": len({r["source_file"] for r in batch_rows}),
                      "source_pdf_hashes_match": len(batch_rows)},
        "files": {
            "batch_csv": str(batch_csv.relative_to(ROOT)) if batch_csv.is_relative_to(ROOT) else str(batch_csv),
            "batch_json": str(batch_json.relative_to(ROOT)) if batch_json.is_relative_to(ROOT) else str(batch_json),
            "new_candidate_import_csv": str(import_csv.relative_to(ROOT)) if import_csv.is_relative_to(ROOT) else str(import_csv),
            "human_verification_csv": str(verification_path.relative_to(ROOT)) if verification_path.is_relative_to(ROOT) else str(verification_path),
        },
        "limitations": [
            "Existing database candidates are reported as pre-existing machine candidates; they were not generated in this batch.",
            "Automated lexical/legal-marker checks are heuristics and never establish legal equivalence.",
            "No candidate is marked human-verified by this processor.",
        ],
        "records": batch_rows,
    }
    batch_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=1, help="1-based first source record (default 1)")
    parser.add_argument("--size", type=int, default=100, help="Batch size, maximum 100")
    parser.add_argument("--quality-gate-report", type=Path)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data/candidates/batches")
    parser.add_argument("--no-generate", action="store_true", help="Report/reuse candidates without provider calls")
    args = parser.parse_args()
    print(json.dumps(run_batch(start=args.start, size=args.size, gate_path=args.quality_gate_report,
                               out_dir=args.out_dir, do_generate=not args.no_generate), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
