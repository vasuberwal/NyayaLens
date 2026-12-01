# NyayaLens XLM-R training readiness audit

**Audit date:** 1 December 2026  
**Scope:** existing repository, staged source inventory, human-verification CSV, read-only local SQLite database, ML scripts, model artifacts, and current test suite.  
**Decision:** supervised training and model integration were **not started**. The project has no eligible adjudicated gold labels.

## Executive result

The repository contains an XLM-R paired-regression model definition, split and metric helpers, a training CLI, evaluation scripts, and experiment workflows. These are research scaffolding, not a trained or validated model. The gold-data loader requires adjudicated records, and the current project contains **0 eligible adjudicated examples**. Training on the existing unadjudicated submissions or machine-generated candidates would violate the project’s stated data rules.

The local app continues to use the deterministic rule-based analyzer. The readiness endpoint reports `model_available: false`; the model listing has no active checkpoint. No model checkpoint files or completed experiment runs were found.

## Audited counts

| Artifact | Observed state |
|---|---:|
| Staged source extracts | 300: 150 English, 150 Hindi |
| Source extraction status | 300 `NEEDS HUMAN REVIEW` |
| Hindi source characterization | 150 official Hindi translations of English judgments; not Hindi-authored judgments |
| Legal-domain labels on staged sources | 0 populated |
| Human-verification CSV rows | 300; all `PENDING` |
| Candidate text available in verification CSV | 32: 24 English, 8 Hindi |
| Candidate text missing | 268 |
| Database sentence pairs | 32: 24 English, 8 Hindi |
| Database annotation submissions | 32 across 32 pairs, by one account recorded with the `admin` role |
| Independent annotator count represented | 1 |
| Adjudications | 0 |
| Eligible adjudicated gold examples | **0** |
| Repeat ratings | 0 |
| Completed experiment runs | 0 |
| XLM-R checkpoint | None found |
| Backend active XLM-R model | None; comparison API is the heuristic analyzer |

The database passed SQLite `PRAGMA integrity_check`. These counts were read-only. A role value of `admin` does not establish whether the submitter was or was not a human; it does establish that the available records do not represent independent annotators or adjudicated labels.

## Dataset and label findings

1. The 300-record source inventory is a balanced source-extract target, not 300 verified original–simplification pairs. Every staged source remains pending extraction review. Paragraph completeness, OCR/layout residue, provision boundaries, and standalone-clause suitability remain unresolved.
2. The 150 Hindi records are explicitly linked official translations of English judgments. They must remain labeled as translations and must not be counted as Hindi-authored judgments or as simplifications.
3. Only 32 candidate texts currently exist; they are marked machine-generated/unverified. The other 268 records have no candidate. Candidate provenance is not human-label provenance.
4. The 32 database pairs have 32 rating submissions from one account and no adjudication. The recorded language mix is 24 English and 8 Hindi. These are persisted submissions, but they are not independent, adjudicated training gold under the current protocol.
5. The current annotation UI uses three 1–5 dimensions (meaning preservation, readability, and legal correctness). The training target and `Adjudication.gold_score` use one 1–10 LMP score. Existing rows have legacy `score` values in the 3–5 range and do not supply a distinct adjudicated 1–10 target. **Do not scale or average these values automatically.** A scoring protocol must state how the single 1–10 LMP gold value is assigned; the three 1–5 dimensions may remain auxiliary outcomes.
6. The staged JSONL carries judgment/case linkage fields, but the database’s 32 current `group_key` values are paragraph-specific (for example, a case identifier with a page suffix). A split that treats these as independent groups does not establish judgment-level isolation, especially across an English judgment and its Hindi translation.

## Existing model and pipeline

