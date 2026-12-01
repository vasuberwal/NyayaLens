"""Staged, resumable preparation and bulk verification for NyayaLens.

This script never invents source text or human labels. Collection input is a
source-reviewed JSONL manifest; simplification uses a local Ollama endpoint.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("English", "Hindi")
REQUIRED = {
    "record_id", "source_name", "source_url", "act_name", "section_number",
    "source_page", "language", "domain", "license", "license_status",
    "license_evidence_url", "source_file", "source_sha256", "group_key", "original",
}
FEATURES = {
    "English": {
        "obligation_permission": r"\b(?:shall|must|may|can|is entitled to|is required to)\b",
        "negation_prohibition": r"\b(?:not|no|never|shall not|must not|may not|prohibited)\b",
        "conditions_exceptions": r"\b(?:if|unless|except|provided that|subject to|notwithstanding)\b",
        "time_amount": r"\b\d[\d,.]*\b|\b(?:day|days|month|months|year|years)\b",
    },
    "Hindi": {
        "obligation_permission": r"(?:होगा|होगी|होंगे|करेगा|करेंगे|कर सकेगा|कर सकती है|अधिकार है|अनुमति)",
        "negation_prohibition": r"(?:नहीं|निषिद्ध|प्रतिषिद्ध|वर्जित)",
        "conditions_exceptions": r"(?:यदि|जब तक|सिवाय|परंतु|बशर्ते|के अधीन|के अतिरिक्त)",
        "time_amount": r"[०-९0-9][०-९0-9,.]*|(?:दिन|महीने|मास|वर्ष|रुपए|रुपये)",
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold(), flags=re.UNICODE)


def resolve(path: str | Path) -> Path:
    p = Path(path).expanduser()
    return p if p.is_absolute() else ROOT / p


def read_jsonl(path: Path, repair_trailing: bool = False) -> list[dict]:
    raw = path.read_bytes()
    if repair_trailing and raw and not raw.endswith(b"\n"):
        cut = raw.rfind(b"\n")
        raw = raw[: cut + 1] if cut >= 0 else b""
        path.write_bytes(raw)
    rows = []
    for line_no, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except Exception as exc:
            raise ValueError(f"{path}:{line_no}: malformed JSONL row: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_no}: row must be a JSON object")
        rows.append(row)
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def export_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def download_sources(args) -> int:
    """Resumably fetch only individually approved source documents."""
    manifest = read_jsonl(resolve(args.manifest))
    report_path = resolve(args.report)
    prior_path = report_path.with_suffix(".jsonl")
    prior = read_jsonl(prior_path, repair_trailing=True) if prior_path.exists() else []
    done = {r.get("document_id"): r for r in prior if r.get("status") == "downloaded"}
    results = dict(done)
    needed = {"document_id", "source_name", "source_url", "download_url", "source_file", "language", "license", "license_status", "license_evidence_url"}
    for row in manifest:
        did = row.get("document_id")
        missing = sorted(needed - row.keys())
        if not row.get("document_title") and not row.get("act_name"):
            missing.append("document_title_or_act_name")
        if missing:
            results[did or f"manifest-row-{len(results)+1}"] = {**row, "status": "FAIL", "reason": "missing fields: " + ", ".join(missing)}
            continue
        if row["license_status"] != "reviewed_approved":
            results[did] = {**row, "status": "NEEDS HUMAN REVIEW", "reason": "reuse terms not approved; download skipped"}
            continue
        if did in done and resolve(row["source_file"]).is_file():
            continue
        target = resolve(row["source_file"])
        part = target.with_suffix(target.suffix + ".part")
        target.parent.mkdir(parents=True, exist_ok=True)
        failure = None
        for attempt in range(1, args.retries + 1):
            try:
                offset = part.stat().st_size if part.exists() else 0
                curl = shutil_which("curl")
                if not curl:
                    raise RuntimeError("curl is required for resumable downloads and system TLS trust")
                command = [curl, "--fail", "--silent", "--show-error", "--location", "--max-time", str(args.timeout)]
                if offset:
                    command.extend(["--continue-at", "-"])
                command.extend(["--output", str(part), row["download_url"]])
                proc = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout + 15)
                if proc.returncode:
                    raise RuntimeError(proc.stderr.strip() or f"curl exited {proc.returncode}")
                with part.open("ab") as f:
                    f.flush()
                    os.fsync(f.fileno())
                digest = sha256_bytes(part.read_bytes())
                expected = row.get("expected_sha256") or row.get("source_sha256")
                if expected and digest != expected:
                    raise ValueError(f"sha256 mismatch: expected {expected}, got {digest}")
                part.replace(target)
                results[did] = {**row, "source_file": str(target), "source_sha256": digest, "status": "downloaded", "attempts": attempt}
                failure = None
                break
            except Exception as exc:
                failure = str(exc)
                if attempt < args.retries:
                    time.sleep(min(attempt * 2, 10))
        if failure:
            results[did] = {**row, "partial_file": str(part) if part.exists() else None, "status": "FAIL", "attempts": args.retries, "reason": failure, "resumable": True}
        write_jsonl(prior_path, list(results.values()))
    final = list(results.values())
    export_csv(report_path.with_suffix(".csv"), final)
    summary = {"documents": len(final), "downloaded": sum(r.get("status") == "downloaded" for r in final), "failed": sum(r.get("status") == "FAIL" for r in final), "needs_review": sum(r.get("status") == "NEEDS HUMAN REVIEW" for r in final), "record_report_jsonl": str(prior_path), "record_report_csv": str(report_path.with_suffix('.csv'))}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _source_check(row: dict) -> list[str]:
    errors = []
    if REQUIRED - row.keys():
        errors.append("missing_fields:" + ",".join(sorted(REQUIRED - row.keys())))
    if row.get("language") not in LANGS:
        errors.append("invalid_language")
    if row.get("license_status") != "reviewed_approved":
        errors.append("reuse_not_approved")
    if not str(row.get("source_url", "")).startswith("https://"):
        errors.append("invalid_source_url")
    if not str(row.get("license_evidence_url", "")).startswith("https://"):
        errors.append("missing_license_evidence_url")
    if not str(row.get("original", "")).strip():
        errors.append("empty_original")
    try:
        if int(row.get("source_page", 0)) < 1:
            errors.append("invalid_source_page")
    except (TypeError, ValueError):
        errors.append("invalid_source_page")
    try:
        source = resolve(row.get("source_file", ""))
        if not source.is_file():
            errors.append("source_file_missing")
        elif sha256_bytes(source.read_bytes()) != row.get("source_sha256"):
            errors.append("source_sha256_mismatch")
    except Exception:
        errors.append("source_file_unreadable")
    return errors


def collect(args) -> int:
    src, out = resolve(args.sources), resolve(args.out)
    incoming = read_jsonl(src)
    accepted, excluded = [], []
    seen_id, seen_text = set(), set()
    for row in incoming:
        problems = _source_check(row)
        rid = str(row.get("record_id", "")).strip()
        text_hash = sha256_bytes(norm(str(row.get("original", ""))).encode())
        if not rid:
            problems.append("missing_record_id")
        if rid in seen_id:
            problems.append("duplicate_record_id")
        if text_hash in seen_text:
            problems.append("duplicate_original_text")
        seen_id.add(rid)
        seen_text.add(text_hash)
        if problems:
            excluded.append({**row, "collection_status": "FAIL", "collection_reasons": sorted(set(problems))})
            continue
        row = dict(row)
        row["original_sha256"] = sha256_bytes(row["original"].encode("utf-8"))
        row["collection_status"] = "collected_pending_simplification"
        row["human_score"] = None
        row["annotator_id"] = None
        accepted.append(row)
    counts = Counter(r["language"] for r in accepted)
    if args.require_target and (len(accepted) != 300 or counts != {"English": 150, "Hindi": 150}):
        print(f"Target not reached: eligible {len(accepted)}; language counts {dict(counts)}. No generation or import performed.")
    write_jsonl(out, accepted)
    write_jsonl(out.with_name(out.stem + ".excluded.jsonl"), excluded)
    export_csv(out.with_suffix(".csv"), accepted)
    print(json.dumps({"source_rows": len(incoming), "eligible_collected": len(accepted), "excluded": len(excluded), "by_language": dict(counts), "target_complete": len(accepted) == 300 and counts == {"English": 150, "Hindi": 150}, "jsonl": str(out), "csv": str(out.with_suffix('.csv'))}, ensure_ascii=False, indent=2))
    return 0


def ollama_chat(base: str, model: str, language: str, original: str, timeout: int) -> str:
    if language == "Hindi":
        system = (
            "आप हिंदी कानूनी पाठ के सरल भाषा संपादक हैं। मूल कानूनी अर्थ, पक्षकार, अधिकार, "
            "कर्तव्य, अनुमति, निषेध, शर्त, अपवाद, तारीख, संख्या और कानूनी परिणाम बिल्कुल न बदलें। "
            "केवल एक सरल, संक्षिप्त देवनागरी हिंदी उपबंध दें। कोई अंग्रेज़ी, शीर्षक, टिप्पणी, "
            "विश्लेषण या अतिरिक्त तथ्य न लिखें। यदि सुरक्षित रूप से सरल न कर सकें तो केवल "
            "CANNOT_SIMPLIFY लिखें।"
        )
        user = "मूल अर्थ और सभी कानूनी प्रभाव ज्यों के त्यों रखें। कठिन शब्दों को सरल करें, लेकिन कोई कानूनी पद या शर्त न हटाएँ। केवल अंतिम सरल हिंदी पाठ दें।\n\n" + original
        options = {"temperature": 0, "top_p": 0.8, "top_k": 30, "repeat_penalty": 1.05, "num_predict": 400, "seed": 42}
    else:
        system = "You draft a plain-language candidate for legal research, not legal advice. Preserve every party, right, duty, permission, prohibition, condition, exception, date, deadline, amount, and legal effect. Do not add or remove a legal rule. Return only the candidate in the same language. If a faithful simplification is unsafe, return exactly CANNOT_SIMPLIFY."
        user = f"Rewrite this English legal provision in simpler English without changing meaning. Return only the candidate.\n\n{original}"
        options = {"temperature": 0, "top_p": 0.8, "top_k": 30, "repeat_penalty": 1.05, "num_predict": 400, "seed": 42}
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "options": options,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(base.rstrip("/") + "/api/chat", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.load(response)
    return str(result.get("message", {}).get("content", "")).strip()


def output_script_mismatch(language: str, text: str) -> bool:
    """Conservative script check to catch cross-language generation (not semantic validation)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return True
    devanagari = sum("\u0900" <= c <= "\u097f" for c in letters)
    ratio = devanagari / len(letters)
    return ratio < 0.35 if language == "Hindi" else ratio > 0.35


