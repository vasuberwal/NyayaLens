# Project presentation (12-slide source)

1. **NyayaLens** — Explainable multilingual legal meaning preservation.
2. **Problem** — Simplification can alter a legal effect even where wording remains similar.
3. **Research gap** — Extend beyond French insurance; English/Hindi, India, domain generalization, context.
4. **Research question** — Do legal-specific models outperform generic similarity on human judgments?
5. **System** — FastAPI, PostgreSQL/pgvector schema, Next.js workbench, optional MLflow/model pipeline.
6. **Data integrity** — candidate ≠ annotated ≠ adjudicated gold; 300 pair target, 150 per language.
7. **Annotation rubric** — independent 1–10 scores, risk tags, rationale, reviewer adjudication.
8. **Model and baselines** — XLM-R paired regression; multilingual MPNet and LaBSE; none trained yet.
9. **Evidence demo** — obligation, negation, condition, exception, date, amount and entity spans.
10. **Five experiments** — model comparison, languages, held-out domain, sanity, difficult cases.
11. **Results and limitations** — Not yet evaluated; no human gold or research metrics claimed.
12. **Next steps** — verify sources, annotate, adjudicate, train, run grouped locked evaluation, report uncertainty.

See `SPEAKER_SCRIPT.md` for narration. Generate actual PPTX only after a presentation authoring runtime is available; this Markdown is the editable content source, not a claimed PPTX deliverable.
