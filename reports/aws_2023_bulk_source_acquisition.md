# AWS 2023 source acquisition — 300 original text units

Date: 2026-11-30

## Results

The official 2023 AWS indexes were inspected. The English index lists 854 judgment PDFs. The regional index lists 2,419 PDFs, including 796 Hindi (`_HIN`) files, all with a matching English filename in the index. The AWS Open Data Registry and source repository state the corpus license as CC BY 4.0. Preserve attribution, direct object URLs, and disclose later adaptations. The source repository advises considerate download behavior; downloads here were sequential and resumable.

The pipeline downloaded **310 of 310 PDF files** (the 300-document manifest plus 10 buffer files); the download report records each URL, path, status, and SHA-256. One source record was selected per language per judgment until the staged target contained exactly **150 English and 150 Hindi original text units**. All Hindi records are official regional translations of English judgments; no Hindi-authored judgments are claimed.

## Current counts

| Stage | English | Hindi | Total |
|---|---:|---:|---:|
| Official PDF objects available in 2023 index | 854 | 796 Hindi objects | 1,650 relevant language objects |
| PDF files downloaded successfully (includes buffer) | 156 | 154 | 310 |
| Paragraph candidates extracted before selection | 152 | 152 | 304 |
| Source paragraphs selected for target | 150 | 150 | 300 |
| Simplification candidates for target | 0 | 0 | 0 |
| Complete original-simplification pairs | 0 | 0 | 0 |
| Human ratings | 0 | 0 | 0 |
| Database imports | 0 | 0 | 0 |

There were 6 source PDFs in the initial manifest for which this numbered-paragraph extractor did not find a suitable block. Ten genuine source PDFs were downloaded as a buffer. The final 300 are source-only paragraph records, not complete sentence pairs.

## Provenance and extraction quality

Every selected record carries a direct PDF URL, metadata URL, judgment citation/title, source file, source SHA-256, language and translation provenance, paragraph number, PDF page, exact extracted text, original text SHA-256, extraction method, corpus license, attribution, and null human fields. Original wording was not paraphrased or manually corrected.

All 300 selected paragraph extracts are marked `NEEDS HUMAN REVIEW`. Only the earlier `RAM LAL` pilot paragraphs were visually compared against their page images. The 300 selected pages have not undergone visual/OCR verification; text-layer headers, footers, OCR errors, or incomplete blocks may remain. They are not imported into the annotation database and must not be described as verified legal clauses yet.

The AWS metadata page states that Hindi regional translations are reproduced under approval of Vidhi Sahitya Prakashan / Department of Legislative Affairs, are for general information, and have no legal effect for compliance or enforcement. That warning is copied into each Hindi record. Retain it, preserve translation status, and cross-check legal meaning against the English judgment. These Hindi records are not presented as Hindi-authored judgments.

## Simplification blocker

Qwen3 1.7B was tested on five authentic Hindi clauses across five prompt/decoding configurations. All 25 outputs crossed the Devanagari script check, but conservative content inspection found unchanged text, a possible procedural omission, a changed conjunction, a spelling error, and incomplete/commentary output. The target 300 have **not** been simplified. A stronger local model must pass the same test before generating the Hindi half. See `reports/hindi_llm_prompt_test.md`.

## Files

- Selected 300 source-only records: `data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl` and `.csv`
- All paragraph candidates: `data/acquisition/extracted/aws_supreme_court_2023_source_only_all.jsonl` and `.csv`
- Six documents with no suitable numbered extract: `data/acquisition/extracted/aws_supreme_court_2023_source_only_all.excluded.jsonl`
- 300-document and supplemental manifests: `data/provenance/aws_supreme_court_2023_150_en_150_hi.jsonl`, `data/provenance/aws_supreme_court_2023_source_supplement.jsonl`, and combined manifest
- Per-document download/checksum progress: `reports/aws_2023_download_summary.jsonl` and `.csv`
- Hindi model prompt test: `reports/hindi_llm_prompt_test.md` and `.json`

No final bulk verification was run and nothing was imported.
