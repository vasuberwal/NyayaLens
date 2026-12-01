# NyayaLens dataset pipeline (300 source-gated records)

This workflow stages exactly 150 English and 150 Hindi records, generates same-language machine candidates with local Ollama, and runs bulk verification only after the full set is generated. It does not create human ratings or import records automatically.

## Source access diagnosis and reproducible download

The previous S3 `Could not resolve host` result was caused by the restricted shell network context. In a network-enabled shell, DNS resolves `indian-supreme-court-judgments.s3.amazonaws.com`, `s3.ap-south-1.amazonaws.com`, and `registry.opendata.aws`; both bucket and Registry respond over HTTPS. A regional path-style HEAD request to the same metadata index returned HTTP 200 (`Content-Length: 27475`):

`https://s3.ap-south-1.amazonaws.com/indian-supreme-court-judgments/metadata/tar/year=2023/metadata.index.json`

Verified same-object alternatives are:

- Virtual host: `https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/metadata/tar/year=2023/metadata.index.json`
- Regional path style: `https://s3.ap-south-1.amazonaws.com/indian-supreme-court-judgments/metadata/tar/year=2023/metadata.index.json`
- AWS CLI, no account required: `aws s3 cp --no-sign-request s3://indian-supreme-court-judgments/metadata/tar/year=2023/metadata.index.json ./metadata.index.json`

The source documentation describes individual English and regional PDFs under `data/pdf/year=YYYY/english/` and `data/pdf/year=YYYY/regional/`, with Hindi filenames suffixed `_HINDI.pdf`. For a reproducible manual retrieval, first list that official dataset path:

```sh
aws s3 ls --no-sign-request s3://indian-supreme-court-judgments/data/pdf/year=2023/regional/
```

Then download only a selected, verified source object:

```sh
aws s3 cp --no-sign-request \
  s3://indian-supreme-court-judgments/data/pdf/year=2023/regional/EXACT_SOURCE_FILENAME_HINDI.pdf \
  data/acquisition/raw/EXACT_SOURCE_FILENAME_HINDI.pdf
```

Replace the filename only with one returned by the listing. Avoid downloading the full archive. The Registry lists CC BY 4.0; preserve attribution and the source judgment URL. Hindi e-SCR versions are official Hindi translations of judgments originally delivered in English in some cases; label their translation status and linked judgment identifier explicitly. Do not use the translation as a simplification.

In this run, only the 2023 metadata index was fetched (27,475 bytes); no judgment document was downloaded and no clauses were counted toward the target. The original DNS error was a restriction of the sandboxed shell: the same host resolved and HTTPS returned 200 from a network-enabled shell. The regional path-style endpoint above is the tested alternative for the same S3 object, not an alternate corpus.

## Local model

This Mac is Apple M3, 8 GB RAM, with about 725 GiB free storage. Ollama 0.40.19 is installed and the local service listens on `127.0.0.1:11434`. The selected model is `qwen3:1.7b` (Q4_K_M, approximately 1.4 GB in the Ollama library). Use only the local API:

```sh
OLLAMA_HOST=127.0.0.1:11434 ollama serve
```

The pipeline defaults to `NYAYALENS_OLLAMA_BASE_URL=http://127.0.0.1:11434` and `NYAYALENS_OLLAMA_MODEL=qwen3:1.7b`. The local API version was verified as 0.40.19, and `qwen3:1.7b` (Q4_K_M, approximately 1.4 GB) is installed. Hindi now uses a Hindi-native prompt, deterministic decoding, Devanagari language checking, no-commentary checks, and incomplete-output rejection. The 25-call test across five authentic Hindi provisions is in `reports/hindi_llm_prompt_test.json` and `.md`: all outputs were in Hindi, but the model did not reliably produce complete, faithful, useful simplifications. Do not count its candidates as accepted. A 4B model trial is recommended before production generation. The model produces candidate simplifications only; source verification and human annotation remain separate.

