# Data provenance register

No external corpus is bundled or ingested into NyayaLens. The 15 challenge examples in `data/fixtures/challenge_cases.jsonl` and five sanity examples are hand-authored software fixtures, labeled `curated_challenge_not_gold` / `sanity_fixture_not_gold`; they are not statute quotations or human annotations. The current project database contains no genuine human gold.

## JUDGEBERT / FrJUDGE source audit

The assignment PDF and linked project material were checked against the ACL Anthology paper and GRAAL-Research's official repository (reviewed 2026-11-27).

| Attribute | Verified detail | Implication |
|---|---|---|
| Paper | Beauchemin et al., EMNLP 2025, pp. 92–118, DOI 10.18653/v1/2025.emnlp-main.5 | Research reference only; this project is an extension. |
| FrJUDGE paper description | 297 French legal sentence / simplification instances from Quebec property-damage insurance material; each includes simplicity, characterization and LMP annotation | Not English/Hindi, not an Indian-law corpus. |
| Annotation | Five native French-speaking law students; LMP scale 1–10; paper reports Krippendorff alpha 0.10 for LMP | A benchmark reference, not a substitute for this project's human annotation. |
| Released repository file | Repository lists `datastore/released/FrJUDGE.jsonl`; GitHub file view reports 1,485 lines. | Line count is consistent with 297 instances x 5 raters, but this alone does not verify the exact JSONL record schema. No rows were imported. |
| README schema mismatch | The official README's visible fields describe a single sentence with binary grammatical `label`, `sentence`, `source`, and `category`; it also refers to `dataset` and a root `FrJUDGE.jsonl`, whereas the listed released file is under `datastore/released/`. The paper describes paired complex/simple texts and human LMP judgements. | Do not build a loader from the README description. The raw JSONL view could not be fetched in this environment; inspect and validate the exact rows locally before any reuse. |
| Terms | Repository README identifies CC BY-NC-SA 4.0. | Noncommercial/share-alike terms apply; no copy is redistributed here. |
| Privacy | Paper reports human annotators; raw row contents were not downloaded or checked for identifiers. | Do not ingest or redistribute any raw release until privacy and attribution fields are reviewed and pseudonymized where needed. |

The upstream repository's README mismatch and file location were inspected, but the actual raw JSONL row contents were not accessible through the available page fetch. This is a remaining upstream verification task. NyayaLens does not use FrJUDGE for training, evaluation, or fixtures.

## Intended candidate sources

| Candidate | Intended use | Source review before importing |
|---|---|---|
| Official India Code Acts/rules and official Hindi versions | Public Indian legal source clauses | Check per-document terms, dates and version; record source URL, publisher, jurisdiction, language, SHA-256 and retrieval date. Confirm section-level English/Hindi version and do not treat translation as simplification or as an LMP label. |
| Wasserstoff-AI `legalTransEn_Indic` | Bilingual terminology/alignment study only, if its current card and license are verified | Parallel translations/alignment scores are not same-language simplifications or human preservation judgments. No rows imported. |
| JUDGEBERT / FrJUDGE | Method and annotation-protocol reference | Review exact JSONL schema and privacy before any optional auxiliary use. French insurance instances cannot fulfill English/Hindi requirements. |

Every imported pair must link to source document or explicitly mark manual creation, record a section/document `group_key`, dataset version, source checksum where raw bytes are available, and terms. `registered_without_file` documents intentionally have no SHA-256 because the source bytes were not ingested; the system must not invent a source-file hash. Candidate simplifications may be manual or `llm_assisted_candidate`, never human gold before real annotator submissions and adjudication. Group splits use source/provision keys.