- `ml/model.py` defines a paired-input `FacebookAI/xlm-roberta-base` encoder, dropout, and a scalar regression head mapped to 1–10.
- The initial `ml/data.py` audit found weak input validation. It has since been strengthened to require human-adjudication label provenance, adjudication and source-verification evidence, original-text and source-document hashes, approved license metadata and source URL/ID, two or more independent raters, explicit 1–10 score scale, judgment/document group level, nonempty domain/text, and duplicate ID/pair rejection.
- The initial `ml/train.py` lacked early stopping and resumability. It has since been updated with configurable epochs, batch size, learning rate, weight decay, max length, seed and patience; validation-RMSE early stopping; atomic epoch checkpoints including optimizer state; explicit resume-signature checks; and refusal to overwrite a nonempty output directory without resuming.
- The trainer now validates that a split manifest has a matching dataset hash, nonempty train/validation/test partitions, no duplicate/overlapping assignments, exact coverage of all supplied gold IDs, and group-disjoint partitions. These code paths have unit coverage. Actual transformer training, checkpoint resume with real weights, and tokenizer/model inference have not been run because no eligible gold, checkpoint, or optional ML dependencies are present.
- `ml/evaluate_run.py` implements a train-fitted TF-IDF baseline, optional LaBSE/MPNet similarity baselines, optional XLM-R checkpoint evaluation, subgroup metrics, and pair/group overlap checks. The group checks are only as valid as `group_key` supplied in the data.
- `ml/run_experiment.py` records pending states when gold/splits/checkpoints are absent. Fixture runs are diagnostics and are not research performance.
- `backend/app/main.py` reports no model available and returns no active XLM-R checkpoint. No XLM-R prediction service is integrated into the compare endpoint. Integration must follow successful training and held-out evaluation; it must not relabel heuristic output as an XLM-R prediction.
- The current `/api/v1/dataset/gold-export` route returns adjudicated rows, but it does not emit every strict training-contract field (including explicit source verification, exact original-text hash, judgment group level, adjudication ID, independent-rater count, human-label provenance, and declared score scale). Its output is therefore **not accepted directly** by the hardened loader. No endpoint should synthesize these attestations; an export workflow must populate them from verified provenance and audit records.
- The current Python environment has pytest and SQLAlchemy, but not `torch`, `transformers`, `scikit-learn`, or `scipy`. The optional `backend[ml]` extra declares those packages; it was not installed during this audit.

## Human work required before supervised training

1. **Verify sources and extracts.** Review the 300 source paragraphs against their exact PDF pages; preserve original wording and hashes. Confirm completeness, language labels, case IDs, and translation linkage. Keep exclusions and corrections in an audit trail rather than silently rewriting source text.
2. **Resolve candidates.** Generate or otherwise prepare one same-language candidate for each source eligible for study. Keep candidate provenance separate from human decisions. The existing 268 blank candidate fields cannot be rated for preservation.
3. **Obtain independent judgments.** The existing adjudication workflow requires at least two independent ratings for a pair before adjudication. The current data has one account and one rating per pair. A second independent reviewer is required under this protocol; a single annotator cannot create inter-annotator evidence.
4. **Resolve the target scale before exporting gold.** Retain the three 1–5 dimensions as separate ratings. Add/use a documented adjudicator-assigned `gold_score` in [1, 10] for LMP, with an agreed rubric. Do not copy the 1–5 meaning score into the 1–10 target or linearly rescale it without a predefined and justified protocol.
5. **Create case-level groups.** Define a stable group ID from the underlying judgment/document so all paragraphs and linked English/Hindi translations of the same judgment stay in one split. Do not use the current page-suffixed pair IDs as independent split groups.
6. **Ensure usable language/domain coverage.** The technical split helper requires at least five distinct groups overall, but that is only a code floor, not evidence of statistical adequacy. Collect enough independent gold groups in both languages for meaningful stratified test metrics. Legal-domain evaluation also requires reviewed domain labels; none exist on the staged 300 rows.

## Training and evaluation readiness

**Training decision:** blocked; no training command was run.  
**Evaluation decision:** no empirical metrics are available. Pearson, Spearman, RMSE, and MAE are not zero; they are unmeasured because no eligible locked test set exists.  
**Checkpoint location:** none. The intended output path is `models/nyayalens-xlmr-v1/` after a successful run.  
**API:** current legal comparison remains heuristic; do not claim XLM-R inference is available.

After the data gates and training-script completeness work are satisfied, the documented commands are:

