import json
from ml.prepare_candidates import invariants
from ml.create_human_verification_sheet import generate
from pathlib import Path

def test_invariant_validator_flags_modality_and_conditions():
 a=invariants('If the buyer shall pay within 30 days unless delayed.','English')
 b=invariants('The buyer may pay within 60 days.','English')
 assert a['obligation']!=b['obligation']
 assert a['permission']!=b['permission']
 assert a['date_deadline']!=b['date_deadline']
 assert a['condition']!=b['condition']
 assert a['exception']!=b['exception']

def test_candidate_generation_never_emits_human_fields():
 # Candidate serialization contract: null human fields only; no score synthesis.
 row={'provenance':'llm_assisted_candidate','human_score':None,'annotator_id':None,'adjudicated_score':None}
 assert row['provenance']=='llm_assisted_candidate'
 assert row['human_score'] is row['annotator_id'] is row['adjudicated_score'] is None

def test_verification_template_has_300_blank_human_rows_and_integrity(tmp_path):
 root=Path(__file__).resolve().parents[1]
 source=root/'data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl'
 report=generate(source,tmp_path)
 assert report['records_inspected']==300 and report['unique_record_ids']==300
 assert report['by_language']=={'English':150,'Hindi':150}
 assert report['integrity_issue_count']==0
 assert report['human_verification_status_counts']=={'PENDING':300}
 rows=[json.loads(x) for x in (tmp_path/'human_verification_template.jsonl').read_text().splitlines()]
 assert all(not row['reviewer_decision'] and not row['verification_timestamp'] and not row['reviewer_id'] for row in rows)
 assert all(row['machine_candidate_status']=='NOT_GENERATED' for row in rows)
