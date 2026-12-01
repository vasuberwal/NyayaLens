# NyayaLens dataset preparation — current status

Date: 2026-11-30

## Hindi model test

Qwen3 1.7B was tested with five Hindi-native prompt/decoding configurations on five source-backed Hindi provisions from the existing Gazette pilot (25 calls). All 25 outputs crossed the Devanagari script threshold, but the model did not reliably produce complete and faithful simplifications: outputs included unchanged originals, a possible procedural omission, a changed conjunction, a spelling error, and explanatory/truncated text. The selected model is not approved for the target Hindi generation. See `reports/hindi_llm_prompt_test.md` and `.json`.

Next model trial recommendation: Qwen3 4B (2.5 GB quantized, Hindi included in Qwen3's listed language support), with Gemma 3 4B (3.4 GB, multilingual) as a different-family alternative. Neither has been installed or tested here.

## Source acquisition

The AWS 2023 indexes list 854 English PDFs and 796 Hindi regional translation PDFs with matching English objects. The corpus is listed under CC BY 4.0 by the AWS Open Data Registry and corpus repository. The source metadata says the Hindi regional texts are translations, reproduced under approval, informational, and without legal effect for compliance/enforcement; those labels and warnings are retained.

The initial 300-object manifest plus ten buffer PDFs downloaded successfully (310 files; zero download failures). The extractor found 304 numbered paragraph candidates (152 per language); six source files lacked a suitable numbered paragraph in the text layer. A deterministic selection produced exactly 300 source-only text records (150 English, 150 Hindi). All 150 Hindi records are explicitly labelled official translations of English judgments. Originals remain text-layer extractions with hashes and page references, and all 300 are marked `NEEDS HUMAN REVIEW`; only the separate two-paragraph Ram Lal pilot was visually compared. The 300 target pages have not undergone page-by-page visual verification.

## Counts

| Stage | English | Hindi | Total |
|---|---:|---:|---:|
| Judgment PDFs downloaded (310 includes buffers) | 156 | 154 | 310 |
| Source paragraphs selected | 150 | 150 | 300 |
| Simplification candidates for target | 0 | 0 | 0 |
| Complete original-simplification pairs | 0 | 0 | 0 |
| Human ratings | 0 | 0 | 0 |
| Bulk-verified records | 0 | 0 | 0 |
| Database imports | 0 | 0 | 0 |

The English/Hindi paragraph records from one judgment are translations, not simplification pairs. Each target text needs its own same-language simplified candidate. No human ratings were created.

## Blocker and next steps

1. Evaluate a 4B local model on the same five Hindi clauses. Do not start bulk Hindi generation until it produces complete Hindi candidates without omissions or unsupported additions.
2. Visually verify the 300 source-page extracts, especially Hindi, and reject or repair only by comparing against source-page images. The original extracted wording remains preserved in the source-only files.
3. Generate 300 machine-labeled simplification candidates with resumable progress, retaining original hashes and null human fields.
4. Run the comprehensive bulk verification after all 300 source/candidate records exist; review all flagged rows. No final bulk verification or database import has run.

## Files

- Bulk acquisition report: `reports/aws_2023_bulk_source_acquisition.md` and `.json`
- Hindi model results: `reports/hindi_llm_prompt_test.md` and `.json`
- Selected source-only target: `data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl` and `.csv`
- Resumable download log: `reports/aws_2023_download_summary.jsonl` and `.csv`
- Model/pipeline scripts: `ml/bulk_dataset_pipeline.py`, `ml/build_aws_judgment_manifest.py`, `ml/build_aws_judgment_supplement.py`, `ml/extract_aws_judgment_paragraphs.py`, `ml/select_aws_300_source_records.py`
