def h(token):return {'Authorization':'Bearer '+token}

def test_auth_and_rbac(client,tokens):
 assert client.get('/api/v1/auth/me').status_code==401
 assert client.get('/api/v1/auth/me',headers=h(tokens['annotator'])).json()['role']=='annotator'
 assert client.post('/api/v1/users',headers=h(tokens['researcher']),json={'email':'x@x.test','display_name':'X','role':'annotator','password':'abcdefghijkl'}).status_code==403

def test_document_pair_annotation_adjudication_and_agreement(client,tokens):
 hd=h(tokens['researcher'])
 d=client.post('/api/v1/documents/register',headers=hd,json={'domain':'contracts','title':'Public source','language':'English','source_url':'https://example.test/act','license':'reviewed'});assert d.status_code==201;did=d.json()['id']
 body={'original':'Tenant shall pay within 30 days.','simplified':'Tenant may pay within 30 days.','language':'English','domain':'contracts','provenance':'source-review','group_key':'act-1-sec-2','source_document_id':did}
 pair=client.post('/api/v1/pairs',headers=h(tokens['annotator']),json=body);assert pair.status_code==201;pid=pair.json()['id']
 ann={'pair_id':pid,'score':5,'score_scale':'LMP_1_10','readability_score':4,'legal_accuracy_score':4,'tags':['obligation_permission'],'rationale':'Shall became may, weakening duty.','confidence':4}
 first=client.post('/api/v1/annotations',headers=h(tokens['annotator']),json=ann);assert first.status_code==201 and first.json()['readability_score']==4 and first.json()['legal_accuracy_score']==4
 assert client.post('/api/v1/annotations',headers=h(tokens['annotator']),json=ann).status_code==409
 assert client.post('/api/v1/adjudications',headers=hd,json={'pair_id':pid,'gold_score':5,'score_scale':'LMP_1_10','rationale':'Independent ratings reviewed.'}).status_code==409
 ann['score']=6
 assert client.post('/api/v1/annotations',headers=h(tokens['annotator2']),json=ann).status_code==201
 ad=client.post('/api/v1/adjudications',headers=hd,json={'pair_id':pid,'gold_score':6,'score_scale':'LMP_1_10','rationale':'Independent ratings reviewed.'});assert ad.status_code==201
 assert ad.json()['independent_ratings']==2
 agreement=client.get('/api/v1/annotations/agreement',headers=hd).json();assert agreement['units']==1 and agreement['alpha'] is None
 assert client.get('/api/v1/metrics/overview',headers=hd).json()['human_gold']==1
 progress=client.get('/api/v1/annotations/progress',headers=hd).json();assert progress['target_slots']==300 and progress['annotation_submissions']==2 and progress['adjudicated_pairs']==1
 summary=client.get('/api/v1/annotations/summary',headers=hd,params={'pair_id':pid}).json()[0];assert summary['average_score']==5.5 and summary['score_scale']=='LMP_1_10' and summary['disagreement_flag'] is False
 exported=client.get('/api/v1/annotations/export',headers=hd,params={'format':'json'}).json();assert len(exported[0]['annotations'])==2 and exported[0]['adjudication']['gold_score']==6

def test_lmp_annotation_requires_explicit_1_to_10_scale_and_keeps_auxiliary_ratings_1_to_5(client,tokens):
 headers=h(tokens['annotator'])
 pair=client.post('/api/v1/pairs',headers=headers,json={'original':'A party shall respond within 30 days.','simplified':'A party must respond within 30 days.','language':'English','domain':'contracts','provenance':'test-only','group_key':'score-scale-test'}).json()
 base={'pair_id':pair['id'],'meaning_score':8,'readability_score':4,'legal_accuracy_score':5,'critical_error':False,'critical_error_categories':[],'tags':[],'rationale':'The deadline and duty are maintained.'}
 assert client.post('/api/v1/annotations',headers=headers,json=base).status_code==422
 assert client.post('/api/v1/annotations',headers=headers,json={**base,'score_scale':'LMP_1_10','readability_score':6}).status_code==422
 saved=client.post('/api/v1/annotations',headers=headers,json={**base,'score_scale':'LMP_1_10'})
 assert saved.status_code==201 and saved.json()['score_scale']=='LMP_1_10' and saved.json()['meaning_score']==8

