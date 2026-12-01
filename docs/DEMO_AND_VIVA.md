# NyayaLens: three-minute demonstration and viva notes

## Three-minute demonstration script

### 0:00–0:25 — State the research goal

“NyayaLens is an explainable English–Hindi legal meaning preservation workbench. It is a research prototype, not legal advice. It separates source text, machine-generated candidates and human judgments so that a model output is never mistaken for an annotation.”

### 0:25–0:55 — Show the dashboard

Open **Dashboard**. Point out the database pair count separately from the staged source count. Explain that 300 source paragraphs are staged, 150 in each language, but all are still marked `NEEDS HUMAN REVIEW`; there are zero imported pairs and zero human ratings. The pilot chart reports the earlier Tiny Aya Fire sample screen and is labeled historical and preliminary.

### 0:55–1:20 — Load a sourced clause

Open **Legal comparison**. Pick an English or Hindi item from “Prior pilot example.” Show the case ID, page, source PDF link, original-text hash, old machine candidate and its preliminary pilot status. State that Hindi records are translated judgments where marked, not Hindi-authored judgments.

### 1:20–2:10 — Generate and analyze

Click **Generate candidate**. In the current environment the banner says **DEMO MODE** because no API endpoint or credentials are configured. Explain that it applies a small set of literal phrase substitutions; it is not model inference. Then click **Analyze legal meaning**. Show the heuristic signal, evaluation classification, risk categories and original/target spans. Emphasize that `PASS` means only that configured cues were not detected; it does not establish legal correctness. A changed obligation, condition, exception, negation, number or date is flagged.

### 2:10–2:40 — Show annotation and experiment boundaries

Open **Human annotation** and show the empty queue. Explain that an empty queue is intentional because staged source clauses have not been imported and there are no approved simplified pairs to rate. Open **Experiments** and explain that metrics require human-gold ratings and a completed experiment; none are claimed.

### 2:40–3:00 — Close with limitations

“The app, database-backed APIs and bilingual demo flow run locally. The staged source records remain unverified at the source-page level, the rule demo is not a trained model, and the research dataset needs exact-text review, candidate simplification, and real human annotations before model training or metrics.”

## Five-minute submission demonstration

### 0:00–0:40 — Start and frame the project

Run the backend command in the README and open `http://127.0.0.1:8000`. Explain that NyayaLens is a research prototype for English/Hindi legal meaning preservation, not legal advice. Distinguish the live deterministic heuristic analyzer from trained-model inference.

### 0:40–1:20 — Dashboard and data truth

Show the live database counts separately from source staging. State the verified figures: 300 staged clauses, 150 per language, zero simplified dataset candidates, zero imported pairs and zero human ratings. All source-extraction statuses remain pending review; the Hindi items are translations where their metadata says so.

### 1:20–2:30 — English comparison

On Legal Comparison, select a prior English pilot record or enter this clearly labeled illustrative input: “The tenant shall pay prior to the deadline.” Click **Generate candidate**. Show the `DEMO MODE` banner; it should replace “shall” with “must” and “prior to” with “before.” Explain this is a phrase substitution, not an AI inference or a sourced legal clause. Click **Analyze legal meaning** and show the evidence/risk status. Explain why a detector cue or PASS is not legal validation.

### 2:30–3:20 — Hindi comparison

Select a sourced Hindi pilot example or enter the phrase “इस संबंध में धारा 5 लागू है।” Click **Generate candidate**. The demo rule changes “इस संबंध में” to “इस बारे में”; if a chosen clause has no configured substitution, the UI reports the unchanged source instead. Show Devanagari rendering and the same warning that this is not model inference or legal validation.

### 3:20–4:30 — Human verification dashboard

In a second terminal, run `backend/.venv/bin/python tools/human_review_dashboard.py` from the project root and open `http://127.0.0.1:8765`. Show one record, source link, original hash, blank candidate, and pending counts. Point out that PASS is disabled without a candidate. Do not submit a fabricated decision. Explain that an actual reviewer ID/comment and UTC timestamp are saved only after a deliberate decision.

### 4:30–5:00 — Tests and limitations

Report the test run (currently 30 passing, one deprecation warning). State directly that provider credentials and a reliable local model are unavailable, so no 300 candidates or human verification have been produced; metrics and legal accuracy are not claimed. Refer to `FINAL_SUBMISSION_CHECKLIST.md` for remaining steps.

