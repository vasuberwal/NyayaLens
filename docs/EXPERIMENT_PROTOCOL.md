# Experiment protocol

No empirical model results exist yet. All measured evaluation must use real adjudicated human gold. The CLI reports an experiment as pending if gold, locked splits or model artifacts are missing. Curated challenge and sanity fixtures are diagnostic inputs, never gold.

## Data and split protocol

Gold JSONL rows must include pair ID, original and candidate text, source-group key and level, language, domain, candidate provenance, source document ID/URL/hash, approved license metadata, source-verification flag and original-text SHA-256, adjudication status and ID, at least two independent raters, a `gold_label_source` of `human_adjudication`, and an explicitly declared 1–10 gold score. `ml.data.read_gold` rejects non-adjudicated or model-labeled rows, synthetic fixture provenance, invalid scores/languages, missing group keys, unverified or unapproved sources, hash mismatches, duplicate IDs, and duplicate normalized pairs. Use `ml.make_splits` to write a manifest plus row files. Keep manifests immutable and versioned; source judgment/document groups may not cross train/validation/test. The trainer checks the data hash, exact split coverage, duplicate assignments, and group disjointness. For domain generalization, the test domain is held out in full and the training/validation groups are checked separately.

**Current data gate:** the audit found 32 historic annotation submissions, zero adjudications, zero eligible gold rows, and no completed experiment runs. All 300 staged source extracts remain pending source verification; only 32 have candidate text. The current protocol now uses one **1–10 LMP** training target, plus separate 1–5 readability and legal-correctness dimensions. Historic ratings are explicitly tagged legacy by migration and are never rescaled. Each gold record requires two independent reviewers plus a separate adjudicator assigning a 1–10 score. The current database `group_key` values are page/paragraph-specific; the source judgment/document group and translation linkage must be human-verified before splitting. Training code now supports early stopping and checkpoint resume, but has not been exercised with model weights or real gold. See [the audit](../reports/XLMR_TRAINING_READINESS_AUDIT_20261201.md).

```sh
python -m ml.make_splits --gold data/exports/gold.jsonl \
  --out data/splits/locked_v1.json --seed 42
python -m ml.train --gold data/exports/gold.jsonl \
  --split-manifest data/splits/locked_v1.json --out models/xlmr-locked
python -m ml.evaluate_run --train data/splits/locked_v1.train.jsonl \
  --test data/splits/locked_v1.test.jsonl --checkpoint models/xlmr-locked \
  --include-transformers --out reports/baseline_comparison.json
python -m ml.run_experiment --experiment all --gold data/exports/gold.jsonl \
  --split-manifest data/splits/locked_v1.json --checkpoint models/xlmr-locked
```

Evaluation computes Pearson correlation, Spearman correlation, RMSE and MAE. TF-IDF vocabulary is fitted on training text only. The evaluator checks test IDs and source groups against training rows and checks XLM-R checkpoint split IDs against supplied rows. LaBSE and multilingual MPNet are optional downloads; their outputs are sentence similarity baselines scaled to the 1–10 interval, not fine-tuned models.

## Five assignment experiments

1. **Generic similarity vs JUDGEBERT-inspired regression:** compare TF-IDF, LaBSE, multilingual MPNet and the trained XLM-R cross-encoder on identical held-out human-gold pairs. Preserve per-system metrics and the same test IDs.
2. **English vs Hindi:** report language-stratified test sample counts and all four metrics; inspect script/tokenization coverage. Do not infer parity from overall scores.
3. **Legal-domain generalization:** create a domain holdout, for example contracts training and consumer protection test, without shared source groups. Required commands:

   ```sh
   python -m ml.make_splits --gold data/exports/gold.jsonl \
     --test-domain consumer --out data/splits/consumer_holdout.json
   python -m ml.train --gold data/exports/gold.jsonl \
     --split-manifest data/splits/consumer_holdout.json --out models/contracts_to_consumer
   python -m ml.evaluate_run --train data/splits/consumer_holdout.train.jsonl \
     --test data/splits/consumer_holdout.test.jsonl --checkpoint models/contracts_to_consumer \
     --out reports/domain_generalization.json
   ```

4. **Sanity checks:** compare identity and unrelated/hard-unrelated fixtures. `python -m ml.run_experiment --experiment sanity` writes software behavior diagnostics and marks them `fixture_only`; these are not human ratings or research metrics.
5. **At least 15 difficult legal cases:** `data/fixtures/challenge_cases.jsonl` contains 15 curator-authored cases with expected risk categories. `python -m ml.run_experiment --experiment qualitative` emits detector output for review. It is a qualitative fixture analysis, not an empirical error rate and not a substitute for errors sampled from human-gold test predictions.

## Training and reporting

`ml.train` fine-tunes an XLM-R paired-input scalar regressor with a sigmoid mapping into [1, 10], SmoothL1 loss and best validation RMSE checkpoint selection. It records configuration, history, split IDs and dataset hash. The test set remains untouched during checkpoint selection. The system does not yet provide calibrated bootstrap confidence intervals or MLflow run logging; add these only with an explicit analysis protocol and report uncertainty when sample size supports it.

Never report a result until the actual command has completed and its output is inspected. Keep failed, incomplete and pending runs separate from completed model results. Never copy fixture diagnostic rates into research tables.
