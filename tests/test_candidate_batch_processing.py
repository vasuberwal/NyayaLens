import csv
import hashlib
import json
import sqlite3
from pathlib import Path

from ml.process_candidate_batch import run_batch


ROOT = Path(__file__).resolve().parents[1]


def test_batch_reuses_existing_pair_and_preserves_human_history_without_database_writes(tmp_path, monkeypatch):
    source_path = ROOT / "data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl"
    verification_path = ROOT / "data/verification/human_verification_template.csv"
    with verification_path.open(encoding="utf-8-sig", newline="") as fh:
        old_rows = list(csv.DictReader(fh))
    old_first = old_rows[0]
    source_rows = [json.loads(line) for line in source_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    first = source_rows[0]

    db_path = tmp_path / "test.sqlite3"
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE source_documents(id TEXT, title TEXT, language TEXT, sha256 TEXT, license TEXT);
        CREATE TABLE sentence_pairs(id TEXT, group_key TEXT, language TEXT, original TEXT, simplified TEXT,
            source_url TEXT, domain TEXT, source_document_id TEXT, provenance TEXT, status TEXT, created_at TEXT);
        CREATE TABLE annotations(id TEXT, pair_id TEXT);
    """)
    con.execute("INSERT INTO source_documents VALUES (?,?,?,?,?)", (
        "doc-1", first["source_name"], first["language"], first["source_sha256"], first["license"],
    ))
    con.execute("INSERT INTO sentence_pairs VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
        "pair-1", first["record_id"], first["language"], first["original"], "TEST CANDIDATE ONLY",
        first["source_url"], "civil_procedure", "doc-1",
        "machine_generated_unverified:test_fixture_only", "human_annotated", "2026-11-30T00:00:00+00:00",
    ))
    con.execute("INSERT INTO annotations VALUES ('ann-1','pair-1')")
    con.commit(); con.close()

    temp_verification = tmp_path / "verification.csv"
    with verification_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fixture_rows = list(reader)
        fixture_fields = list(reader.fieldnames or [])
    if "candidate_origin" not in fixture_fields:
        fixture_fields.append("candidate_origin")
    for row in fixture_rows:
        row["simplified_candidate"] = ""
        row["machine_candidate_status"] = ""
        row["candidate_origin"] = ""
    with temp_verification.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fixture_fields)
        writer.writeheader(); writer.writerows(fixture_rows)
    before_db = hashlib.sha256(db_path.read_bytes()).hexdigest()
    monkeypatch.delenv("NYAYALENS_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("NYAYALENS_LLM_MODEL", raising=False)
    out_dir = tmp_path / "batch"
    report = run_batch(
        source_path=source_path,
        verification_path=temp_verification,
        database_path=db_path,
        start=1,
        size=100,
        out_dir=out_dir,
    )
    after_db = hashlib.sha256(db_path.read_bytes()).hexdigest()
    assert before_db == after_db
    assert report["source_range_1_based"] == {"start": 1, "end": 100, "rows": 100}
    assert report["candidate_counts"]["reused_existing"] == 1
    assert report["candidate_counts"]["generated_this_batch"] == 0
    assert report["candidate_counts"]["candidate_not_generated"] == 99
    assert report["automated_suggested_decisions"]["NEEDS HUMAN REVIEW"] == 1
    assert report["automated_suggested_decisions"]["CANDIDATE NOT GENERATED"] == 99
    assert report["database"]["new_pairs_imported"] == 0
    assert report["human_verification"]["valid_human_verifications"] == 0
    with temp_verification.open(encoding="utf-8-sig", newline="") as fh:
        new_rows = list(csv.DictReader(fh))
    new_first = new_rows[0]
    for key in ("human_verification_status", "reviewer_decision", "reviewer_comments", "reviewer_id", "verification_timestamp"):
        assert new_first[key] == old_first[key]
    assert new_first["simplified_candidate"] == "TEST CANDIDATE ONLY"
    assert new_first["human_verification_status"] == "PENDING"
    assert new_first["candidate_database_pair_id"] == "pair-1"
    assert hashlib.sha256(new_first["original_clause"].encode()).hexdigest() == new_first["original_sha256"]
    with (out_dir / "batch_001_100_candidate_review.csv").open(encoding="utf-8-sig", newline="") as fh:
        batch_rows = list(csv.DictReader(fh))
    assert len(batch_rows) == 100
    with (out_dir / "batch_001_100_new_candidate_import.csv").open(encoding="utf-8-sig", newline="") as fh:
        import_rows = list(csv.DictReader(fh))
    assert import_rows == []
    batch_json = json.loads((out_dir / "batch_001_100_candidate_review.json").read_text(encoding="utf-8"))
    assert len(batch_json["records"]) == 100


def test_batch_size_is_capped_at_100():
    try:
        run_batch(size=101)
    except ValueError as exc:
        assert "maximum 100" in str(exc)
    else:
        raise AssertionError("batch size above 100 should be rejected")