```sh
cd /Users/vasuberwal/NyayaLens/backend
.venv/bin/pip install -e '.[ml]'
cd ..
backend/.venv/bin/python -m ml.make_splits \
  --gold data/exports/adjudicated_gold.jsonl \
  --out data/splits/locked_v1.json --seed 42
backend/.venv/bin/python -m ml.train \
  --gold data/exports/adjudicated_gold.jsonl \
  --split-manifest data/splits/locked_v1.json \
  --out models/nyayalens-xlmr-v1
backend/.venv/bin/python -m ml.evaluate_run \
  --train data/splits/locked_v1.train.jsonl \
  --test data/splits/locked_v1.test.jsonl \
  --checkpoint models/nyayalens-xlmr-v1 \
  --include-transformers --out reports/evaluation.json
```

These commands describe the prepared code path, not completed training. The actual source records still need human verification and candidate coverage; human gold must then satisfy the strict input contract above. The supplied `group_key` must truly identify the judgment/document and link translations. Install the optional ML dependencies, run the training and resume tests with a local or approved pretrained checkpoint, and keep the locked test partition untouched until final evaluation.

## Verification performed

- Read-only SQLite inspection and integrity check: passed.
- Source/verification sheet counts: 300 rows; 150/150 language split; 32 candidate text cells; 268 blank; all 300 pending.
- Database label audit: 32 annotation submissions; one account; zero adjudications; zero valid gold rows.
- Model artifact scan: no XLM-R checkpoint found.
- Runtime/API inspection: app is heuristic-only and model readiness reports unavailable.
- Existing automated test suite before the training-contract additions: **73 passed**, with one Starlette/httpx deprecation warning.
- Final post-change suite: **77 passed**, with the same Starlette/httpx deprecation warning. Added coverage for strict gold validation, exact source hash and duplicate-pair rejection, split-manifest coverage/group isolation, and truthful missing-checkpoint readiness.
- XLM-R model loading, tokenization, English/Hindi model prediction, and trained-checkpoint API integration were not run: no trained checkpoint or optional ML packages exist, and there is no active model prediction service. Existing English/Hindi tests exercise only the rule-based analyzer and are not XLM-R tests.
- No model packages were installed, no model was downloaded, no training or experiment was run, and no database/dataset record was modified.

## Follow-up implementation status (1 December 2026)

The score-scale and reviewer workflow was subsequently completed without creating human labels:

- Alembic migrations `0008_explicit_lmp_1_to_10_scale` through `0010_integer_adjudication_score` add explicit rating provenance, restore/names database constraints after SQLite batch migration, and enforce integer adjudicated LMP scores. Existing 32 submissions were preserved and tagged `LEGACY_1_5`; their values were not rescaled.
- The annotation UI/API/database now use integer LMP 1–10, while readability and legal-correctness remain separate 1–5 secondary ratings. Current agreement, repeat, and adjudication queues exclude legacy-scale rows.
- Adjudication requires two distinct current-scale reviewer accounts and a third researcher/admin account, with an explicit score and rationale. It is not averaged automatically.
- The model-gold loader and exporter require distinct reviewers, a separate adjudicator, timezone-bearing timestamps, source and group verification attribution, approved reuse status, candidate provenance, exact text hashes, and no duplicate pair/text. Blank/unverified rows are excluded.
- Generated `data/templates/dual_reviewer_annotation_300.csv`: 300 rows (150 English, 150 Hindi), 32 existing candidate texts, 268 candidate-not-generated rows; zero ratings and zero adjudications. Original text/hash checks passed.
- The current local SQLite database remains at 32 source documents, 32 pairs, 32 legacy submissions, 0 repeat ratings and 0 adjudications. No XLM-R checkpoint or empirical metrics exist.
- The full automated suite after these changes is recorded in `BUILD_STATUS.md`. A fresh SQLite migration-chain test covers the current Alembic head `0010_integer_adjudication_score`.

**Training remains blocked by human/data prerequisites, not by an automatic label-generation step.** All 300 source extracts still need human source verification; 268 need valid candidate text; the source judgment groups, license status and legal-domain labels need verification; eligible pairs then need two genuinely independent current-scale ratings and separate adjudication. No model was trained in this follow-up.
