# NyayaLens dual-review annotation guidelines

## Target and separate dimensions

The model target is **Meaning Preservation (LMP), integer 1–10**. Review the original and candidate in the same language and assess whether the candidate preserves the legal effect of the original. The same score scale applies to English and Hindi.

| Score | Label | Guidance |
|---:|---|---|
| 1–3 | Not Preserved | Material legal meaning is lost, reversed, contradicted, or invented. |
| 4–7 | Partially Preserved | The main idea remains, but a meaningful condition, scope, party, deadline, remedy, or other legal detail is changed or unclear. |
| 8–10 | Preserved | The material legal effect appears preserved; remaining differences are minor. A high score is not legal certification. |

Use the full range consistently: 1 = materially opposite/missing; 2 = severe distortion; 3 = major loss; 4 = substantial loss; 5 = mixed with a significant issue; 6 = partial preservation with notable ambiguity; 7 = mostly preserved with a material concern; 8 = preserved with minor concern; 9 = near faithful; 10 = all material meaning appears preserved. If evidence is insufficient, select **NEEDS HUMAN REVIEW** and explain why rather than guessing.

Readability and Legal Correctness remain **separate auxiliary dimensions, each 1–5**. Do not average, rescale, or otherwise combine them into LMP. The adjudicator assigns a separate final LMP 1–10 gold score; it is not automatically averaged from reviewer scores.

## Critical legal meaning errors

Mark the critical-error checkbox when applicable and select all observed categories: obligations, rights, prohibitions, negation, omission, contradiction, conditions, exceptions, scope, dates/deadlines, amounts/numbers, entities/parties, or hallucination. The error categories describe reviewer observations; they are not model predictions.

Record concrete evidence in the comment: what the original says, what the candidate says, and why the difference matters. Do not repair either text while annotating. Preserve the source wording exactly.

## Independent review and adjudication

1. Each eligible pair is rated independently by **two distinct authenticated reviewer accounts**. Reviewers do not see the other review before submitting. One account may not submit both primary reviews.
2. A reviewer submits the 1–10 LMP score, optional critical-error categories, separate 1–5 auxiliary ratings, explanation, and server timestamp. Duplicate submissions by the same reviewer are rejected; explicit edits are audited.
3. A separate researcher/admin adjudicator reviews both submissions and assigns a final 1–10 score with a rationale. The adjudicator must be a third account, different from both reviewers. The score is not automatically averaged.
4. Disagreement is surfaced for adjudication; an adjudication does not certify the clause as legally correct. Retain source verification and licensing as independent eligibility gates.

Historic legacy-scale submissions are immutable through the current annotation API and cannot be relabeled as 1–10. Use two distinct reviewer accounts with no existing submission for the pair; historical values remain available in audit/export data as legacy records.

The CSV template has two blank reviewer sections and a blank adjudication section for each of the 300 staged source IDs. Existing candidate text is labeled machine-generated/unverified; blank candidates remain `CANDIDATE_NOT_GENERATED`. All human fields start empty. This template is not an annotation dataset until people complete and attribute the fields.

## Training eligibility

Training export accepts only records with: a present candidate; source extraction and exact source wording verified by a human; approved reuse/license status; complete source URL/document ID/hash; verified judgment/document group and legal domain; two distinct reviewers with scores and timestamps; and a separately attributed, timestamped adjudication with rationale and a 1–10 gold score. Original SHA-256 must still match. Duplicate pair IDs and duplicate normalized text pairs are excluded. Nothing is auto-approved by a heuristic, import, or template generator.

## Local commands

Generate a blank/reproducible 300-row worksheet (does not touch the database):

```sh
backend/.venv/bin/python -m ml.create_dual_reviewer_annotation_template
```

Validate completed reviews and export only eligible gold, plus explicit exclusions:

```sh
backend/.venv/bin/python -m ml.export_adjudicated_gold \
  --input data/templates/dual_reviewer_annotation_300.csv \
  --output data/exports/adjudicated_gold.jsonl \
  --report reports/adjudicated_gold_readiness.json
```

The export command does not train. Do not manufacture missing reviewer IDs, timestamps, source verification, domain/group verification, license approvals, or candidate provenance to make a row pass.
