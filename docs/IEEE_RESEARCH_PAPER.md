# NyayaLens: Explainable Multilingual Legal Meaning Preservation Workbench

**CSET 346 — Natural Language Processing**  
**Research prototype paper — empirical evaluation pending human data collection**

## Abstract

Legal text simplification is useful only when it improves access without changing the rights, duties, exceptions, conditions, or scope expressed by the source. General semantic similarity can miss a small lexical change with a large legal effect. This paper presents NyayaLens, a research workbench designed to study legal meaning preservation (LMP) in English and Hindi Indian legal text. The system combines (i) an annotation and adjudication workflow, (ii) provenance-aware pair storage and source-grouped data splits, (iii) a planned XLM-R cross-encoder regressor, (iv) TF-IDF, LaBSE, and multilingual MPNet baselines, and (v) a deterministic bilingual evidence layer that highlights candidate changes in legally material elements. The work extends the French insurance setting of JUDGEBERT rather than reproducing its experiments. The current workspace contains software challenge fixtures but no verified legal corpus and no human ratings. Consequently, all human-gold metrics and model comparisons are explicitly pending. The software is a research aid, not legal advice or a certificate of legal equivalence.

**Index Terms—** Legal NLP, legal meaning preservation, text simplification, explainability, Hindi, XLM-RoBERTa, human evaluation.

## I. Introduction

Legal language contains distinctions that ordinary semantic similarity may smooth over. “Shall” and “may” can differ by one word while changing an obligation into permission. Omitting an exception, changing a deadline, or replacing a named party can similarly change a clause's effect while leaving most words intact. A useful assessment must therefore compare the original with its reformulation and expose evidence for a reviewer.

JUDGEBERT introduced LMP as a dedicated evaluation task for legal text simplification and released FrJUDGE, a collection of French property-damage insurance sentence pairs with human ratings. Its study reports weak human agreement on LMP and motivates a cautious interpretation of score 10 as meaning that preservation tends to hold [1]. The target project asks: **How effectively can a JUDGEBERT-inspired model assess legal meaning preservation in English and Hindi Indian legal text, across legal domains, and does it outperform generic semantic-similarity baselines?**

NyayaLens extends the language and jurisdiction, makes legal-element evidence visible, and sets up human annotation and domain-held-out evaluation. The present implementation makes no empirical effectiveness claim. The project database is empty of adjudicated human examples. The displayed comparison score is a labeled heuristic fallback until a trained checkpoint exists.

## II. Related Work and Project Scope

JUDGEBERT is a regression metric built by fine-tuning CamemBERT on paired French legal text. The paper describes 297 examples, five French-speaking law-student annotators, and a 1–10 LMP scale; it reports Krippendorff's alpha of 0.10 for the LMP ratings [1]. The paper further describes its paired-text input and 60/10/30 train, validation, and test partitions over ten seeds. This context supports two design decisions here: preserve rater disagreement and group records by originating legal source before splitting.

The multilingual backbone selected for the planned model is XLM-RoBERTa, pretrained across languages and released as a multilingual RoBERTa variant [2]. The two sentence-embedding baselines are `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` and LaBSE [3], [4]. Their cosine similarities are mapped to the 1–10 display range for comparison only; that mapping is not an LMP calibration. A word and n-gram TF-IDF cosine baseline is also implemented to provide a lightweight lexical comparator.

The project targets English and Hindi, and two Indian legal domains: contracts/obligations and consumer protection. Candidate source documents must be checked individually for version, publisher, language and reuse terms before inclusion. Translation alignment is useful for terminology coverage but is not a human LMP judgment and is not accepted as a simplified same-language pair.

## III. Dataset and Human Evaluation Protocol

### A. Source provenance

Each source document records title, jurisdiction, domain, URL, publisher, language, publication/effective dates when available, license or terms, retrieval time, and SHA-256 when the source bytes are actually held. Pair records retain source-document references, section/provision group keys, language, domain, contexts, provenance and dataset version. A source registered by URL without its bytes has no claimed source-file checksum. The candidate source register names India Code and official Hindi legal versions for later review; neither has been ingested in this workspace.

