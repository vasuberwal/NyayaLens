#!/usr/bin/env python3
"""Run a read-only 5-English/5-Hindi Groq pilot on the established test set.

Requires GROQ_API_KEY and GROQ_MODEL. Writes only a pilot report; never writes
source records, verification decisions, annotations, or the database.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.automated_candidate_review import compare
from ml.groq_connectivity_test import API_BASE, redact
from ml.provider_settings import GROQ_DEFAULT_MODEL


def chat_request(key: str, payload: dict, timeout: int) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        API_BASE + "/chat/completions", data=data,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": "NyayaLens/0.1 (legal text research prototype)"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = redact(exc.read(8192).decode("utf-8", errors="replace"), key)
        raise RuntimeError(f"Groq returned HTTP {exc.code}: {body}") from None

PILOT_INPUT = ROOT / "reports/tiny_aya_fire_10_clause_test.json"
SOURCE_JSONL = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
DEFAULT_REPORT = ROOT / "reports/groq_10_clause_pilot.json"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def classify(original: str, candidate: str, language: str) -> tuple[str, dict]:
    """Conservative automatic screen; PASS never means human/legal approval."""
    candidate = candidate.strip()
    if not candidate or candidate == "CANNOT_SIMPLIFY":
        return "FAIL", {"reason": "empty or provider-declined output"}
    checks = compare(original, candidate, language)
    if checks["language"]["status"] == "LANGUAGE_MISMATCH_SUSPECTED":
        return "FAIL", checks
    if checks["surface_identical"]:
        return "FAIL", checks
    relevant = [*checks["invariants"].values(), checks["dates_amounts_numbers"], checks["sections_citations"]]
    if language == "English":
        relevant.append(checks["parties_entities"])
    if any(item.get("status") == "DIFFERENCE_DETECTED" for item in relevant):
        return "NEEDS HUMAN REVIEW", checks
    return "PASS", checks


def chat(model: str, key: str, original: str, language: str, timeout: int) -> str:
    if language == "Hindi":
        system = "आप हिंदी कानूनी पाठ को सरल हिंदी में लिखने का मसौदा तैयार करते हैं। अधिकार, दायित्व, अनुमति, निषेध, शर्तें, अपवाद, तारीखें, रकम, नाम, धाराएँ और कानूनी प्रभाव ज्यों के त्यों रखें। कोई तथ्य न जोड़ें। असुरक्षित हो तो ठीक CANNOT_SIMPLIFY लिखें। केवल मसौदा दें।"
        user = "इस अंश को सरल हिंदी में लिखें और उसका कानूनी अर्थ न बदलें:\n\n" + original
    else:
        system = "Draft a plain-English simplification of a legal clause. Preserve every party, right, duty, permission, prohibition, condition, exception, date, amount, citation, and legal effect. Add no facts. If unsafe, return exactly CANNOT_SIMPLIFY. Return only the draft."
        user = "Simplify this legal clause in English without changing its legal meaning:\n\n" + original
    result = chat_request(key, {
        "model": model, "temperature": 0, "max_tokens": 1200,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }, timeout=timeout)
    return str(result["choices"][0]["message"]["content"]).strip()


def run(report_path: Path = DEFAULT_REPORT, timeout: int = 90) -> dict:
    key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", GROQ_DEFAULT_MODEL).strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set in this process environment")
    if not model:
        raise RuntimeError("GROQ_MODEL is not set; provider settings have no Groq model selection")
    pilot = json.loads(PILOT_INPUT.read_text(encoding="utf-8"))
    source_rows = [json.loads(line) for line in SOURCE_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
    source = {r["record_id"]: r for r in source_rows}
    samples = [r for r in pilot.get("records", []) if r.get("language") in {"English", "Hindi"}]
    samples = [r for language in ("English", "Hindi") for r in samples if r["language"] == language][:10]
    if Counter(r["language"] for r in samples) != {"English": 5, "Hindi": 5}:
        raise ValueError("Existing pilot set must contain exactly 5 English and 5 Hindi source clauses")

    results = []
    original_hashes_match = 0
    for row in samples:
        rid = row["record_id"]
        source_row = source.get(rid)
        if not source_row or source_row["original"] != row["original"] or sha(row["original"]) != row["original_sha256"]:
            raise ValueError(f"Pilot original/source hash validation failed for {rid}; no generation performed")
        source_pdf = (ROOT / source_row["source_file"]).resolve()
        actual_source_hash = hashlib.sha256(source_pdf.read_bytes()).hexdigest() if source_pdf.is_file() else ""
        if not actual_source_hash or actual_source_hash != source_row.get("source_sha256"):
            raise ValueError(f"Pilot source PDF hash validation failed for {rid}; no generation performed")
        original_hashes_match += 1
        output = chat(model, key, row["original"], row["language"], timeout)
        decision, checks = classify(row["original"], output, row["language"])
        results.append({
            "record_id": rid, "language": row["language"], "source_url": row["source_url"],
            "source_title": row.get("document_title", ""), "source_page": row.get("source_page", ""),
            "source_sha256": actual_source_hash,
            "original": row["original"], "original_sha256": row["original_sha256"],
            "simplified_candidate": output, "candidate_provenance": "machine_generated_unverified:groq",
            "model": model, "automated_screen_status": decision, "checks": checks,
            "human_verified": False,
            "note": "Automated surface/language screening only. PASS is not legal equivalence or human validation.",
        })
    by_language = {}
    gates = {}
    for language in ("English", "Hindi"):
        subset = [r for r in results if r["language"] == language]
        counts = Counter(r["automated_screen_status"] for r in subset)
        by_language[language] = {k: counts.get(k, 0) for k in ("PASS", "FAIL", "NEEDS HUMAN REVIEW")}
        gates[language] = (
            "FAIL" if counts.get("FAIL") else
            "PASS" if len(subset) == 5 and counts.get("PASS") == 5 else
            "NEEDS HUMAN REVIEW"
        )
    report = {
        "model": model, "provider": "Groq", "endpoint": API_BASE,
        "samples_by_language": {"English": 5, "Hindi": 5},
        "language_quality_gate": gates, "results_by_language": by_language,
        "original_hashes_match": original_hashes_match, "originals_modified": 0,
        "production_database_modified": False, "human_annotations_created": 0,
        "bulk_generation_performed": False, "records": results,
        "limitations": ["Automated lexical markers and script checks do not prove semantic or legal preservation.",
                        "No output is human-verified; even a PASS is a narrow automated screen only."],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()
    try:
        report = run(args.out, args.timeout)
    except Exception as exc:
        # The exception messages intentionally contain no request headers or key.
        print(json.dumps({"ok": False, "blocker": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({k: report[k] for k in ("model", "results_by_language", "language_quality_gate", "original_hashes_match", "originals_modified", "production_database_modified", "human_annotations_created", "bulk_generation_performed")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
