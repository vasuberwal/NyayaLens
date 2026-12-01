# PJ_08 Submission Checklist — NyayaLens

Status reflects the project as verified on 2026-11-27. “Implemented” means code/configuration exists; it does not imply every deployment configuration or research study was run.

| PJ_08 area | Status | Evidence / limitation |
|---|---|---|
| English/Hindi legal meaning comparison, 1–10 score and decision | Implemented and live-tested | `/api/v1/analyze`, FastAPI website comparison; score is explicitly heuristic/demo. |
| Explainability for obligations, permissions, negation, conditions, exceptions, dates, amounts and entities | Implemented; key cases live-tested | Analyzer returns risk types and exact text spans. Party/entity heuristics are conservative and may miss or over-detect. |
| PostgreSQL, SQLAlchemy, Alembic and pgvector | Configuration and migration retained; PostgreSQL unavailable | PostgreSQL is not the active local database. Alembic SQLite migration ran successfully. |
| Users, documents, pairs, annotations, predictions and experiment tables | Implemented; SQLite schema verified | SQLite database tables initialized; current counts: 0 pairs, 0 documents, 0 annotations, 0 adjudications; five analysis predictions were created during live comparison tests. |
| Authentication and Admin/Annotator/Researcher roles | Implemented; login exercised | Temporary local admin account initialized. Change demo credentials/secrets before any shared deployment. |
| Dataset import/export and provenance | Implemented | CSV/JSON/JSONL API; imports create candidates, never gold. Annotation-ready blank template is `data/templates/annotation_ready.csv`. |
| Collect at least 300 human English/Hindi pairs | Workflow ready; collection incomplete | Actual human-annotated pairs: **0**. Requires reusable source texts and human annotators. |
| Independent annotation, adjudication and agreement | Implemented; API tests passed | Distinct annotators are enforced; adjudication requires at least two ratings; per-pair mean/range and disagreement flag plus authenticated annotator IDs/timestamps are exposed. Agreement reports insufficient data for a meaningful alpha at current n. |
| TF-IDF, LaBSE, multilingual MPNet, XLM-R regression | Pipeline code present; not trained/evaluated | Optional model dependencies/weights were not installed. No valid human-rated training corpus exists. |
| Five assignment experiments | Partial execution only | Sanity and 15-case fixture diagnostics executed. Baseline comparison, English/Hindi metrics, domain generalization and human-gold evaluation remain pending. Fixture output is not research evidence. |
| Pearson, RMSE, MAE and Spearman | Implemented in evaluation pipeline; no human-gold metrics | No real model evaluation was run; do not report fixture outputs as these metrics. |
| Website pages/navigation | Implemented and live HTTP/API checked | Dashboard, comparison, document analysis, dataset management, human annotation, experiments and audit/settings SPA sections. Browser automation was unavailable; JavaScript syntax and endpoint workflows checked. |
| PDF upload and extraction | Implemented; automated API test passed | Text extraction requires review. OCR is not enabled. |
| IEEE paper DOCX/PDF and presentation | Present and package-checked | Existing deliverables explicitly mark empirical work pending. Paper PDF: 3 pages. PPTX package: 12 slides. |
| README, build status, schema/system/workflow diagrams | Present | macOS direct FastAPI + SQLite local setup documented. |
| API tests | Passed | `backend/.venv/bin/python -m pytest tests -q`: 10 passed. |
| PostgreSQL/browser end-to-end/ML training | Not run | PostgreSQL tools, trained weights, human gold and browser automation unavailable. |
| Source ZIP | Created | `NyayaLens_submission.zip`, excluding the virtual environment and local database. |

## Required human/external work

1. Obtain and document rights/provenance for English and Hindi legal sources.
2. Recruit annotators to create 300 genuine pair judgments and obtain independent ratings; have a researcher adjudicate.
3. Configure PostgreSQL if needed for submission deployment; the verified local demonstration currently uses SQLite.
4. Train/evaluate XLM-R and run baseline/language/domain studies on locked, group-separated human-gold data. No result or metric is claimed until then.