def test_legacy_annotation_cannot_be_relabelled_as_current_scale(client,tokens):
 from backend.app.db import get_db
 from backend.app.main import app
 from backend.app.models import Annotation
 headers=h(tokens['annotator'])
 pair=client.post('/api/v1/pairs',headers=headers,json={'original':'An applicant shall file within 10 days.','simplified':'An applicant must file within 10 days.','language':'English','domain':'contracts','provenance':'test-only','group_key':'legacy-scale-test'}).json()
 generator=app.dependency_overrides[get_db]();db=next(generator)
 try:
  legacy=Annotation(id='legacy-test-id',pair_id=pair['id'],annotator_id='ann1',score=4,meaning_score=4,score_scale='LEGACY_1_5',readability_score=4,legal_accuracy_score=4,critical_error=False,critical_error_categories=[],tags=[],rationale='Historic scale fixture.',confidence=3)
  db.add(legacy);db.commit()
 finally:
  generator.close()
 mine=client.get('/api/v1/annotations/mine',headers=headers).json()
 legacy=next(row for row in mine if row['id']=='legacy-test-id')
 response=client.patch('/api/v1/annotations/legacy-test-id',headers=headers,json={'pair_id':pair['id'],'score':8,'meaning_score':8,'score_scale':'LMP_1_10','readability_score':4,'legal_accuracy_score':4,'rationale':'Attempted legacy relabel.'})
 assert response.status_code==409
 still_legacy=next(row for row in client.get('/api/v1/annotations/mine',headers=headers).json() if row['id']=='legacy-test-id')
 assert still_legacy['score']==legacy['score']==4 and still_legacy['score_scale']=='LEGACY_1_5'

def test_import_export_and_pair_crud(client,tokens):
 r=client.post('/api/v1/dataset/import',headers=h(tokens['researcher']),files={'file':('pairs.jsonl',b'{"original":"A","simplified":"B","language":"Hindi","domain":"consumer","provenance":"manual","group_key":"g1"}\n','application/x-ndjson')})
 assert r.status_code==200 and r.json()['imported']==1
 rows=client.get('/api/v1/pairs',headers=h(tokens['researcher']),params={'language':'Hindi'}).json()['items'];assert rows
 pid=rows[0]['id'];assert client.patch('/api/v1/pairs/'+pid,headers=h(tokens['researcher']),json={'domain':'contracts'}).status_code==200
 assert client.get('/api/v1/dataset/export',headers=h(tokens['researcher']),params={'format':'csv'}).status_code==200

def test_upload_validation(client,tokens):
 assert client.post('/api/v1/documents',headers=h(tokens['annotator']),files={'file':('a.exe',b'bad')}).status_code==415
 assert client.post('/api/v1/documents',headers=h(tokens['annotator']),params={'meta':'{"domain":"contracts","title":"x","language":"English"}'},files={'file':('bad.pdf',b'not pdf')}).status_code==415

def test_experiment_crud_and_analysis(client,tokens):
 r=client.post('/api/v1/experiments/sanity/run',headers=h(tokens['researcher']),json={'config':{'seed':42}});assert r.status_code==202
 rid=r.json()['id'];assert client.get('/api/v1/experiments/'+rid,headers=h(tokens['researcher'])).status_code==200
 updated=client.patch('/api/v1/experiments/'+rid,headers=h(tokens['researcher']),json={'config':{'seed':7},'dataset_version':'fixture-v1'});assert updated.status_code==200 and updated.json()['config']['seed']==7
 assert client.delete('/api/v1/experiments/'+rid,headers=h(tokens['researcher'])).status_code==403
 assert client.delete('/api/v1/experiments/'+rid,headers=h(tokens['admin'])).status_code==204
 a=client.post('/api/v1/analyze',headers=h(tokens['researcher']),json={'original':'shall pay','simplified':'may pay'});assert a.status_code==200 and 1<=a.json()['score']<=10
 assert a.json()['evaluation_status']=='FAIL' and 'obligation' in a.json()['critical_changes']

def test_xlmr_checkpoint_absence_is_reported_truthfully(client,tokens):
 ready=client.get('/ready')
 assert ready.status_code==200
 assert ready.json()['ready'] is True
 assert ready.json()['model_available'] is False
 assert 'train a checkpoint' in ready.json()['model_note']
 models=client.get('/api/v1/models',headers=h(tokens['researcher']))
 assert models.status_code==200
 assert models.json()['active'] is None
 assert models.json()['available'][0]['status']=='trainable; checkpoint must exist'

