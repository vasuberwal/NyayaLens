import pytest
from backend.app.analyzer import analyze,decision

def test_thresholds():
 assert decision(8)=="Preserved" and decision(5)=="Partially Preserved" and decision(3.9)=="Not Preserved" and decision(4)=="Partially Preserved"
 with pytest.raises(ValueError): decision(10.1)
def test_english_obligation_and_dates_have_exact_spans():
 r=analyze('Tenant shall pay within 30 days.','Tenant may pay within 60 days.')
 assert {'obligation','permission','date_time'} <= set(r['risks'])
 source=[s['text'] for e in r['evidence'] for s in e['source_spans']]
 assert 'shall' in source and '30 days' in source
def test_hindi_negation_and_condition():
 r=analyze('यदि ग्राहक सूचना न दे तो धनवापसी नहीं होगी।','धनवापसी होगी।','Hindi')
 assert 'condition' in r['risks'] and 'prohibition' in r['risks']
def test_identical_english_is_not_simplified_and_has_no_preservation_score():
 t='The consumer shall receive a refund within 30 days.'
 r=analyze(t,'  THE consumer shall receive a refund within 30 days!  ','English')
 assert r['status']=='NOT SIMPLIFIED'
 assert r['simplification_status']=='NOT SIMPLIFIED' and r['simplification_detected'] is False
 assert r['review_status']=='NEEDS HUMAN REVIEW' and r['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert r['simplification_note']=='The candidate is identical to the original text. No simplification was detected.'
 assert r['score'] is None and r['decision']=='Not assessed'

def test_identical_hindi_uses_unicode_and_devanagari_normalization():
 import unicodedata
 original='किरायेदार धारा 5 के अंतर्गत भुगतान करेगा।'
 candidate=unicodedata.normalize('NFD', original).replace(' ', '  ').replace('किरायेदार', 'कि\u200dरायेदार')
 r=analyze(original,candidate,'Hindi')
 assert r['normalized_similarity']==1.0
 assert r['simplification_status']=='NOT SIMPLIFIED'
 assert r['review_status']=='NEEDS HUMAN REVIEW'
 assert r['score'] is None

def test_nearly_identical_clause_is_flagged_without_score():
 original=('The tenant shall provide written notice to the landlord within thirty days after receiving '
           'a formal request for payment under the lease agreement and applicable rules.')
 candidate=original.replace('written notice','writtten notice')
 r=analyze(original,candidate,'English')
 assert r['normalized_similarity'] >= .97
 assert r['simplification_status']=='NOT SIMPLIFIED'
 assert r['review_status']=='NEEDS HUMAN REVIEW'
 assert r['score'] is None

def test_textual_simplification_detection_does_not_claim_meaning_preservation():
 r=analyze('In the event that a tenant is unable to pay, the tenant shall give written notice to the landlord.',
           'If a tenant cannot pay, the tenant must notify the landlord in writing.','English')
 assert r['simplification_status']=='SIMPLIFICATION DETECTED'
 assert r['simplification_detected'] is True
 assert r['review_status']=='NEEDS HUMAN REVIEW'
 assert r['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert r['meaning_change_status'] in {'POSSIBLE MEANING CHANGE','NOT ASSESSED'}
 assert r['score'] is None or r['score'] < 8

def test_absence_of_marker_changes_does_not_produce_pass_or_preservation_score():
 r=analyze('the agreement governs payments between the parties.',
           'this contract covers payments between both sides.','English')
 assert r['risks']==[]
 assert r['simplification_status']=='SIMPLIFICATION DETECTED'
 assert r['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert r['meaning_change_status']=='NOT ASSESSED'
 assert r['review_status']=='NEEDS HUMAN REVIEW'
 assert r['score'] is None and r['decision']=='Not assessed'

def test_changed_legal_obligation_is_possible_meaning_change_and_fails():
 r=analyze('Tenant shall pay the rent within 30 days.', 'Tenant may pay the rent within 30 days.', 'English')
 assert r['evaluation_status']=='FAIL'
 assert r['meaning_change_status']=='POSSIBLE MEANING CHANGE'
 assert r['review_status']=='NEEDS HUMAN REVIEW'
 assert r['critical_changes']==['obligation']
def test_required_text():
 with pytest.raises(ValueError): analyze(' ','x')

def test_evaluation_classifies_changed_obligation_exception_and_amount_as_fail():
 r=analyze('Tenant shall pay Rs. 500 within 30 days unless the invoice is disputed.',
           'Tenant may pay Rs. 700 within 60 days.','English')
 assert r['evaluation_status']=='FAIL'
 assert {'obligation','exception','date_time','amount_number'} <= set(r['critical_changes'])

def test_demo_pair_shall_may_deadline_and_good_faith_exception_returns_structured_evidence():
 original='The tenant shall pay the invoice within 30 days unless the tenant disputes it in good faith.'
 simplified='The tenant may pay the invoice within 60 days.'
 r=analyze(original,simplified,'English')
 assert r['score']==2.8 and r['evaluation_status']=='FAIL' and r['decision']=='Not Preserved'
 assert {'obligation','exception','date_time'} <= set(r['critical_changes'])
 assert isinstance(r['evidence'],list) and all(isinstance(x,dict) for x in r['evidence'])
 evidence={x['risk_tag']:x for x in r['evidence']}
 assert evidence['obligation']['description']
 assert [x['text'] for x in evidence['obligation']['source_spans']]==['shall']
 assert [x['text'] for x in evidence['permission']['target_spans']]==['may']
 assert [x['text'] for x in evidence['date_time']['source_spans']]==['30 days']
 assert [x['text'] for x in evidence['date_time']['target_spans']]==['60 days']
 assert [x['text'] for x in evidence['exception']['source_spans']]==['unless']

def test_equivalent_obligation_wording_requires_review_not_false_fail():
 r=analyze('Tenant shall pay.','Tenant must pay.','English')
 assert r['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert not r['critical_changes']

def test_hindi_condition_and_negation_removal_fails():
 r=analyze('यदि ग्राहक सूचना न दे तो धनवापसी नहीं होगी।','धनवापसी होगी।','Hindi')
 assert r['evaluation_status']=='FAIL'
 assert {'condition','prohibition'} <= set(r['critical_changes'])

def test_party_and_legal_terminology_changes_are_review_flags():
 r=analyze('The Standing Order binds the Company.','The order binds the workers.','English')
 assert r['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert {'entity','legal_terminology'} <= set(r['risks'])

def test_hindi_language_mismatch_fails_the_script_gate():
 r=analyze('न्यायालय आदेश देता है।','The court issues an order.','Hindi')
 assert r['evaluation_status']=='FAIL'
 assert 'language_mismatch' in r['critical_changes']
