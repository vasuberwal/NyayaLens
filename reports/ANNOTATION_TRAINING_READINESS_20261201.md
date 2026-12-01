# NyayaLens annotation and XLM-R training readiness

Date: 1 December 2026

## Implemented

- One documented meaning-preservation target across UI, API, database, CSV and training loader: integer LMP 1–10.
- Separate readability and legal-correctness auxiliary ratings remain 1–5; neither is rescaled or averaged into LMP.
- Historic database values are preserved and tagged `LEGACY_1_5`; legacy values are excluded from current-scale agreement, repeat-rating and adjudication calculations.
- Two distinct authenticated reviewer IDs are required before adjudication; adjudicator must be a third account. The adjudicated integer score and rationale are stored separately from reviewer scores and are never averaged automatically.
- The CSV generator creates 300 records (150 English / 150 Hindi) with source IDs, immutable original text/hash, candidate text/provenance, source metadata, two independent reviewer sections and a separate adjudication section. Re-running refuses to overwrite any human review or source/group verification work.
- The gold exporter and `ml.data.read_gold` require verified source and judgment/document group provenance, approved license, original hash match, same-language candidate provenance, two distinct reviewer identities and timestamps, independent adjudicator and timestamp/rationale, integer 1–10 adjudicated label, and nonduplicate pairs. Excluded rows are reported; no values are auto-filled.
- SQLite migrations are at `0010_integer_adjudication_score`; fresh migration chain and database constraints are tested.

## Actual data state

| Measure | Observed |
|---|---:|
| Staged source extracts | 300 (150 English, 150 Hindi) |
| Sources still pending human source verification | 300 |
| Existing candidate texts in sheet | 32 (24 English, 8 Hindi) |
| Candidate text missing | 268 |
| Historical database annotation submissions | 32, all `LEGACY_1_5` from one account |
| Current-scale LMP submissions | 0 |
| Repeat ratings | 0 |
| Adjudications | 0 |
| Eligible XLM-R gold records | 0 |
| XLM-R checkpoint / empirical evaluation metrics | None |

The staged Hindi material includes translated judgments. Source group IDs, source/page authenticity, licenses and legal-domain metadata need human confirmation before use. The 300-row annotation CSV is a prepared blank workflow, not 300 candidate pairs or reviews.

## Generated artifacts

- Worksheet: `data/templates/dual_reviewer_annotation_300.csv`
- Worksheet count summary: `data/templates/dual_reviewer_annotation_300_summary.json`
- Gold readiness report: `reports/adjudicated_gold_readiness.json`
- Exclusion details: `data/exports/adjudicated_gold.excluded.csv`
- Gold export currently has 0 rows by design: `data/exports/adjudicated_gold.jsonl`

Template generation verified exact original text/hash agreement against staged JSONL and the current human-verification CSV. All reviewer/adjudication fields are blank; no record is human-verified by generation. Gold export reports 300 excluded rows, with blockers, and 0 eligible labels.

## Verification

- Automated suite: **84 passed**, one Starlette/httpx deprecation warning.
- `node --check backend/app/website/app.js`: passed.
- `python -m compileall -q backend/app backend/migrations ml`: passed.
- Fresh SQLite Alembic migration through `0010_integer_adjudication_score`: passed; integrity `ok`, 300 empty collection slots, expected scale constraints present.
- Existing SQLite backup created before migration: `/private/tmp/nyayalens-dev-before-0008.sqlite3`.
- Existing database integrity after migrations: `ok`; 32 source documents, 32 pairs, 32 legacy annotations, 0 repeat ratings, 0 adjudications. No sentence pair or annotation row was added/deleted in this work.
- Binding a live Uvicorn socket was blocked by the execution sandbox (`operation not permitted`); API and page paths are covered through FastAPI TestClient. The local launch command is provided in README and below.
- Training, model download and empirical evaluation were not performed.

## Human work still required

1. Verify original extraction against source PDFs, source language/translation labels, licenses and source provenance for records intended for use.
2. Verify stable case/document groups and assign reviewed legal domains. Do not infer group correctness from paragraph-level IDs.
3. Prepare one valid same-language candidate for each eligible original; 268 records currently have no candidate, and the 32 existing candidates remain machine-generated/unverified.
4. Have two different reviewers independently submit an integer LMP score and explanation for each candidate, then have a third researcher adjudicate with a score and rationale.
5. Ensure sufficient language/domain/group coverage before locking splits. Only then install the optional ML dependencies, train XLM-R, evaluate on held-out groups, save checkpoint/history and report observed metrics.

## Commands

Launch website and apply migrations:

```sh
cd /Users/vasuberwal/NyayaLens/backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Bootstrap an admin using the documented local environment variables, then use `/docs` as admin to create two reviewer accounts and a separate researcher/adjudicator. Sign each reviewer into the app separately; submit each candidate from both accounts before adjudicating.

Generate the blank sheet (do not rerun over a completed sheet; the generator refuses to overwrite human fields):

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python -m ml.create_dual_reviewer_annotation_template
```

After actual human reviews and source gates are complete:

```sh
backend/.venv/bin/python -m ml.export_adjudicated_gold \
  --input data/templates/dual_reviewer_annotation_300.csv \
  --output data/exports/adjudicated_gold.jsonl \
  --report reports/adjudicated_gold_readiness.json
```

Install optional training packages only when export reports eligible records, then split/train/evaluate:

```sh
cd /Users/vasuberwal/NyayaLens/backend
.venv/bin/pip install -e '.[ml]'
cd ..
backend/.venv/bin/python -m ml.make_splits --gold data/exports/adjudicated_gold.jsonl --out data/splits/locked_v1.json --seed 42
backend/.venv/bin/python -m ml.train --gold data/exports/adjudicated_gold.jsonl --split-manifest data/splits/locked_v1.json --out models/nyayalens-xlmr-v1
backend/.venv/bin/python -m ml.evaluate_run --train data/splits/locked_v1.train.jsonl --test data/splits/locked_v1.test.jsonl --checkpoint models/nyayalens-xlmr-v1 --include-transformers --out reports/xlmr_evaluation.json
```
