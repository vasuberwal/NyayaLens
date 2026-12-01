# NyayaLens 300-record human verification workflow

The source-verification dashboard described below is separate from the **two-reviewer LMP annotation** process. Source extraction verification establishes that the original accurately represents its source; it is not a rating of a simplified candidate.

## Two-reviewer LMP annotation and adjudication

- Blank, 300-row Excel-compatible sheet: `data/templates/dual_reviewer_annotation_300.csv`
- Generation script: `ml/create_dual_reviewer_annotation_template.py`
- Gold validation/export script: `ml/export_adjudicated_gold.py`
- Rubric: `docs/ANNOTATION_GUIDELINES.md`

Meaning Preservation is a single **1–10** training target. Readability and legal correctness remain separate **1–5** secondary dimensions and are never rescaled or averaged into LMP. Each pair requires two distinct reviewers; a third researcher/admin account assigns an explicit adjudicated 1–10 score and rationale. The adjudicator cannot be either reviewer. Source, license, candidate, duplicate, and group checks are additional requirements for training eligibility.

The local database migration records historic scale provenance without rescaling prior values. Historical 1–5 rows remain labeled `LEGACY_1_5` and are not included in current-scale agreement, repeat rating, or adjudication eligibility. Current audited database counts after migration 0010: 32 pairs, 32 legacy annotation rows, 0 current-scale annotations, 0 repeat ratings, and 0 adjudications. All 300 staged sources remain pending source verification. There are 0 eligible adjudicated gold records; no model has been trained.

Generate the blank template from project root:

```sh
backend/.venv/bin/python -m ml.create_dual_reviewer_annotation_template
```

Complete only genuine human fields, then validate/export gold:

```sh
backend/.venv/bin/python -m ml.export_adjudicated_gold \
  --input data/templates/dual_reviewer_annotation_300.csv \
  --output data/exports/adjudicated_gold.jsonl \
  --report reports/adjudicated_gold_readiness.json
```

The validation export emits rejected rows and reasons. It never fills human fields or changes source records.

## Files

- Reviewer sheet (Excel-compatible CSV): `data/verification/human_verification_template.csv`
- Machine-readable template: `data/verification/human_verification_template.jsonl`
- Current counts and integrity audit: `data/verification/human_verification_summary.json`
- Current queue-state audit: `data/verification/human_verification_queue_summary.json`
- Generator: `ml/create_human_verification_sheet.py`
- Queue normalizer: `tools/normalize_human_verification_queue.py`
- Dashboard server: `tools/human_review_dashboard.py`

## Launch the one-record-at-a-time dashboard

From the project root, run:

```sh
backend/.venv/bin/python tools/human_review_dashboard.py
```

Open **http://127.0.0.1:8765**. Keep the terminal running while reviewing; press Control-C to stop. The dashboard binds only to localhost. Close the CSV in Excel/Numbers/LibreOffice while submitting reviews so an open spreadsheet cannot later overwrite saved changes.

The spreadsheet has one row per staged record. It includes ID, language, document/source title, URL, page, paragraph/section, translation relationship, license, original clause, original hash, source file/hash, machine candidate state, simplified candidate, and blank human review fields. The file uses UTF-8 with BOM for Excel compatibility and preserves Hindi script.

## Important current blocker

All 300 source records currently have **no simplified candidate**. They are marked `machine_candidate_status=NOT_GENERATED`, `human_verification_status=PENDING`, and `verification_blocker=SIMPLIFIED_CANDIDATE_NOT_AVAILABLE`, with the reason `Simplified candidate not generated; meaning preservation cannot be assessed.` The dashboard defaults to the candidate-available queue, so these 300 rows do not require click-through. Select **Candidate not generated** only if you need to inspect a source row; decision buttons stay disabled there.

The dashboard separates candidate-missing, candidate-available/awaiting-review, and human-reviewed counts. Existing reviewer decision/comment/ID/timestamp fields on candidate-missing rows are retained as prior audit entries, but they do not count as verification of a candidate and the workflow status remains PENDING. Do not delete or reinterpret these historical fields.

## Reviewer procedure

1. Open the CSV in Excel, Numbers, or LibreOffice. Filter `language`, `document_title`, and pending status as needed. Keep record IDs unchanged.
2. Candidate-missing rows are read-only in the dashboard. If checking source extraction separately, do not edit `original_clause`; keep source concerns in a separate review log until a candidate is available.
3. Once a separately labeled machine candidate is added, it appears in the default queue. Compare original and candidate. Review the meaning, duties/permissions/prohibitions, exceptions/conditions, dates/amounts, parties/entities and missing/added information columns.
4. Use only `PASS`, `FAIL`, or `NEEDS HUMAN REVIEW` in `reviewer_decision`. Enter concise evidence in comments and the actual reviewer ID and ISO-8601 timestamp (including timezone).
5. A human-verified state may be derived only from a completed, attributable reviewer decision. This blank template itself never sets that state.
6. Preserve the input source-only JSONL and its hashes. Store completed reviews as a separate versioned file; do not overwrite the original source records.

For each verification dimension, enter `PASS`, `FAIL`, or `NEEDS HUMAN REVIEW`. Use `missing_or_added_information` for text omitted from or introduced into the candidate. The final reviewer decision should reflect the most serious unresolved finding. This is a research review aid, not a legal opinion.

## Regenerate the blank template

From the project root:

```sh
backend/.venv/bin/python ml/create_human_verification_sheet.py
```

The generator verifies unique IDs, every original-text hash, and each referenced source file hash. It creates a blank template and does not create human judgments. To apply the queue blocker safely to an existing reviewed CSV, run `backend/.venv/bin/python tools/normalize_human_verification_queue.py`; this only updates verification status/reason fields and retains reviewer audit fields. Do not regenerate over a CSV containing reviews unless you intend to create a fresh blank template.
