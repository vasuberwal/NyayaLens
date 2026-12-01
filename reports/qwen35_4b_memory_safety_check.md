# Qwen3.5 4B Q4_K_M memory safety check

Date: 2026-11-30

## Decision

**STOP: I did not download or load Qwen3.5 4B Q4_K_M, and did not run the ten-clause test.** This is a memory safety stop, not a model-quality result.

## Machine and model availability

- MacBook Pro M3, 8 GB unified memory.
- macOS `memory_pressure`: **44% system-wide free** at inspection, approximately 3.5 GB of 8 GB (a dynamic estimate, not an allocation guarantee).
- Disk available: **719 GiB**. Storage is sufficient.
- Ollama `0.40.19`; installed models were Tiny Aya Fire Q4_K_M (2.1 GB) and Qwen3 1.7B (1.4 GB).
- Ollama lists `qwen3.5:4b-q4_K_M` at **3.3 GB**. That is the weight download size, not total runtime memory.
- Planning estimate for 4K context: roughly **3.8–4.5 GB** for weights plus runtime/workspace and context cache. This is an engineering estimate, not an official requirement. Qwen3.5 advertises a 256K context, which is not an appropriate setting on this machine.

With about 3.5 GB free at the measured moment, the model file alone is nearly the entire free-memory budget. Runner memory and context cache would likely push macOS into memory compression and swap. I therefore did not pull or load it.

## Requested 10-pair test

The same ten IDs from `reports/tiny_aya_fire_10_clause_test.json` were not run with Qwen3.5 4B because the model failed the memory-safety gate. No Qwen3.5 quality comparison can be reported. The per-ID not-run list is in the JSON sidecar. Tiny Aya Fire results remain in the previous report; they were not changed.

## Lower-memory pilot candidate

Ollama lists `qwen3.5:2b-q4_K_M` at **1.9 GB**. Suggested command for a future, controlled sample test:

```bash
ollama run qwen3.5:2b-q4_K_M
```

Start with a 4K context and observe macOS memory pressure. This is only a candidate for the same ten-sample pilot; its legal meaning preservation is **unverified**. Do not generate the full dataset unless separate English and Hindi tests pass.

## Integrity

The staged 300-record JSONL was not modified; its SHA-256 remains `eb616548746eb977b416a6073a5246f9d8d0b290bee572c345ea1838c50b8efa`. No production database import or full-set generation occurred.
