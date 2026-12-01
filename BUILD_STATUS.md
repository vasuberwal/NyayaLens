# NyayaLens build status — 1 December 2026

## Human annotation and score protocol

- Annotation workflow requires two distinct authenticated reviewers per pair and a separate researcher/admin adjudicator. Adjudicator cannot be either primary reviewer; final LMP score is assigned with rationale, not auto-averaged.
- Meaning Preservation is the training target on an integer 1–10 scale. Readability and Legal Correctness are separate auxiliary 1–5 ratings and are not converted or averaged into LMP.
- Historical submissions are preserved and tagged `LEGACY_1_5`; they are excluded from current-scale agreement, repeat-rating, adjudication and training eligibility.
- The UI displays 1–10 LMP, separate 1–5 auxiliary scales, critical-error categories, the two-reviewer queue and a distinct adjudication form. The API and database enforce score ranges and explicit scale values.
- CSV template: `data/templates/dual_reviewer_annotation_300.csv` (300 rows, 150 English and 150 Hindi). Source text and hashes were checked against staged inputs. Existing candidates: 32. Candidate missing: 268. All human/source/group verification and adjudication fields remain blank/pending.
- Gold exporter enforces candidate availability, human source and group verification with reviewer/timestamp, approved license, exact original hash, provenance, two distinct reviewers/timestamps/scores, an independent adjudicator/timestamp/rationale, nonduplicate records and strict training schema. Exclusions are emitted with reasons.

## Actual local database state

- Database: SQLite, `backend/data/nyayalens-dev.sqlite3`; PostgreSQL is not running locally.
- Alembic head applied: `0010_integer_adjudication_score`.
- Integrity: `PRAGMA integrity_check = ok`.
- Counts after migration: 32 source documents, 32 sentence pairs, 32 historic annotation submissions, 0 repeat ratings, 0 adjudications.
- All 32 historic submissions retain their values and are tagged `LEGACY_1_5`; current-scale LMP submissions: 0. There is one historical account represented (role `admin`), so the historical rows are not independent review evidence.
- The blank dual-review CSV has 0 submitted human ratings and 0 adjudicated records. No source text was changed and no human values were generated.

## Model readiness

- XLM-R model/training/evaluation code exists; no eligible human-adjudicated gold, trained checkpoint or empirical evaluation metrics exist.
- Model training and research experiments have not been run. Do not report metrics or claim the XLM-R model is trained.
- Current comparison output is the clearly labeled heuristic/demo analyzer, not XLM-R inference.

## Verification

- Full automated suite: **84 passed**, with one Starlette/httpx deprecation warning.
- Fresh SQLite migration chain tested through revision 0010, integrity `ok`, 300 empty collection slots, and rating constraints present.
- Template generation: 300 rows, 150/150 languages, 32 candidates, 268 missing; zero human submissions/adjudications.
- Gold export against the blank template: 0 eligible; 300 excluded with reasons, as required.
- No model download, training run, source edit or database annotation/import was performed in this update.

## Commands

Start local app from project root:

```sh
cd /Users/vasuberwal/NyayaLens/backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Create/bootstrap an admin and two reviewer accounts plus a separate researcher/adjudicator using the secured local bootstrap/admin UI/API. The reviewer accounts must be distinct; the adjudicator must be a third account.

Generate/reset the blank template only when no completed reviews need preservation:

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python -m ml.create_dual_reviewer_annotation_template
```

After reviewers complete the template and source/group/license checks, validate/export adjudicated gold:

```sh
backend/.venv/bin/python -m ml.export_adjudicated_gold \
  --input data/templates/dual_reviewer_annotation_300.csv \
  --output data/exports/adjudicated_gold.jsonl \
  --report reports/adjudicated_gold_readiness.json
```

Only after the exporter reports eligible rows and ML dependencies are installed:

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python -m ml.make_splits --gold data/exports/adjudicated_gold.jsonl --out data/splits/locked_v1.json --seed 42
backend/.venv/bin/python -m ml.train --gold data/exports/adjudicated_gold.jsonl --split-manifest data/splits/locked_v1.json --out models/nyayalens-xlmr-v1
backend/.venv/bin/python -m ml.evaluate_run --train data/splits/locked_v1.train.jsonl --test data/splits/locked_v1.test.jsonl --checkpoint models/nyayalens-xlmr-v1 --include-transformers --out reports/xlmr_evaluation.json
```

## Remaining human work

1. Verify exact source extraction, language/translation status, judgment grouping, legal domain and reuse terms for every record used.
2. Generate or prepare one same-language simplified candidate for the 268 candidate-missing rows; candidates are not annotations.
3. Obtain two independently attributed LMP 1–10 ratings for each eligible pair and a separate adjudication. Legacy 1–5 rows cannot be reinterpreted as new ratings.
4. Check there are enough independent verified judgment groups and language/domain coverage to make a defensible split and evaluation before training.
