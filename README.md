# NyayaLens

**Explainable multilingual legal meaning preservation workbench** for English and Hindi legal text. This is a research prototype, not legal advice.
## Project Screenshots

### Dashboard
![NyayaLens Dashboard](screenshots/dashboard.png)

### Legal Comparison
![Legal Comparison](screenshots/LegalComparison.png)

### Document Analysis
![Document Analysis](screenshots/Document%20Analysis.png)

### Dataset Management
![Dataset Management](screenshots/Dataset%20Management.png)

### Human Annotation
![Human Annotation](screenshots/Human%20Annotation.png)
## Current research status

NyayaLens preserves its SQLAlchemy/FastAPI architecture, PostgreSQL/pgvector migrations, signed bearer authentication, annotation and experiment APIs, and responsive website. The comparison workbench accepts English and Hindi, loads ten provenance-linked historical pilot examples, can generate a clearly labeled phrase-demo candidate when no hosted provider is configured, and displays `PASS`, `FAIL`, or `NEEDS HUMAN REVIEW` from heuristic checks. Demo mode is not model inference or legal validation.

The local setup uses **SQLite** because PostgreSQL is not running. The staged source file contains 300 records (150 English / 150 Hindi), all still requiring exact-extraction review. The verification CSV currently contains 32 pre-existing machine-generated candidates (24 English / 8 Hindi); these are not verified legal simplifications. The local database contains 32 sentence-pair rows and 32 annotation submissions, but no adjudicated human-gold set. The remaining staged records have no candidate. Hindi source records include translated judgments. No trained checkpoint or empirical model metrics exist.

The XLM-R training-readiness audit dated 1 December 2026 found **zero eligible adjudicated gold examples**, so supervised training was correctly not run. The training CLI has since been hardened with explicit gold provenance/scale/hash requirements, complete split-manifest checks, configurable hyperparameters, validation-based early stopping, and resumable checkpoints. This code has not been exercised with model weights because adjudicated data and the optional ML dependencies are absent. See [XLM-R training readiness audit](reports/XLMR_TRAINING_READINESS_AUDIT_20261201.md).

## macOS setup and exact local run

### Start the existing local demo

The local instance uses SQLite at `backend/data/nyayalens-dev.sqlite3`. If it is already running, open **http://127.0.0.1:8000**. To start or restart it, run:

```sh
cd backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep that terminal open. Sign in using the local demo researcher account supplied at handoff and select **Legal comparison**. Choose one of five English or five Hindi historical pilot examples. **Generate candidate** runs the configured provider only when endpoint/model environment variables exist; otherwise it applies limited substitutions in visibly labeled demo mode. The 300 staged originals remain separate from the 32 imported database pairs; annotation queue availability depends on the signed-in annotator's existing ratings.

### Human verification CSV dashboard

The separate reviewer tool edits verification fields in the existing CSV without changing original clauses or hashes. Current audit: **300 records** (150 English / 150 Hindi), **32 candidates available and awaiting review**, **268 candidates not generated**, **300 PENDING**, and **0 human-verified candidates**. Missing candidates are labeled **“Candidate Not Generated — Meaning Preservation Not Assessed”**. The CSV retains **70 prior `NEEDS HUMAN REVIEW` decision fields** (32 rows with candidates and 38 without); all remain `PENDING` until a reviewer explicitly reviews the current candidate, so none count as completed decisions. Their comments, reviewer IDs, and timestamps are preserved as audit history. Launch the dashboard from a second terminal at the project root:

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python tools/human_review_dashboard.py
```

Open **http://127.0.0.1:8765**. The default queue shows the 32 candidate-available records awaiting review. Missing-candidate records remain PENDING and their decision buttons are disabled. A separate count shows the 70 retained decision fields that are not counted as completed verification. Close the CSV in spreadsheet software while saving reviews. See [human verification workflow](docs/HUMAN_VERIFICATION_WORKFLOW.md) and [final checklist](FINAL_SUBMISSION_CHECKLIST.md).

### Fresh macOS setup