def test_analysis_with_identical_text_persists_without_fabricated_score(client,tokens):
 text='किरायेदार को 30 दिनों के भीतर भुगतान करना होगा।'
 response=client.post('/api/v1/analyze',headers=h(tokens['researcher']),json={
  'original':text,'simplified':text,'language':'Hindi','domain':'contracts'
 })
 assert response.status_code==200
 body=response.json()
 assert body['score'] is None and body['decision']=='Not assessed'
 assert body['status']=='NOT SIMPLIFIED'
 assert body['review_status']=='NEEDS HUMAN REVIEW'
 assert body['evaluation_status']=='NEEDS HUMAN REVIEW'
 assert body['simplification_note']=='The candidate is identical to the original text. No simplification was detected.'
 assert body['prediction_id']

def test_comparison_demo_pair_api_returns_renderable_evidence(client,tokens):
 cases=[
  ('English','The tenant shall pay the rent within 30 days unless the tenant disputes the invoice in good faith.','The tenant may pay the rent within 60 days.','shall','may','30 days','60 days','unless'),
  ('Hindi','किरायेदार को 30 दिनों के भीतर भुगतान करना होगा, सिवाय सद्भावपूर्वक विवाद की स्थिति में।','किरायेदार 60 दिनों के भीतर भुगतान कर सकता है।','करना होगा','कर सकता है','30 दिन','60 दिन','सिवाय'),
 ]
 for language,original,simplified,obligation,permission,old_time,new_time,exception in cases:
  response=client.post('/api/v1/analyze',headers=h(tokens['researcher']),json={
   'original':original,'simplified':simplified,'language':language,'domain':'contracts'
  })
  assert response.status_code==200
  result=response.json()
  assert result['score']==2.8 and result['evaluation_status']=='FAIL' and result['decision']=='Not Preserved'
  assert {'obligation','exception','date_time'}<=set(result['critical_changes'])
  assert result['model']['name']=='rule-based heuristic analyzer'
  assert all(isinstance(item,dict) and item.get('risk_tag') and item.get('description') for item in result['evidence'])
  tags={item['risk_tag']:item for item in result['evidence']}
  assert [s['text'] for s in tags['obligation']['source_spans']]==[obligation]
  assert [s['text'] for s in tags['permission']['target_spans']]==[permission]
  assert [s['text'] for s in tags['date_time']['source_spans']]==[old_time]
  assert [s['text'] for s in tags['date_time']['target_spans']]==[new_time]
  assert [s['text'] for s in tags['exception']['source_spans']]==[exception]

def test_empty_analysis_fields_return_field_specific_validation_payload(client,tokens):
 response=client.post('/api/v1/analyze',headers=h(tokens['researcher']),json={
  'original':'','simplified':'','language':'English','domain':'contracts'
 })
 assert response.status_code==422
 details=response.json()['detail']
 assert isinstance(details,list) and len(details)==2
 by_field={item['loc'][-1]:item['msg'] for item in details}
 assert by_field=={'original':'String should have at least 1 character','simplified':'String should have at least 1 character'}