The upstream FrJUDGE release was reviewed as a research reference, not used. Its repository README displays fields for single-sentence binary grammaticality (`label`, `sentence`, `source`, `category`) and points to a root dataset file, while the paper describes original/simplified pairs with LMP, simplicity and characterization annotations. The listed release is `datastore/released/FrJUDGE.jsonl` and its web file view reports 1,485 lines. Since the raw row contents were not accessible for direct schema inspection, NyayaLens deliberately does not create an importer or train on that release. Its README identifies CC BY-NC-SA 4.0 terms [5].

### B. Annotation and adjudication

The target is at least 300 pairs, with at least 150 English and 150 Hindi pairs and both legal domains represented in each language. Annotators work independently on blinded queues. An account can submit only one rating for a pair. The form records an integer 1–10 score, rationale, confidence, and zero or more error tags. A researcher may adjudicate only after two independent human submissions. Candidate, synthetic fixture, machine-assisted candidate, human-annotated, and adjudicated states remain distinct. Synthetic fixtures cannot become adjudicated gold through the API.

The score rubric adapts the conservative interpretation used by JUDGEBERT: 10 indicates that meaning tends to be preserved, not that equivalence is certified. Annotators judge the submitted text and note missing context rather than inventing it. The interface stores disagreement variance and exposes a Krippendorff ordinal alpha summary only when multiple items have independent ratings. This coefficient is undefined or uninformative for insufficient coverage, so the API reports an explicit insufficient-data status rather than a fabricated value.

### C. Cleaning and leakage prevention

Before a study run, the team must verify language, legal source, section context and reuse terms; normalize whitespace and Unicode for duplicate review; and inspect near-duplicates. `group_key` identifies the originating document/provision. The split utility assigns groups, not rows, to train, validation and locked test. The manifest stores seed, group membership, pair IDs and a SHA-256 of the gold input. Evaluation rejects synthetic/non-adjudicated rows, pair-ID overlap, source-group overlap and a checkpoint whose recorded test IDs differ from the requested test file.

## IV. System and Model

### A. Application architecture

The workbench uses a Next.js browser client, a FastAPI v1 service, SQLAlchemy persistence, Alembic migrations, and PostgreSQL 16 with the pgvector extension. The schema includes accounts and roles, source documents, sentence pairs, annotations, adjudications, predictions, model-run records, embeddings and append-only audit events. pgvector stores 768-dimensional embeddings with an HNSW cosine index; it supplements, rather than replaces, source text and relational provenance. A local SQLite adapter supports isolated development/tests. Docker Compose runs PostgreSQL and the API and frontend services.

The API uses short-lived HMAC-signed bearer tokens, scrypt password hashes, database-backed roles (`admin`, `annotator`, `researcher`), validation, CORS allowlisting, upload allowlists and size limits. The first administrator is provisioned by an explicit command using environment credentials. Uploads are extracted locally with PyMuPDF, and extracted text is marked for user review. No external LLM is called by default.

### B. XLM-R cross-encoder

The planned main model is named **NyayaLens-XLMR (JUDGEBERT-inspired)**. The tokenizer receives the original and simplified clauses as paired sequences. XLM-R's first-token representation is passed through dropout and a scalar regression head. The output map is `1 + 9 × sigmoid(logit)`, guaranteeing a result in [1,10]. Training uses SmoothL1 loss, AdamW, a fixed seed, a maximum sequence length of 256, validation-selected checkpoint, and a configurable small batch size. CPU, CUDA and Apple MPS are detected. Training accepts only adjudicated JSONL and an explicit grouped manifest. No checkpoint is present in this workspace.

### C. Baselines

TF-IDF fits its vocabulary on training text only and computes cosine similarity between the two clauses. LaBSE and multilingual MPNet encode each side and compare cosine similarity; their model downloads are optional and lazy. Cosine is linearly mapped from [−1,1] to [1,10] for display/evaluation. Because the human scale has not been used to calibrate these baselines, the normalized values are not described as calibrated LMP scores.

### D. Deterministic evidence

The bilingual evidence analyzer applies rules for obligations, permissions, prohibitions, conditions, exceptions, scope, deadlines, amounts, cross-references, and English named entities. Each rule emits source and target character offsets plus a template description. The score fallback is an explicit software-plumbing heuristic; it must not be confused with XLM-R. Pattern absence cannot establish equivalence. An optional retrieval of reviewed examples is contextual support, never legal proof.