def candidate_looks_incomplete(text: str) -> bool:
    return not bool(re.search(r"(?:[.!?।॥]|CANNOT_SIMPLIFY)\s*[\"'”’\])}]*$", text.strip()))


def smoke_test(args) -> int:
    pilot = resolve(args.pilot)
    records = read_jsonl(pilot)
    chosen = []
    for language, provision in (("English", "9"), ("Hindi", "7")):
        row = next((r for r in records if r.get("language") == language and str(r.get("provision_number")) == provision), None)
        if not row:
            raise SystemExit(f"Pilot sample not found: {language} provision {provision}")
        chosen.append(row)
    base = os.environ.get("NYAYALENS_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    model = args.model or os.environ.get("NYAYALENS_OLLAMA_MODEL", "qwen3:1.7b")
    output = []
    for row in chosen:
        started = time.perf_counter()
        candidate = ollama_chat(base, model, row["language"], row["original_clause"], args.timeout)
        marker_changes = []
        for category, pattern in FEATURES[row["language"]].items():
            before = Counter(m.group(0).casefold() for m in re.finditer(pattern, row["original_clause"], re.I))
            after = Counter(m.group(0).casefold() for m in re.finditer(pattern, candidate, re.I))
            if before != after:
                marker_changes.append(category)
        language_mismatch = output_script_mismatch(row["language"], candidate)
        if language_mismatch:
            marker_changes.append("output_language_or_script_mismatch")
        output.append({"record_id": row["pair_id"], "language": row["language"], "provision_number": row["provision_number"],
                       "source_url": row["source_url"], "original": row["original_clause"], "simplified": candidate,
                       "provenance": "local_model_smoke_test_only; not a dataset record", "model": model,
                       "generation_method": "Ollama local /api/chat; temperature=0; think=false",
                       "elapsed_seconds": round(time.perf_counter() - started, 2),
                       "marker_difference_flags": marker_changes,
                       "language_script_mismatch": language_mismatch,
                       "human_score": None, "annotator_id": None,
                       "interpretation": "Output is a machine candidate; marker check is heuristic and legal equivalence is unverified."})
    out = resolve(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"model": model, "endpoint": base, "samples": output}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"model": model, "samples_tested": len(output), "report": str(out), "marker_flags": {r['record_id']: r['marker_difference_flags'] for r in output}}, ensure_ascii=False, indent=2))
    return 0


