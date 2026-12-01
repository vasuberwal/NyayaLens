# Annotation-ready data template

`annotation_ready.csv` contains 300 numbered collection slots with blank source/text and human-rating columns. It intentionally contains no synthetic legal examples or fabricated labels. The current database has zero collected legal pairs, zero annotation submissions and zero adjudications. Use the Dataset Management page/API to add sourced candidate clauses; annotators submit ratings in the application and researcher adjudication creates gold labels. Do not fill `score` or `adjudicated_gold_score` without real human work.

Collection target: 300 actual English/Hindi human-judged pairs. Track current count at the dashboard; current count: 0.

## Source-locked candidate import template

`candidate_pair_import_template.csv` contains the 300 staged source clauses (150 English and 150 Hindi) with the exact original text, source URL, source title, license attribution and original SHA-256. Its `simplified`, `domain`, and `generation_method` cells are intentionally blank because no candidate generation provider passed the bilingual quality gate. Do not import it until a candidate and actual legal domain are supplied for each row.

Use **Dataset Management → Download 300-row candidate template**, fill only the candidate/method/domain fields, and upload the completed CSV through **Import CSV / JSON / JSONL**. The API verifies each original hash, source URL, approved license status and required generation metadata; it rejects blank candidates and nonblank human-rating fields. Imported records are machine-generated, unverified candidates and remain pending annotation. Human ratings are submitted separately in **Human Annotation**.