def test_single_annotator_repeat_rating_is_separate_and_incomplete(client,tokens):
 h1=h(tokens['annotator'])
 assert client.get('/api/v1/annotations/intra-consistency',headers=h1).json()['status']=='incomplete'
 pair_ids=[]
 for i in range(30):
  body={'original':f'A person shall file notice {i} within 30 days.','simplified':f'A person must file notice {i} within 30 days.','language':'English' if i%2==0 else 'Hindi','domain':'contracts','provenance':'test-only','group_key':f'test-repeat-{i}'}
  p=client.post('/api/v1/pairs',headers=h1,json=body);assert p.status_code==201;pid=p.json()['id'];pair_ids.append(pid)
  rating={'pair_id':pid,'meaning_score':4,'score_scale':'LMP_1_10','readability_score':3,'legal_accuracy_score':4,'critical_error':i==0,'critical_error_categories':['obligations'] if i==0 else [],'tags':[],'rationale':'Meaning appears preserved in this API test.','confidence':4}
  first=client.post('/api/v1/annotations',headers=h1,json=rating);assert first.status_code==201 and first.json()['meaning_score']==4
  assert client.post('/api/v1/annotations',headers=h1,json=rating).status_code==409
 before=client.get('/api/v1/annotations/repeat-queue',headers=h1).json();assert before['selected']==0 and before['pool_available']>=30
 q=client.post('/api/v1/annotations/repeat-queue/initialize',headers=h1).json();assert q['target']==30 and q['selected']==30 and q['completed']==0 and len(q['items'])==30
 repeat_ids={x['pair']['id'] for x in q['items']};mine_ids={x['pair_id'] for x in client.get('/api/v1/annotations/mine',headers=h1).json()};assert len(repeat_ids)==30 and repeat_ids.issubset(mine_ids)
 rating={'pair_id':q['items'][0]['pair']['id'],'meaning_score':5,'score_scale':'LMP_1_10','readability_score':4,'legal_accuracy_score':5,'critical_error':False,'critical_error_categories':[],'tags':[],'rationale':'Blind repeat rating submitted.','confidence':4}
 rr=client.post('/api/v1/annotations/repeat',headers=h1,json=rating);assert rr.status_code==201 and rr.json()['annotator_id']=='ann1'
 assert client.post('/api/v1/annotations/repeat',headers=h1,json=rating).status_code==409
 incomplete=client.get('/api/v1/annotations/intra-consistency',headers=h1).json();assert incomplete['status']=='incomplete' and incomplete['completed']==1 and incomplete['statistics'] is None
 for item in q['items'][1:]:
  rating['pair_id']=item['pair']['id'];assert client.post('/api/v1/annotations/repeat',headers=h1,json=rating).status_code==201
 done=client.get('/api/v1/annotations/repeat-queue',headers=h1).json();assert done['completed']==30 and done['remaining']==0 and done['items']==[]
 stats=client.get('/api/v1/annotations/intra-consistency',headers=h1).json();assert stats['status']=='computed' and stats['completed']==30 and 0<=stats['exact_agreement']<=1 and stats['descriptive_statistics']['meaning_preservation']['n']>=30 and stats['descriptive_statistics']['readability']['n']>=30 and stats['descriptive_statistics']['legal_correctness']['n']>=30
 export=client.get('/api/v1/annotations/export',headers=h1,params={'format':'json'}).json();assert len(export)>=30 and sum(len(x['repeat_annotations']) for x in export)==30

def test_annotation_explicit_edit_updates_same_record(client,tokens):
 headers=h(tokens['annotator'])
 pair=client.post('/api/v1/pairs',headers=headers,json={'original':'A party shall give notice.','simplified':'A party must give notice.','language':'English','domain':'contracts','provenance':'test-only','group_key':'explicit-edit'}).json()
 payload={'pair_id':pair['id'],'meaning_score':3,'score_scale':'LMP_1_10','readability_score':3,'legal_accuracy_score':2,'critical_error':True,'critical_error_categories':['obligations'],'rationale':'Initial rating for edit test.'}
 created=client.post('/api/v1/annotations',headers=headers,json=payload);assert created.status_code==201
 refreshed=client.get('/api/v1/annotations/mine',headers=headers).json();assert any(x['id']==created.json()['id'] and x['meaning_score']==3 for x in refreshed)
 duplicate=client.post('/api/v1/annotations',headers=headers,json=payload);assert duplicate.status_code==409
 payload.update({'meaning_score':4,'score':4,'readability_score':5,'legal_accuracy_score':4,'critical_error':False,'critical_error_categories':[],'rationale':'Explicitly edited after rereading.'})
 edited=client.patch('/api/v1/annotations/'+created.json()['id'],headers=headers,json=payload);assert edited.status_code==200 and edited.json()['meaning_score']==4 and edited.json()['readability_score']==5
 mine=client.get('/api/v1/annotations/mine',headers=headers).json();assert sum(x['pair_id']==pair['id'] for x in mine)==1
 assert client.patch('/api/v1/annotations/not-an-id',headers=headers,json=payload).status_code==404

def test_fastapi_serves_annotation_dashboard_assets(client):
 home=client.get('/');script=client.get('/site/app.js');style=client.get('/site/style.css')
 assert home.status_code==200 and 'NyayaLens' in home.text and '/site/app.js?v=20261201-lmp-score-scale' in home.text
 assert script.status_code==200 and all(x in script.text for x in ['Submit & Next','Save explicit edits','repeat-queue/initialize','exportanncsv'])
 assert all(x in script.text for x in ['Generate fresh candidate','FRESH DEMO CANDIDATE','Historical Tiny Aya Fire output','staged_source_records','evaluation_status','PENDING HUMAN REVIEW'])
 assert all(x in script.text for x in ['apiErrorMessage','clearCompare','Enter the ${missing.join','No analysis result is available'])
 assert style.status_code==200 and '.ratinggrid' in style.text and '@media' in style.text