From a new checkout, install the backend runtime dependencies (no ML models or Docker required), apply migrations, and start FastAPI:

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
mkdir -p data
.venv/bin/alembic upgrade head
export NYAYALENS_JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The fresh database needs an administrator and an annotator account. Set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`, run `.venv/bin/python -m app.bootstrap_admin`, sign in as that administrator, then create an `annotator` user with `POST /api/v1/users` in `/docs`. Keep the JWT secret stable between restarts if existing browser sessions should remain valid.

### Optional PostgreSQL deployment

PostgreSQL/pgvector configuration and Alembic migrations are included, but the local machine verified for this project has no PostgreSQL service listening; the working local instance therefore uses SQLite. To use PostgreSQL, install/start PostgreSQL with pgvector, set `DATABASE_URL` before running migrations, and run Alembic against that database. Docker Compose is optional; the FastAPI-served website does not need the separate Next.js frontend.

## Data collection and annotation

Review [data provenance](docs/DATA_PROVENANCE.md) and [annotation guidelines](docs/ANNOTATION_GUIDELINES.md) before importing legal material. Record source terms, document metadata and source group IDs. Import creates candidate records only; it cannot set human labels or adjudicated gold. Each pair requires two independent reviewer accounts and a separate adjudicator account. The model target is Meaning Preservation on a 1–10 integer scale. Readability and legal correctness remain auxiliary 1–5 ratings and are never rescaled or averaged into the training target. Synthetic fixtures cannot enter gold export. Current actual adjudicated gold count is zero.

The local SQLite/Alembic setup provisions 300 numbered collection slots; these are not sentence pairs or judgments. The annotation screen presents one original/candidate pair, source metadata, a 1–10 LMP rating, two separate 1–5 auxiliary ratings, critical-change categories, and an optional comment. Submission saves to the configured database with authenticated reviewer ID and server timestamp; a uniqueness constraint rejects duplicate first ratings; explicit edits are audited. A researcher/admin adjudication screen requires two distinct current-scale reviewers and a separate adjudicator who did not rate the pair. Adjudication assigns a separate 1–10 score and rationale; it is not auto-averaged. Historical 1–5 ratings are tagged `LEGACY_1_5`, preserved at their original values, and excluded from current-scale agreement, repeat, and adjudication workflows. The UI supports browser draft recovery, pause/resume, English/Hindi and flagged filters, 30 randomly sampled blind repeats, and CSV/JSON export. Repeat ratings remain separate; descriptive and intra-annotator statistics stay unavailable until the full repeat sample is rated. PostgreSQL configuration and Alembic support remain available, but the verified local database is SQLite because a PostgreSQL service is unavailable. Current audited database: 32 pairs and 32 historic annotation submissions; adjudicated human gold: 0; current-scale LMP submissions: 0; repeat ratings: 0. The generated 300-row worksheet has 32 candidate texts and 268 candidate blanks; all human and source verification fields remain blank/pending. These counts are separate from the 300 staged source extracts.

Generate the Excel-compatible two-reviewer template (originals and hashes are checked; reviewer and adjudication fields remain blank):

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python -m ml.create_dual_reviewer_annotation_template
```

After humans complete and verify source, candidate, group, and license fields, export only eligible adjudicated labels:

```sh
backend/.venv/bin/python -m ml.export_adjudicated_gold \
  --input data/templates/dual_reviewer_annotation_300.csv \
  --output data/exports/adjudicated_gold.jsonl \
  --report reports/adjudicated_gold_readiness.json
```

The exporter refuses to replace a different existing gold JSONL. Use a new versioned output path for a new annotation round, or pass `--overwrite` only after reviewing the derived output.

Rows lacking two distinct reviewers, a third-party adjudicator, timestamps, a source verification, approved reuse terms, group/domain verification, a generated candidate, or a matching original hash are excluded with reasons. This export does not create labels or train a model.

## Model and experiment commands

Install the ML extra before running the commands below. The authenticated gold-export endpoint is not by itself sufficient: construct the JSONL only after human source verification and adjudication, including the strict fields required by `ml.data.read_gold` (judgment/document group level, verified source flag, exact original hash, adjudication ID, at least two independent raters, and explicit `gold_score_scale: "1-10"`). Do not infer or auto-fill those fields from machine candidates. Split by source judgment/document (or hold out a reviewed domain):

```sh
python -m ml.make_splits --gold data/gold.jsonl --out data/splits/locked_v1.json --seed 42
python -m ml.train --gold data/gold.jsonl --split-manifest data/splits/locked_v1.json \
  --epochs 10 --batch-size 4 --learning-rate 3e-5 --weight-decay 0.01 --patience 3
python -m ml.evaluate_run --train data/splits/locked_v1.train.jsonl \
  --test data/splits/locked_v1.test.jsonl --checkpoint models/nyayalens-xlmr-v1 \
  --include-transformers --out reports/evaluation.json
python -m ml.run_experiment --experiment all --gold data/gold.jsonl \
  --split-manifest data/splits/locked_v1.json --checkpoint models/nyayalens-xlmr-v1
```

The validated dataset uses integer adjudicated scores from 1 to 10 and requires two distinct reviewer IDs, a third independent adjudicator, timezone-bearing timestamps, source/group verification attribution, and duplicate checks. A successful training run writes `best_model_state.pt`, `last_training_state.pt`, `training_history.jsonl`, `run.json`, encoder/tokenizer assets, and a regression checkpoint under the selected output directory. Evaluation writes observed metrics only after the held-out command completes; this repository currently has no eligible gold data or trained checkpoint.

The intended systems are TF-IDF, LaBSE, multilingual MPNet and an XLM-R cross-encoder regressor. The evaluator can report Pearson, Spearman, RMSE and MAE after a valid split and checkpoint exist. It checks source-group and pair-ID separation and uses train-only TF-IDF fitting, but source-group keys must identify the underlying judgment, not individual paragraphs. `--resume-from models/nyayalens-xlmr-v1` resumes a saved run only when the gold data, split, model, and hyperparameters match. `--smoke-test` is synthetic plumbing verification, not model evidence. No empirical comparison has run. See [experiment protocol](docs/EXPERIMENT_PROTOCOL.md) and the [training readiness audit](reports/XLMR_TRAINING_READINESS_AUDIT_20261201.md) for blockers.