## V. Experimental Protocol

**Experiment 1—Baselines and regression.** Compute Pearson, Spearman, RMSE and MAE for TF-IDF, LaBSE, MPNet and XLM-R on the same locked test pair IDs. The normalized similarity scores are compared as predictors, not as calibrated legal judgments. A model-comparison result is marked incomplete when one or more named systems were not run.

**Experiment 2—Language.** Report the same metrics and sample counts separately for English and Hindi. Discuss differences in script, tokenization, coverage and domain composition. One-item subgroups cannot support Pearson or Spearman; those values remain undefined.

**Experiment 3—Legal-domain generalization.** Generate a group-disjoint manifest that trains on one domain and holds out the other. The checkpoint records its train and test IDs and held-out domain. A context experiment, if conducted, must be a separate run and must keep the same test pair IDs across sentence-only and contextual inputs.

**Experiment 4—Sanity checks.** Evaluate identical and unrelated pairs separately from human gold. Report the share of identical pairs at or above 9.9 and unrelated pairs at or below 1.1 for each available scorer. The five currently supplied sanity cases are hand-authored diagnostic fixtures, not a statistical sample.

**Experiment 5—Qualitative error analysis.** The fifteen fixtures cover obligation/permission, omission, hallucination, contradiction/negation, condition, exception, scope, deadline, amount, party/entity, Hindi negation, and cross-reference changes. Their expected tags are curator-authored test metadata. Detector hits are software diagnostics, not a human-labeled error-classification F1.

## VI. Results

**Not yet evaluated on human gold.** This workspace contains no verified public source clauses, no genuine human ratings, no adjudicated pairs, and no trained XLM-R checkpoint. Therefore, this paper reports no Pearson, Spearman, RMSE, MAE, human agreement, model ranking, or legal-error precision/recall/F1 on the intended study. The current fixture runner produced an identity behavior check for the heuristic only; this result is test plumbing and is not included as a research finding. Reproduction commands are in `docs/EXPERIMENT_PROTOCOL.md` and `README.md`.

## VII. Error Analysis and Limitations

The rule engine can miss paraphrases, scope expressed without configured terms, and Hindi morphology not represented in its patterns. It can also flag a benign lexical change. Character offsets provide evidence traceability but do not constitute a legal interpretation. XLM-R pretraining does not guarantee reliable legal reasoning in either language. Model and baseline behavior will depend on source coverage, annotator composition, context, and group split design. A corpus target alone does not guarantee adequate domain or group counts.

The local role bootstrap is for project administration and should be paired with deployment secret management. Uploads may contain confidential information; operators should use authorized public or consented materials. No legal conclusion should be automated from a score. Data retention, private-document storage, language coverage beyond standard Hindi, and bias across legal subdomains require further review.

## VIII. Conclusion and Remaining Study Work

NyayaLens implements the research workflow needed to evaluate bilingual LMP while separating candidates, human judgments and fixtures. It provides the database-backed annotation path, grouped data split safeguards, three baseline methods, an XLM-R training pipeline, evidence rules and five experiment entry points. The central research question remains unanswered until the team verifies reusable Indian legal sources, collects and adjudicates at least 300 English/Hindi pairs, trains the model and runs all methods on the same locked test. The current prototype should be used to triage text for expert review, not to certify legal meaning.

## References

[1] D. Beauchemin, M. Albert-Rochette, R. Khoury, and P.-L. Déziel, “JUDGEBERT: Assessing Legal Meaning Preservation Between Sentences,” *Proc. EMNLP*, pp. 92–118, 2025, doi: 10.18653/v1/2025.emnlp-main.5.

[2] A. Conneau et al., “Unsupervised Cross-lingual Representation Learning at Scale,” *Proc. ACL*, pp. 8440–8451, 2020.

[3] F. Feng et al., “Language-agnostic BERT Sentence Embedding,” *Proc. ACL*, pp. 878–891, 2022.

[4] `sentence-transformers/paraphrase-multilingual-mpnet-base-v2`, Sentence Transformers model card, Hugging Face. Accessed 2026-11-27.

[5] GRAAL-Research, “JUDGEBERT dataset and source repository,” GitHub; repository README identifies the released dataset terms as CC BY-NC-SA 4.0. Accessed 2026-11-27.
