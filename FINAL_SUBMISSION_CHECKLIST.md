# NyayaLens final submission checklist

## Current verified state

- [x] Existing FastAPI backend, served website, SQLite database and annotation APIs preserved.
- [x] Bilingual legal comparison with explicit rule-based demo label when no provider is configured.
- [x] Human verification CSV dashboard: one record at a time, side-by-side text, source link, reviewer decision/comment/ID/time, atomic CSV save, source-hash guard, and candidate availability categories. Missing candidates stay PENDING and all decision buttons are disabled.
- [x] Source-only stage inspected: 300 unique IDs (150 English / 150 Hindi); source and original hashes rechecked with zero mismatches during template generation.
- [x] Current verification CSV audit: 300 records (150 English / 150 Hindi); 32 existing candidates available/awaiting review (24 English / 8 Hindi); 268 candidates not generated; all 300 PENDING; 0 candidates counted as human-reviewed; 0 current PASS/FAIL. The 32 existing candidate outputs are machine-generated, unverified text.
- [x] 70 existing `NEEDS HUMAN REVIEW` decision fields, comments, reviewer IDs, and timestamps were preserved (32 records with candidates, 38 without). All 70 rows remain PENDING and are excluded from completed verification counts until the current candidate is explicitly reviewed. No decisions or timestamps were created by batch processing.
- [x] First 100-record batch exported: 50 English, 50 Hindi; 32 pre-existing database candidates reused; 0 new candidates generated; 68 candidate-missing. Source/original hashes matched for all 100 and no SQLite writes occurred. Batch CSV and JSON report each contain 100 rows; the new-candidate import CSV contains 0 rows.
- [x] SQLite actual counts: 32 source documents, 32 sentence pairs, 32 annotation submissions; integrity check `ok`, no foreign-key violations. These submission rows are not counted as human verification of the candidate-generation CSV.
- [x] Current human annotation protocol: LMP 1–10; separate readability/legal-correctness 1–5; two distinct reviewers and an independent third-party adjudicator; current database migration tags historical 1–5 submissions as `LEGACY_1_5` without rescaling.
- [x] Generated dual-reviewer annotation sheet: `data/templates/dual_reviewer_annotation_300.csv` (300 records, 150 English/150 Hindi, 32 candidate-present, 268 candidate-missing, all human fields blank). Its generator verifies source/original hashes and refuses to overwrite filled human-review fields.
- [x] Gold export checks source/group verification attribution, license status, provenance, exact text hash, two distinct reviewers, separate adjudicator, timestamps, integer 1–10 scores and duplicate records. Current eligible gold export contains 0 records; nothing was trained.
- [x] Alembic applied through `0010_integer_adjudication_score`; fresh SQLite migration-chain test passes. Test suite: 84 passed (one Starlette/httpx deprecation warning).
- [x] Original-clause and source hashes: 0 mismatches; source-only JSONL unchanged.
- [x] Tests: 62 passed; one non-blocking Starlette/httpx deprecation warning. Python compilation checks passed.
- [ ] Generate reliable simplified candidates for the 68 missing rows in the first batch and the remaining 200 records. Blocked: no hosted provider endpoint/model configured and no persisted 5-English/5-Hindi quality-gate report. Do not substitute the small phrase demo for corpus candidates.
- [ ] Complete source-page visual checks and human review. Do not report legal correctness until performed by a reviewer.
- [ ] Trained model, experiments and empirical metrics. No human gold/checkpoint exists; no research metrics claimed.

## Launch the main application

Terminal 1:

```sh
cd /Users/vasuberwal/NyayaLens/backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Use the local demo researcher account supplied separately in the project handoff. The app uses the existing SQLite database. Do not publish its local demo credentials or development JWT secret.

To collect current-scale annotations, use the admin account to create two distinct `annotator` users and one separate `researcher` adjudicator via `/docs` (`POST /api/v1/users`). Each reviewer signs in separately at the app and rates the same candidate pair; the researcher then uses the adjudication queue and enters a final integer score and rationale. Historical 1–5 ratings are not current-scale votes. The 268 records without candidates cannot be meaning-rated yet.

## Launch the human verification dashboard

Terminal 2, from the repository root:

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python tools/human_review_dashboard.py
```

Open <http://127.0.0.1:8765>. The dashboard edits verification fields in `data/verification/human_verification_template.csv` only. Its default queue contains 32 available candidates awaiting review. The other 268 rows are labeled “Candidate Not Generated — Meaning Preservation Not Assessed,” remain PENDING, and cannot be submitted as reviewed. Keep that CSV closed in Excel/Numbers/LibreOffice while submitting reviews. Source-only JSONL and source PDFs are not changed.

To regenerate the blank template after backing up any completed review CSV:

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python ml/create_human_verification_sheet.py
```

This command recreates blank fields; do not run it over a CSV containing reviews unless you have saved those reviews elsewhere.

## Files to submit

Submit the project folder, including:

- `backend/` and `frontend/` source code, migrations and requirements.
- `ml/`, `tools/`, `tests/` and `scripts/`.
- `data/schemas/`, `data/templates/`, `data/provenance/`, source-only records under `data/acquisition/extracted/`, and `data/verification/` template/summary.
- `docs/IEEE_RESEARCH_PAPER.pdf`, `.docx`, source Markdown, presentation `.pptx`, architecture/schema/workflow diagrams, annotation and verification instructions, and demo/viva materials.
- `README.md`, `BUILD_STATUS.md`, `PJ_08_REQUIREMENT_CHECKLIST.md`, `FINAL_SUBMISSION_CHECKLIST.md`, reports, and `data/templates/dual_reviewer_annotation_300.csv`.

Do not submit virtual environments, `node_modules`, secrets, API keys, personal reviewer credentials, or a development SQLite database unless specifically required by the instructor. Keep source licenses/attributions with any data you redistribute. The submission archive `NyayaLens_submission.zip` should be regenerated only after deciding whether the instructor requires the current verification template and sample source PDFs.

## Final manual steps

1. Secure a reliable English/Hindi simplification provider or another reviewed generation method; run a five-English/five-Hindi quality gate before bulk generation.
2. Generate candidates into a separate candidate file, never into original text columns.
3. Review source extraction against PDFs and complete reviewer decisions in the verification dashboard.
4. Save completed review CSV separately and back it up. Verify decision counts and preserve reviewer identity/timestamps.
5. Do not claim all 300 verified, human-labeled, legally correct, or model-evaluated until those actions actually occur.