The 2023 AWS corpus metadata and English/regional indexes are saved under `data/acquisition/raw/aws_s3/metadata/`. One English judgment and its corresponding Hindi translation were downloaded and inspected; report and extracted paragraph records are in `reports/aws_source_acquisition_pilot.md` and `data/acquisition/extracted/aws_s3_ram_lal_paragraph_pilot.jsonl`. The Hindi text is explicitly a translation and carries the source's non-authoritative-use disclaimer. The 300-record target has not been collected, generated, bulk-verified, or imported.

## Input schemas and commands

`download` accepts `data/provenance/source_documents.jsonl`, one JSON object per document, with `document_id`, `source_name`, `source_url`, `download_url`, `source_file`, `language`, `document_title` (or legacy `act_name`), `license`, `license_status`, and `license_evidence_url`. Only `license_status: reviewed_approved` is downloaded. An optional `expected_sha256` is checked. Partial `.part` files are retained and resumed with curl's HTTP Range support; curl uses the Mac system trust store.

`collect` accepts `data/candidates/source_clauses.jsonl`. Each record must include `record_id`, `source_name`, `source_url`, `act_name`, `section_number`, `source_page`, `language`, `domain`, `license`, `license_status`, `license_evidence_url`, `source_file`, `source_sha256`, `group_key`, and exact `original` text. It checks source file hashes, records an immutable `original_sha256`, rejects unapproved terms and duplicate IDs/text, and writes a CSV and JSONL staging file. It may hold partial collection progress; generation remains gated on exactly 300 eligible rows, 150 per language.

```sh
cd /Users/vasuberwal/NyayaLens
backend/.venv/bin/python ml/bulk_dataset_pipeline.py download
backend/.venv/bin/python ml/bulk_dataset_pipeline.py collect --require-target
backend/.venv/bin/python ml/bulk_dataset_pipeline.py simplify
backend/.venv/bin/python ml/bulk_dataset_pipeline.py verify
```

`simplify` appends each completed record durably to JSONL, skips completed records on resume, and stops if an original differs from its immutable hash. It writes the CSV export and a failure JSONL. Production mode refuses to run unless the complete approved 150/150 set exists.

`verify` refuses to run unless it receives all 300 generated records. It emits one record-level report in `reports/bulk_verification.jsonl` and `.csv`, plus a summary JSON. Statuses are `PASS`, `FAIL`, or `NEEDS HUMAN REVIEW`. `PASS` means only that configured automated checks passed; it never means legal equivalence is established. Marker diffs, OCR uncertainty, page mismatch, near duplicates, and unresolved semantic questions are sent to human review. The report marks legal correctness as not established.

The pipeline does not import to SQLite/PostgreSQL. Import remains a separate, audited step after source/license/validation review, and all human-rating fields remain null until actual reviewer submissions.

## 2023 AWS Supreme Court source batch

The source indexes and metadata tar are retained under `data/acquisition/raw/aws_s3/metadata/`. The deterministic manifest builders are `ml/build_aws_judgment_manifest.py` and `ml/build_aws_judgment_supplement.py`. The checked-in manifests identify real English PDFs and matching Hindi regional translations. Downloads are resumable and recorded per document. The batch downloaded 310 objects (300 manifest records plus 10 buffer documents); extraction produced 304 paragraph candidates, and the staged selection contains exactly 150 English and 150 Hindi source-only paragraphs.

Use `ml/extract_aws_judgment_paragraphs.py` and `ml/select_aws_300_source_records.py` to reproduce the source-only stage. The selected source records are in `data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl` and `.csv`. They are all marked `NEEDS HUMAN REVIEW` because paragraph boundaries and Hindi text extraction have not been visually verified page-by-page. No simplifications have been generated for these 300 records, no bulk verification has run, and they have not been imported. Hindi records are explicitly translations and carry the source disclaimer.