def simplify(args) -> int:
    src, out = resolve(args.sources), resolve(args.out)
    rows = read_jsonl(src)
    counts = Counter(r.get("language") for r in rows if r.get("collection_status", "collected_pending_simplification").startswith("collected"))
    if not args.allow_partial and (len(rows) != 300 or counts != {"English": 150, "Hindi": 150}):
        raise SystemExit(f"Refusing production generation: need 300 approved source rows (150 per language); found {len(rows)} {dict(counts)}")
    prior = read_jsonl(out, repair_trailing=True) if out.exists() else []
    by_id = {}
    for old in prior:
        rid = old.get("record_id")
        if rid in by_id:
            raise SystemExit(f"Duplicate existing output record_id: {rid}")
        by_id[rid] = old
    failures = out.with_name(out.stem + ".failures.jsonl")
    base = os.environ.get("NYAYALENS_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    model = args.model or os.environ.get("NYAYALENS_OLLAMA_MODEL", "qwen3:1.7b")
    out.parent.mkdir(parents=True, exist_ok=True)
    failed = 0
    with out.open("a", encoding="utf-8") as stream:
        for row in rows:
            rid = row["record_id"]
            original_hash = sha256_bytes(row["original"].encode("utf-8"))
            if row.get("original_sha256", original_hash) != original_hash:
                raise SystemExit(f"Original changed after collection; refusing: {rid}")
            if rid in by_id:
                if by_id[rid].get("original_sha256") != original_hash:
                    raise SystemExit(f"Original differs from resumable output; refusing: {rid}")
                continue
            try:
                candidate = ollama_chat(base, model, row["language"], row["original"], args.timeout)
                if not candidate or candidate == "CANNOT_SIMPLIFY" or candidate == row["original"]:
                    raise ValueError("model declined, returned empty text, or made no change")
                language_mismatch = output_script_mismatch(row["language"], candidate)
                extra_text = bool(re.search(r"(?:मूल अर्थ|सभी कानूनी प्रभाव|अनावश्यक कठिन शब्द|legal meaning|original meaning)", candidate, re.I))
                if extra_text:
                    raise ValueError("model returned commentary instead of a standalone candidate")
                if candidate_looks_incomplete(candidate):
                    raise ValueError("model output does not end with sentence punctuation; possible truncation")
                result = {**row, "original": row["original"], "original_sha256": original_hash,
                          "simplified": candidate, "simplified_provenance": "machine_generated_local_llm",
                          "generation_method": "Ollama local /api/chat; temperature=0",
                          "model": model, "generated_at_unix": int(time.time()),
                          "human_score": None, "annotator_id": None,
                          "candidate_status": "needs_human_review_language_mismatch" if language_mismatch else "needs_bulk_verification",
                          "language_script_mismatch": language_mismatch,
                          "candidate_commentary_detected": extra_text}
                stream.write(json.dumps(result, ensure_ascii=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
                by_id[rid] = result
                print(f"generated {len(by_id)}/{len(rows)} {rid}")
            except Exception as exc:
                failed += 1
                with failures.open("a", encoding="utf-8") as ff:
                    ff.write(json.dumps({"record_id": rid, "error": str(exc)}, ensure_ascii=False) + "\n")
    complete = [by_id[r["record_id"]] for r in rows if r["record_id"] in by_id]
    export_csv(out.with_suffix(".csv"), complete)
    print(json.dumps({"input_records": len(rows), "generated_or_resumed": len(complete), "new_failures": failed, "complete": len(complete) == 300, "jsonl": str(out), "csv": str(out.with_suffix('.csv'))}, ensure_ascii=False, indent=2))
    return 0


def page_text(row: dict) -> tuple[str, str]:
    """Return page text and extraction method; OCR is fallback only."""
    try:
        import fitz
        path = resolve(row["source_file"])
        with fitz.open(path) as doc:
            idx = int(row["source_page"]) - 1
            if idx < 0 or idx >= len(doc):
                return "", "invalid_page"
            page = doc[idx]
            txt = page.get_text("text")
            if row.get("language") != "Hindi" or re.search(r"[\u0900-\u097f]", txt):
                if txt.strip():
                    return txt, "pymupdf_text_layer"
            if not shutil_which("tesseract"):
                return txt, "text_layer_unusable_ocr_missing"
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "hin", "--psm", "6"], input=pix.tobytes("png"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
            return proc.stdout.decode("utf-8", errors="replace"), "tesseract_hin_psm6"
    except Exception as exc:
        return "", "source_read_error:" + str(exc)


def shutil_which(name: str) -> str | None:
    from shutil import which
    return which(name)


def verify(args) -> int:
    src, out = resolve(args.sources), resolve(args.out)
    rows = read_jsonl(src)
    counts = Counter(r.get("language") for r in rows)
    if len(rows) != 300 or counts != {"English": 150, "Hindi": 150}:
        raise SystemExit(f"Bulk verification is gated on a complete set: expected 300 / 150 per language; found {len(rows)} {dict(counts)}")
    text_hashes = Counter(sha256_bytes(norm(str(r.get("original", ""))).encode()) for r in rows)
    source_hash_cache: dict[str, str] = {}
    reviewed = []
    for row in rows:
        fail, review, details = [], [], {}
        original = str(row.get("original", ""))
        candidate = str(row.get("simplified", ""))
        rid = row.get("record_id", "")
        expected_hash = row.get("original_sha256")
        if not original.strip() or not expected_hash or sha256_bytes(original.encode("utf-8")) != expected_hash:
            fail.append("original_missing_or_changed")
        if not candidate.strip() or row.get("simplified_provenance") != "machine_generated_local_llm":
            fail.append("simplification_missing_or_unlabeled")
        if output_script_mismatch(row.get("language", ""), candidate):
            fail.append("simplification_language_mismatch")
        if norm(original) == norm(candidate):
            fail.append("candidate_not_simplified")
        if re.search(r"(?:मूल अर्थ|सभी कानूनी प्रभाव|अनावश्यक कठिन शब्द|legal meaning|original meaning)", candidate, re.I):
            fail.append("candidate_contains_unrequested_commentary")
        if candidate_looks_incomplete(candidate):
            fail.append("candidate_incomplete_or_truncated")
        if row.get("license_status") != "reviewed_approved" or not row.get("license_evidence_url"):
            fail.append("source_reuse_not_approved")
        if text_hashes[sha256_bytes(norm(original).encode())] > 1:
            fail.append("exact_duplicate_original")
        src_path = str(resolve(row.get("source_file", "")))
        if src_path not in source_hash_cache:
            try:
                source_hash_cache[src_path] = sha256_bytes(Path(src_path).read_bytes())
            except Exception:
                source_hash_cache[src_path] = "MISSING"
        if source_hash_cache[src_path] != row.get("source_sha256"):
            fail.append("source_file_missing_or_hash_mismatch")
        source_txt, method = page_text(row)
        details["source_extraction_method"] = method
        if not source_txt:
            review.append("source_page_unreadable")
        elif norm(original) not in norm(source_txt):
            review.append("original_not_exactly_found_on_source_page")
        if source_txt:
            section = str(row.get("section_number", "")).strip()
            section_core = re.sub(r"[^0-9०-९]", "", section)
            if section and section_core and norm(section_core) not in norm(source_txt):
                review.append("section_reference_not_found_on_source_page")
        details["party_entity_change_check"] = "heuristic markers only; human review required for entity equivalence"
        for category, pattern in FEATURES[row.get("language", "English")].items():
            before = Counter(m.group(0).casefold() for m in re.finditer(pattern, original, re.I))
            after = Counter(m.group(0).casefold() for m in re.finditer(pattern, candidate, re.I))
            if before != after:
                review.append("changed_" + category)
                details.setdefault("changed_legal_markers", []).append(category)
        if row.get("language") not in LANGS:
            fail.append("invalid_language")
        near = []
        n0 = norm(original)
        for other in rows:
            if other is row or other.get("language") != row.get("language"):
                continue
            n1 = norm(str(other.get("original", "")))
            if min(len(n0), len(n1)) > 80 and difflib.SequenceMatcher(None, n0, n1).ratio() >= 0.94:
                near.append(other.get("record_id"))
        if near:
            review.append("near_duplicate_original")
            details["near_duplicate_record_ids"] = near
        status = "FAIL" if fail else "NEEDS HUMAN REVIEW" if review else "PASS"
        reviewed.append({**row, "verification_status": status, "verification_failures": sorted(set(fail)),
                         "verification_review_flags": sorted(set(review)), "verification_details": details,
                         "legal_correctness": "not established by automated verification; human review required",
                         "import_eligible": status == "PASS"})
    out.parent.mkdir(parents=True, exist_ok=True)
    write_jsonl(out.with_suffix(".jsonl"), reviewed)
    export_csv(out.with_suffix(".csv"), reviewed)
    summary = {"records": len(reviewed), "by_language": dict(counts), "statuses": dict(Counter(r["verification_status"] for r in reviewed)),
               "import_eligible": sum(r["import_eligible"] for r in reviewed),
               "human_scores_created": 0, "legal_correctness_claimed": False,
               "note": "PASS covers configured automated checks only; it does not establish legal equivalence.",
               "record_report_jsonl": str(out.with_suffix('.jsonl')), "record_report_csv": str(out.with_suffix('.csv'))}
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="resumably download source documents from an approved manifest")
    d.add_argument("--manifest", default="data/provenance/source_documents.jsonl")
    d.add_argument("--report", default="reports/source_downloads.json")
    d.add_argument("--retries", type=int, default=4)
    d.add_argument("--timeout", type=int, default=90)
    d.set_defaults(func=download_sources)
    c = sub.add_parser("collect", help="validate and stage source-reviewed clause JSONL")
    c.add_argument("--sources", default="data/candidates/source_clauses.jsonl")
    c.add_argument("--out", default="data/candidates/collected_300.jsonl")
    c.add_argument("--require-target", action="store_true", help="report incomplete target without simplifying")
    c.set_defaults(func=collect)
    g = sub.add_parser("simplify", help="resumably generate candidates with local Ollama")
    g.add_argument("--sources", default="data/candidates/collected_300.jsonl")
    g.add_argument("--out", default="data/candidates/simplified_300.jsonl")
    g.add_argument("--model", default=None)
    g.add_argument("--timeout", type=int, default=180)
    g.add_argument("--allow-partial", action="store_true", help="for the two-clause smoke check only")
    g.set_defaults(func=simplify)
    s = sub.add_parser("smoke", help="locally test one source-backed English and one Hindi pilot clause")
    s.add_argument("--pilot", default="data/acquisition/extracted/nyayalens_20_clause_pilot.jsonl")
    s.add_argument("--out", default="reports/local_llm_smoke_test.json")
    s.add_argument("--model", default=None)
    s.add_argument("--timeout", type=int, default=180)
    s.set_defaults(func=smoke_test)
    v = sub.add_parser("verify", help="one comprehensive per-record bulk verification pass")
    v.add_argument("--sources", default="data/candidates/simplified_300.jsonl")
    v.add_argument("--out", default="reports/bulk_verification.json")
    v.set_defaults(func=verify)
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
