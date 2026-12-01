"""Human-gold validation, grouped split manifests, and ordinal regression metrics."""
import hashlib
import json
import math
import unicodedata
from pathlib import Path

REQUIRED = {
    "pair_id", "original", "simplified", "language", "domain", "group_key",
    "group_level", "gold_score", "gold_score_scale", "status", "provenance",
    "source_verified", "original_sha256", "source_document_id", "source_document_sha256",
    "source_url", "license", "license_status", "adjudication_id",
    "independent_rater_count", "gold_label_source",
    "group_verified", "source_extraction_status",
    "source_verification_reviewer_id", "source_verification_timestamp",
    "group_verification_reviewer_id", "group_verification_timestamp",
    "reviewer_1_id", "reviewer_1_score", "reviewer_1_timestamp",
    "reviewer_2_id", "reviewer_2_score", "reviewer_2_timestamp",
    "adjudicator_id", "adjudication_rationale", "adjudication_timestamp",
}


def _timestamp_with_timezone(value):
    from datetime import datetime
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except (ValueError, TypeError):
        return False


def _normalized_pair(row):
    def normalize(value):
        return " ".join(unicodedata.normalize("NFC", value).casefold().split())

    return row["language"], normalize(row["original"]), normalize(row["simplified"])


def read_gold(path):
    rows = []
    for n, line in enumerate(Path(path).read_text(encoding="utf8").splitlines(), 1):
        if not line.strip():
            continue
        r = json.loads(line)
        missing = REQUIRED - set(r)
        if missing:
            raise ValueError(f"row {n} missing required columns: {sorted(missing)}")
        if r["status"] != "adjudicated" or str(r["provenance"]).startswith("synthetic_fixture"):
            raise ValueError(f"row {n} is not human adjudicated gold")
        if r["gold_label_source"] != "human_adjudication":
            raise ValueError(f"row {n} gold label is not sourced from human adjudication")
        if r["gold_score_scale"] != "1-10":
            raise ValueError(f"row {n} gold_score_scale must be explicitly '1-10'")
        score = r["gold_score"]
        if isinstance(score, bool) or not isinstance(score, int):
            raise ValueError(f"row {n} gold_score must be an integer on the 1–10 scale")
        if not 1 <= score <= 10:
            raise ValueError(f"row {n} score outside 1–10")
        if r["language"] not in {"English", "Hindi"}:
            raise ValueError(f"row {n} language must be English or Hindi")
        if r["group_level"] not in {"judgment", "document"}:
            raise ValueError(f"row {n} group_level must be judgment or document")
        if not isinstance(r["group_key"], str) or not r["group_key"].strip():
            raise ValueError(f"row {n} has no source group key")
        if not isinstance(r["original"], str) or not r["original"].strip():
            raise ValueError(f"row {n} has empty original text")
        if not isinstance(r["simplified"], str) or not r["simplified"].strip():
            raise ValueError(f"row {n} has empty simplified text")
        if not isinstance(r["domain"], str) or not r["domain"].strip():
            raise ValueError(f"row {n} has no legal domain")
        for field in ("source_document_id", "source_url", "license"):
            if not isinstance(r[field], str) or not r[field].strip():
                raise ValueError(f"row {n} has no {field}")
        if r["license_status"] != "reviewed_approved":
            raise ValueError(f"row {n} source reuse status is not reviewed_approved")
        if r["source_verified"] is not True:
            raise ValueError(f"row {n} source is not explicitly verified")
        if r["group_verified"] is not True:
            raise ValueError(f"row {n} judgment/document group is not explicitly verified")
        if r["source_extraction_status"] != "VERIFIED":
            raise ValueError(f"row {n} source extraction is not human verified")
        if not isinstance(r["adjudication_id"], str) or not r["adjudication_id"].strip():
            raise ValueError(f"row {n} has no adjudication reference")
        independent_raters = r["independent_rater_count"]
        if isinstance(independent_raters, bool) or not isinstance(independent_raters, int):
            raise ValueError(f"row {n} independent_rater_count must be an integer")
        if independent_raters < 2:
            raise ValueError(f"row {n} requires at least two independent raters")
        reviewer_ids = [str(r[field]).strip() for field in ("reviewer_1_id", "reviewer_2_id")]
        if not all(reviewer_ids) or reviewer_ids[0] == reviewer_ids[1]:
            raise ValueError(f"row {n} requires two distinct reviewer identities")
        if str(r["adjudicator_id"]).strip() in reviewer_ids:
            raise ValueError(f"row {n} adjudicator must be independent from both reviewers")
        for field in ("reviewer_1_score", "reviewer_2_score"):
            try:
                reviewer_score = int(r[field])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"row {n} {field} must be an integer 1–10") from exc
            if reviewer_score < 1 or reviewer_score > 10:
                raise ValueError(f"row {n} {field} must be an integer 1–10")
        for field in ("source_verification_timestamp", "group_verification_timestamp", "reviewer_1_timestamp", "reviewer_2_timestamp", "adjudication_timestamp"):
            if not _timestamp_with_timezone(r[field]):
                raise ValueError(f"row {n} {field} must be an ISO timestamp with timezone")
        for field in ("source_verification_reviewer_id", "group_verification_reviewer_id"):
            if not str(r[field]).strip():
                raise ValueError(f"row {n} {field} is required")
        if len(str(r["adjudication_rationale"]).strip()) < 5:
            raise ValueError(f"row {n} requires an adjudication rationale")
        if not isinstance(r["provenance"], str) or not r["provenance"].strip():
            raise ValueError(f"row {n} has no candidate generation provenance")
        expected_hash = hashlib.sha256(r["original"].encode("utf8")).hexdigest()
        if r["original_sha256"] != expected_hash:
            raise ValueError(f"row {n} original text does not match original_sha256")
        source_hash = r["source_document_sha256"]
        if not isinstance(source_hash, str) or len(source_hash) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in source_hash
        ):
            raise ValueError(f"row {n} has invalid source_document_sha256")
        rows.append(r)
    if not rows:
        raise ValueError("gold dataset is empty")
    ids = [r["pair_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate pair_id in gold dataset")
    pairs = [_normalized_pair(r) for r in rows]
    if len(pairs) != len(set(pairs)):
        raise ValueError("duplicate normalized original/simplified pair in gold dataset")
    group_levels = {}
    for row in rows:
        previous = group_levels.setdefault(row["group_key"], row["group_level"])
        if previous != row["group_level"]:
            raise ValueError("a source group has inconsistent group_level values")
    return rows
def dataset_hash(rows):
 encoded='\n'.join(json.dumps(r,sort_keys=True,ensure_ascii=False) for r in sorted(rows,key=lambda x:x['pair_id'])).encode()
 return hashlib.sha256(encoded).hexdigest()
def grouped_split(rows,seed=42,test_size=.2,val_size=.1):
 try:from sklearn.model_selection import GroupShuffleSplit
 except ImportError as e:raise RuntimeError('Install backend[ml] to generate grouped splits') from e
 groups=[r['group_key'] for r in rows]
 if len(set(groups))<5:raise ValueError('At least five independent source groups are required for a meaningful grouped split')
 first=GroupShuffleSplit(n_splits=1,test_size=test_size,random_state=seed)
 trainval_i,test_i=next(first.split(rows,groups=groups))
 trainval=[rows[i] for i in trainval_i];test=[rows[i] for i in test_i]
 val_fraction=val_size/(1-test_size)
 second=GroupShuffleSplit(n_splits=1,test_size=val_fraction,random_state=seed+1)
 tr_i,va_i=next(second.split(trainval,groups=[r['group_key'] for r in trainval]))
 train=[trainval[i] for i in tr_i];val=[trainval[i] for i in va_i]
 if not train or not val or not test:raise ValueError('Train, validation, and test partitions must all be non-empty')
 group_sets=[set(r['group_key'] for r in part) for part in (train,val,test)]
 if group_sets[0]&group_sets[1] or group_sets[0]&group_sets[2] or group_sets[1]&group_sets[2]:raise AssertionError('group leakage detected')
 return {'train':train,'validation':val,'test':test,'seed':seed,'data_sha256':dataset_hash(rows),'group_disjoint':True}
def domain_split(rows,test_domain,seed=42,val_size=.1):
 test=[r for r in rows if r['domain']==test_domain];trainval=[r for r in rows if r['domain']!=test_domain]
 if not test or not trainval:raise ValueError('Held-out and training domains must both contain human-gold rows')
 try:from sklearn.model_selection import GroupShuffleSplit
 except ImportError as e:raise RuntimeError('Install backend[ml]') from e
 if len({r['group_key'] for r in trainval})<3 or len({r['group_key'] for r in test})<1:raise ValueError('Insufficient independent groups for cross-domain evaluation')
 s=GroupShuffleSplit(n_splits=1,test_size=val_size,random_state=seed)
 tr_i,va_i=next(s.split(trainval,groups=[r['group_key'] for r in trainval]))
 train=[trainval[i] for i in tr_i];val=[trainval[i] for i in va_i]
 if not train or not val or not test:raise ValueError('Train, validation, and test partitions must all be non-empty')
 if {r['group_key'] for r in train+val}&{r['group_key'] for r in test}:raise ValueError('Source group leakage across domain split')
 return {'train':train,'validation':val,'test':test,'seed':seed,'data_sha256':dataset_hash(rows),'group_disjoint':True,'test_domain':test_domain,'train_domains':sorted({r['domain'] for r in train})}
def metrics(y,pred):
 try:
  from sklearn.metrics import mean_absolute_error,mean_squared_error
  from scipy.stats import pearsonr,spearmanr
  import numpy as np
 except ImportError as e:raise RuntimeError('Install backend[ml] for metric computation') from e
 pearson=float(pearsonr(y,pred).statistic) if len(y)>1 else None
 spear=float(spearmanr(y,pred).statistic) if len(y)>1 else None
 if pearson is not None and not math.isfinite(pearson):pearson=None
 if spear is not None and not math.isfinite(spear):spear=None
 return {'n':len(y),'pearson':pearson,'spearman':spear,'rmse':float(np.sqrt(mean_squared_error(y,pred))),'mae':float(mean_absolute_error(y,pred))}
