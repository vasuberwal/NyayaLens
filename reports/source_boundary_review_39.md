# Source-boundary review of the 39 flagged records

Date: 2026-11-30

## Review outcome

- Inspected all **39 flagged records** against their exact cited PDF pages: **35 Hindi regional translations** and **4 English judgments**. The Hindi documents are translations, not Hindi-authored judgments.
- Confirmed visible report headers and/or page folios in **38** extracts. The remaining numeric flag (`2023_10_724_741_HIN-P19`, `29`) is a paragraph reference in the body, not page furniture; it is retained. Footnote numbers that may belong to citations are also retained and marked in the row-level report.
- For all 39, the current source PDF SHA-256 matches the staged source hash, the original-text SHA-256 matches its stored value, and normalized original wording occurs on the cited PDF text page.
- Recomputed the original-text hashes across all **300** staged records: **300/300 match**. All 300 still have no candidate simplification; human rating and annotator fields remain null.

## Source-boundary handling

Original text and hashes were not edited, deleted, or overwritten. `derived_text_preview_only` in the JSON/CSV records a separate preview with only clearly identified report-header/folio lines suggested for removal; `suggested_artifact_removals` logs each exact line and `preserved_suspicious_body_or_footnote_lines` prevents stripping paragraph references or citation markers. This is a review derivative, not a replacement dataset, and has not been imported. The rows still need ordinary source/completeness review because these are judgment paragraphs and many include extraction/OCR defects beyond page furniture.

The 39 source pages were rendered and visually inspected in grouped page sheets, then checked against the source text layer. This confirms page-furniture placement, not legal completeness or authoritative legal effect.

## Model test gate

The only locally installed Ollama model is `qwen3:1.7b` (Q4_K_M). Separate five-sample English and Hindi tests both **failed** the generation gate. English had one promising smoke-test candidate, three with little demonstrated simplification, and one scope/context error. Hindi included entity/word corruption and a clear omission of sentencing details. Do not generate all 300 simplifications with this model. Details: `reports/local_simplification_test_qwen3_1_7b.md` and `.json`.

## Artifacts

- Row-level, exact original text, hashes, PDF coordinates, findings, and preview: `reports/source_boundary_review_39.json`
- CSV rendition: `reports/source_boundary_review_39.csv`
- Test outputs and screening notes: `reports/local_simplification_test_qwen3_1_7b.json`

No database changes were made.
