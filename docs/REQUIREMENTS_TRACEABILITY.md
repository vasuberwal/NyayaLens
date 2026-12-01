# PJ_08 requirement traceability

Status distinguishes implementation in source code from a runtime-verified feature and from human/research work that cannot be manufactured by software.

| PJ_08 requirement | Implementation | Status and verification |
|---|---|---|
| English/Hindi legal simplification comparison, LMP score and decision | `backend/app/analyzer.py`, `/api/v1/analyze`, `frontend/app/page.tsx` | Implemented; analyzer unit tests exist but pytest was unavailable. Heuristic result must not be presented as trained model output or legal advice. |
| Actual PostgreSQL persistence, SQLAlchemy, Alembic, pgvector | `backend/app/db.py`, `backend/app/models.py`, `backend/migrations/` and compose | Implemented in code. Migration/database startup not runtime verified (Docker and DB libraries unavailable). |
| Secure auth and Admin/Annotator/Researcher RBAC | `backend/app/auth.py`, route dependencies, `backend/app/bootstrap_admin.py` | Signed bearer tokens, password hashes, DB roles, protected endpoints and login throttling implemented; runtime/security testing pending. |
| CRUD for documents/pairs/annotations/experiments | `backend/app/main.py` | Route implementations and tests present; tests not executed. |
| Multiple independent human ratings, adjudication, agreement | annotation/adjudication routes and frontend workflow | Implemented; at least two distinct users required to adjudicate; ordinal Krippendorff alpha available. No raters/data supplied. |
| CSV/JSON/JSONL import and export; provenance/status tracking | dataset routes, `SourceDocument`/`SentencePair`, frontend Dataset page | Implemented; imports create candidates, not gold. Runtime tests pending. |
| Collect 300+ English/Hindi human pairs | annotation queue, provenance fields, target in overview | Workflow supports collection; actual count is **zero**. Requires verified lawful source material and human annotation. |
| TF-IDF generic baseline | `ml/evaluate_run.py` | Implemented; metrics not run without real adjudicated gold and dependencies. |
| LaBSE baseline | `ml/baselines.py`, `ml/evaluate_run.py` | Implemented as optional model download/inference; not run. Requires dependency/model access. |
| Multilingual MPNet baseline | `ml/baselines.py`, `ml/evaluate_run.py` | Implemented as optional model download/inference; not run. Requires dependency/model access. |
| XLM-R cross-encoder LMP 1–10 regression | `ml/model.py`, `ml/train.py` | Training/evaluation pipeline implemented; no checkpoint trained. Requires gold data, ML dependencies and backbone download. |
| Leakage prevention and metrics | `ml/data.py`, `ml/make_splits.py`, `ml/evaluate_run.py` | Group-separated split and pair/group checks implemented. Pearson, Spearman, RMSE and MAE functions/reporting present; no human-gold values available. |
| Five required experiments | `ml/run_experiment.py`, `docs/EXPERIMENT_PROTOCOL.md` | Runners/protocol cover model comparison, language, domain holdout, sanity checks and 15-case qualitative diagnostics. Empirical studies 1–3 are pending gold/training; qualitative diagnostics are fixtures, not research results. |
| Annotation/adjudication/dashboard/dataset/analytics/audit UI | `frontend/app/page.tsx`, `frontend/app/style.css` | Screens implemented. Browser build and interaction tests not run because npm dependencies are absent. |
| Paper DOCX/PDF and presentation | `docs/IEEE_RESEARCH_PAPER.{md,docx,pdf}`, `docs/PROJECT_PRESENTATION.pptx` | Generated. PDF rendered and visually inspected; 12-slide PPTX passed package/layout validators. Content explicitly reports no empirical results. |
| README, architecture/schema/workflow diagrams | `README.md`, `docs/diagrams/` | Present; diagrams are Mermaid source. |
| Backend/API/database/frontend/ML testing | `tests/`, compileall and artifact validators | Python syntax and presentation validation passed. Pytest, migration, frontend, upload end-to-end and ML tests remain unrun due missing dependencies/runtime. |
| Docker deployment and macOS setup | `docker-compose.yml`, Dockerfiles, README | Configuration and guide present; cannot validate without Docker. |

## Human and external inputs required

- Locate and review rights for English and Hindi legal source documents, record provenance/terms, and approve a balanced sampling plan.
- Recruit qualified annotators to produce independent LMP ratings/rationales; a researcher must adjudicate disagreements. Software cannot produce these human observations.
- Install Docker, Python project dependencies and Node/npm dependencies; permit access to package/model registries as needed.
- Run the locked-split experiments and replace all “pending” result areas only with actual outputs. No citations, annotations, metrics or findings are fabricated in this project.
