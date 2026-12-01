import hashlib
import json

import pytest

from ml.data import dataset_hash, read_gold
from ml.train import resolve_split


def gold_row(pair_id="p1", group_key="case1", **overrides):
    original = "The tenant shall give notice within 30 days."
    row = {
        "pair_id": pair_id,
        "original": original,
        "simplified": "The tenant must give notice within 30 days.",
        "language": "English",
        "domain": "contracts",
        "group_key": group_key,
        "group_level": "judgment",
        "gold_score": 8,
        "gold_score_scale": "1-10",
        "status": "adjudicated",
        "provenance": "machine_generated_unverified:candidate-reviewed-by-humans",
        "gold_label_source": "human_adjudication",
        "source_verified": True,
        "group_verified": True,
        "source_extraction_status": "VERIFIED",
        "original_sha256": hashlib.sha256(original.encode("utf8")).hexdigest(),
        "source_document_id": "document-1",
        "source_document_sha256": "a" * 64,
        "source_url": "https://example.test/judgment.pdf",
        "license": "CC BY 4.0",
        "license_status": "reviewed_approved",
        "adjudication_id": f"adj-{pair_id}",
        "independent_rater_count": 2,
        "source_verification_reviewer_id": "source-reviewer-test",
        "source_verification_timestamp": "2026-01-01T00:00:00+00:00",
        "group_verification_reviewer_id": "group-reviewer-test",
        "group_verification_timestamp": "2026-01-01T00:01:00+00:00",
        "reviewer_1_id": "reviewer-one-test",
        "reviewer_1_score": 8,
        "reviewer_1_timestamp": "2026-01-01T00:02:00+00:00",
        "reviewer_2_id": "reviewer-two-test",
        "reviewer_2_score": 8,
        "reviewer_2_timestamp": "2026-01-01T00:03:00+00:00",
        "adjudicator_id": "adjudicator-test",
        "adjudication_rationale": "Reviewed both independent ratings.",
        "adjudication_timestamp": "2026-01-01T00:04:00+00:00",
    }
    row.update(overrides)
    return row


def write_rows(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf8")


def test_gold_loader_requires_verified_adjudication_and_explicit_score_scale(tmp_path):
    path = tmp_path / "gold.jsonl"
    row = gold_row()
    write_rows(path, [row])
    assert read_gold(path)[0]["gold_score_scale"] == "1-10"

    row["independent_rater_count"] = 1
    write_rows(path, [row])
    with pytest.raises(ValueError, match="two independent raters"):
        read_gold(path)

    row = gold_row(group_level="paragraph")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="group_level"):
        read_gold(path)

    row = gold_row(source_verified=False)
    write_rows(path, [row])
    with pytest.raises(ValueError, match="not explicitly verified"):
        read_gold(path)

    row = gold_row(group_verified=False)
    write_rows(path, [row])
    with pytest.raises(ValueError, match="group is not explicitly verified"):
        read_gold(path)

    row = gold_row(source_extraction_status="NEEDS HUMAN REVIEW")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="source extraction is not human verified"):
        read_gold(path)

    row = gold_row(gold_score_scale="1-5")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="explicitly '1-10'"):
        read_gold(path)

    row = gold_row(gold_label_source="model_prediction")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="not sourced from human adjudication"):
        read_gold(path)

    row = gold_row(license_status="unknown")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="not reviewed_approved"):
        read_gold(path)


def test_gold_loader_rejects_changed_original_hash_and_duplicate_pairs(tmp_path):
    path = tmp_path / "gold.jsonl"
    row = gold_row(original_sha256="0" * 64)
    write_rows(path, [row])
    with pytest.raises(ValueError, match="does not match original_sha256"):
        read_gold(path)

    row1 = gold_row(pair_id="p1", group_key="case1")
    row2 = gold_row(pair_id="p2", group_key="case2")
    write_rows(path, [row1, row2])
    with pytest.raises(ValueError, match="duplicate normalized"):
        read_gold(path)


def test_gold_loader_requires_distinct_reviewers_and_independent_adjudicator(tmp_path):
    path = tmp_path / "gold.jsonl"
    row = gold_row(reviewer_2_id="reviewer-one-test")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="two distinct reviewer identities"):
        read_gold(path)

    row = gold_row(adjudicator_id="reviewer-two-test")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="adjudicator must be independent"):
        read_gold(path)

    row = gold_row(reviewer_1_timestamp="not-a-timestamp")
    write_rows(path, [row])
    with pytest.raises(ValueError, match="ISO timestamp with timezone"):
        read_gold(path)

    row = gold_row(gold_score=8.5)
    write_rows(path, [row])
    with pytest.raises(ValueError, match="must be an integer"):
        read_gold(path)


def test_split_manifest_requires_complete_unique_groups_and_matching_data_hash(tmp_path):
    rows = [gold_row(pair_id=f"p{i}", group_key=f"judgment-{i}") for i in range(1, 6)]
    manifest_path = tmp_path / "split.json"
    manifest = {
        "seed": 42,
        "data_sha256": dataset_hash(rows),
        "ids": {"train": ["p1", "p2", "p3"], "validation": ["p4"], "test": ["p5"]},
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf8")
    split = resolve_split(rows, manifest_path)
    assert [len(split[key]) for key in ("train", "validation", "test")] == [3, 1, 1]

    manifest["ids"]["test"] = ["p4"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises(ValueError, match="more than one partition"):
        resolve_split(rows, manifest_path)

    manifest["ids"] = {"train": ["p1", "p2"], "validation": ["p3"], "test": ["p4"]}
    manifest_path.write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises(ValueError, match="every supplied gold pair exactly once"):
        resolve_split(rows, manifest_path)

    manifest["data_sha256"] = "wrong"
    manifest_path.write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises(ValueError, match="dataset hash"):
        resolve_split(rows, manifest_path)