## Deliverables

- Research paper: [Markdown source](docs/IEEE_RESEARCH_PAPER.md), [DOCX](docs/IEEE_RESEARCH_PAPER.docx), [PDF](docs/IEEE_RESEARCH_PAPER.pdf)
- [Editable PowerPoint presentation](docs/PROJECT_PRESENTATION.pptx), [slide content](docs/PROJECT_PRESENTATION.md), [speaker notes](docs/SPEAKER_SCRIPT.md)
- [System architecture](docs/diagrams/SYSTEM_ARCHITECTURE.md), [database schema](docs/diagrams/DATABASE_SCHEMA.md), [model workflow](docs/diagrams/MODEL_WORKFLOW.md)
- [Requirement traceability](docs/REQUIREMENTS_TRACEABILITY.md), [limitations and ethics](docs/LIMITATIONS_AND_ETHICS.md)

The diagrams use Mermaid source. The presentation package and layout validators pass; the PDF was rendered and inspected. No empirical results are reported because human gold data has not been collected.

## Verification and deployment limits

The local instance uses SQLite; run Alembic to head after pulling schema changes. Current final test and live-route results are recorded in `BUILD_STATUS.md` and `reports/FINAL_IMPLEMENTATION_REPORT.md`. PostgreSQL is not running locally. The Next.js frontend was not replaced or rebuilt; the FastAPI-served client requires no Node dependencies. Optional ML dependencies and model checkpoints are not installed, and no model was trained.

```sh
cd backend && pip install -e '.[dev,ml]' && pytest ../tests -q
cd ../frontend && npm install && npm run build
```

## Reproducible candidate preparation

Local PDFs only; extraction does not fetch from the network. Review reuse terms first, then extract text with `python -m ml.extract_legal_sources --pdf <local-pdf> --source-name <name> --source-url <official-url> --language auto --license-status reviewed_approved`. Inspect extracts visually because PDF text extraction can disturb reading order.

### 100-record candidate batches

Run the resumable first batch and export the source-locked review report:

```sh
cd /Users/vasuberwal/NyayaLens
python3 ml/process_candidate_batch.py --start 1 --size 100
```

It writes `data/candidates/batches/batch_001_100_candidate_review.csv` and `.json`, plus `batch_001_100_new_candidate_import.csv` for newly generated rows that meet import metadata requirements. The processor never changes SQLite and only syncs already-existing candidates into the verification CSV while preserving reviewer fields. For Groq's direct connectivity probe, set the key and model in the launching shell:

```sh
cd /Users/vasuberwal/NyayaLens
read -s "GROQ_API_KEY?Groq API key: "; export GROQ_API_KEY; printf '\n'
export GROQ_MODEL='openai/gpt-oss-120b'
python3 ml/groq_connectivity_test.py
python3 ml/groq_pilot.py
```

`groq_pilot.py` uses the existing 5-English/5-Hindi pilot inputs, checks source hashes, writes only `reports/groq_10_clause_pilot.json`, and never touches the database or human review fields. Bulk generation remains locked until both language gates pass for that exact model; automated marker checks do not prove legal equivalence. Import eligible CSV rows through the authenticated researcher/admin Dataset Import workflow only after source license and metadata validation. Current first-batch outcome: 32 existing candidates reused, 0 newly generated, 68 candidate-missing; all 100 remain pending human verification.

### Backend-hosted Groq candidate generation

The resumable candidate endpoint runs Groq requests inside the FastAPI process, so it reads `GROQ_API_KEY` from the environment that launched that server. It is restricted to authenticated `researcher` and `admin` users, accepts batch sizes from 1 to 25, verifies source text/PDF hashes, skips existing candidates, and stores each generated pair as `llm_assisted_candidate` with `machine_generated_unverified:groq:<model>` provenance. No human rating or review decision is written. The heuristic screen is only a suggestion; every new candidate remains pending human review.

After restarting FastAPI from the same terminal/session where `GROQ_API_KEY` is securely configured, use `GET /api/v1/research/candidates/progress` to inspect counts, then `POST /api/v1/research/candidates/generate` with `{"batch_size":1}` for the persistence smoke test. Confirm that candidate in the database/queue before making subsequent requests with `{"batch_size":25}`. Repeated calls resume from the next missing source record; failed rows are left ungenerated and skipped unless `retry_failed` is explicitly set. Progress is written to `reports/groq_candidate_generation_progress.json`, and safe failure reasons are written to `reports/groq_candidate_generation_failures.jsonl`. Never place the key in a request body or frontend configuration.

The comparison page uses endpoint variables only when configured. Otherwise it uses limited rule substitutions clearly labeled as demo mode; that output must not be counted as corpus generation.
