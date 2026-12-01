# Model workflow

```mermaid
flowchart TD
  Sources[Verified public legal sources] --> Candidate[Candidate English and Hindi pairs]
  Candidate --> Assign[Blinded annotation queue]
  Assign --> R1[Annotator A: one rating per pair]
  Assign --> R2[Annotator B: independent rating]
  R1 --> Check{At least two independent ratings?}
  R2 --> Check
  Check -->|No| Queue[Remain pending]
  Check -->|Yes| Review[Researcher adjudication]
  Review --> Gold[Adjudicated human gold]
  Gold --> Group[Document / provision grouped split]
  Group --> Train[XLM-R paired regression: SmoothL1]
  Group --> Test[Locked test IDs]
  Train --> Best[Best validation checkpoint]
  Best --> Evaluate[TF-IDF / LaBSE / MPNet / XLM-R]
  Test --> Evaluate
  Evaluate --> Metrics[Pearson / Spearman / RMSE / MAE]
  Fixtures[Separate identity, unrelated and 15 challenge fixtures] --> Sanity[Fixture-only sanity and qualitative diagnostics]
```

Gold data is exported only from adjudicated pairs. Grouped manifests store source groups, train/validation/test IDs, seed and a SHA-256 of input JSONL. The locked test row file is never overwritten by the split command. Challenge fixtures never enter training or gold metrics.