## Viva questions and answers

1. **What problem does NyayaLens address?**  
   It provides a workbench for examining whether a plain-language legal candidate appears to preserve an original English or Hindi legal clause, with visible risk cues and human-review workflow.

2. **What is Legal Meaning Preservation (LMP)?**  
   It is the degree to which a simplified clause retains the original clause’s legal effect, including rights, duties, conditions, exceptions, scope, deadlines, amounts and parties.

3. **Is the current demo a legal decision system?**  
   No. It is a research prototype. Its rule checks are heuristic indicators and are not legal advice or proof of equivalence.

4. **What does the current “Generate candidate” button use?**  
   No API credentials are configured, so it uses a limited rule-based phrase-replacement demo. The interface labels it as demo mode and distinguishes it from model inference.

5. **Has a trained XLM-R model been used by the running website?**  
   No. The cross-encoder training pipeline exists, but no checkpoint was trained or loaded because human-gold data is unavailable.

6. **How many source records are staged?**  
   300: 150 English and 150 Hindi records in the source-only file.

7. **Are the 300 records ready for annotation?**  
   Not yet. All 300 remain marked `NEEDS HUMAN REVIEW` for source-extraction completeness and exact page-level verification.

8. **Are the Hindi judgments Hindi-authored?**  
   The staged Hindi records are labeled as Hindi translations of English judgments. They must not be presented as Hindi-authored judgments.

9. **How is original text protected?**  
   The staged records retain original text and SHA-256 hashes. Candidate generation writes to a separate candidate field/file and should reject any original/hash mismatch.

10. **What do PASS, FAIL and NEEDS HUMAN REVIEW mean here?**  
    `FAIL` indicates a configured high-risk marker difference; `NEEDS HUMAN REVIEW` indicates a possible change or uncertainty; `PASS` means only that configured checks found no difference. None is a legal opinion.

11. **How does it check obligations and permissions?**  
    It compares configured English and Hindi obligation/permission patterns and flags changes such as an obligation phrase becoming a permission phrase.

12. **How does it check conditions and exceptions?**  
    It scans for configured terms such as “if,” “unless,” “provided that,” “यदि” and “सिवाय,” then flags changed evidence spans or missing cues.

13. **How are dates and amounts handled?**  
    Number, date and time patterns are extracted and compared. Any detected change is a high-risk mechanical warning requiring source and human review.

14. **How are parties and legal terms checked?**  
    Conservative entity and legal-terminology patterns flag differences. These checks are incomplete, especially for Hindi, names in lowercase, and context-dependent legal terms.

15. **Why show evidence spans?**  
    Spans let a reviewer inspect the exact original and candidate text that triggered a cue instead of relying on an unexplained score.

16. **What does the displayed score represent?**  
    It is a deterministic heuristic signal based on detected cues, not a human rating, calibrated LMP score or model metric.

17. **How many human annotations are in the project?**  
    Zero. No human ratings or annotator identities were fabricated.

18. **Why is the annotation queue empty?**  
    Staged records are not imported sentence pairs, and no verified simplified candidates are ready to annotate.

19. **What database is used in the local demo?**  
    SQLite through SQLAlchemy. PostgreSQL and pgvector configuration and Alembic migrations are retained, but PostgreSQL is not running locally.

20. **What roles exist in the backend?**  
    Admin, Annotator and Researcher roles use signed bearer authentication and role checks on API endpoints.

21. **What is the difference between an annotation and an adjudication?**  
    An annotation is an individual reviewer’s submitted judgment. Adjudication resolves independent ratings; it must not be inferred from a model output.

22. **Why are no Pearson, RMSE, MAE or Spearman values shown?**  
    Those require actual model predictions against valid human-gold test labels. The required gold data and trained checkpoint do not exist yet.

23. **What is the role of TF-IDF, LaBSE and multilingual MPNet?**  
    They are planned generic similarity baselines. Similarity alone does not establish preservation of legal obligations or exceptions.

24. **What were the local model-pilot limitations?**  
    Tiny Aya Fire’s prior 10-clause pilot had multiple Hindi failures. Qwen 3.5 2B was stopped after one sample when memory free fell below the safety threshold. Neither is approved for bulk generation.

25. **What is the next research step?**  
    Visually verify source-page extracts, select and evaluate a multilingual generator on the same English and Hindi pilot clauses, obtain human review of candidate pairs, then collect genuine ratings before training or reporting metrics.
