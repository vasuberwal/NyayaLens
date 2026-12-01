from __future__ import annotations
import csv, hashlib, io, json, os, uuid
import threading
from pathlib import Path
from collections import defaultdict,deque
import time
import statistics
from datetime import datetime, timezone
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .analyzer import analyze
from .simplifier import simplify_candidate, provider_configured, configured_model, configured_provider
from .db import get_db
from .models import User, SourceDocument, SentencePair, Annotation, Adjudication, Prediction, ExperimentRun, AuditEvent, CollectionSlot, RepeatAnnotation, RepeatSelection
from .auth import actor, require, hash_password, verify_password, issue_token

app=FastAPI(title="NyayaLens API",version="0.2.0",description="Explainable multilingual legal meaning preservation research workbench. Not legal advice.")
_site=os.path.join(os.path.dirname(__file__),'website')
app.mount('/site',StaticFiles(directory=_site),name='site')
@app.get('/',include_in_schema=False)
def website():return FileResponse(os.path.join(_site,'index.html'))
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("CORS_ORIGINS","http://localhost:3000").split(","),allow_credentials=False,allow_methods=["GET","POST","PUT","PATCH","DELETE"],allow_headers=["Authorization","Content-Type","X-Request-ID"])
ROLES={"admin","annotator","researcher"};TAGS={"omission","hallucination","contradiction_confusion","obligation_permission","condition","exception","scope","date_time","amount_number","entity_party","definition_terminology","cross_reference","other"}
CRITICAL_CATEGORIES={"obligations","rights","prohibitions","negation","omission","contradiction","conditions","exceptions","scope","dates","amounts","entities","hallucination"}
_login_attempts=defaultdict(deque)
class LoginIn(BaseModel): email:str;password:str
class UserIn(BaseModel): email:str;display_name:str;role:Literal['admin','annotator','researcher'];password:str=Field(min_length=12)
class AnalyzeIn(BaseModel):
 original:str=Field(min_length=1,max_length=12000); simplified:str=Field(min_length=1,max_length=12000)
 language:Literal['English','Hindi']='English';domain:str='contracts';context_before:str='';context_after:str=''
class SimplifyIn(BaseModel):
 original:str=Field(min_length=1,max_length=12000);language:Literal['English','Hindi']='English'
class PairIn(AnalyzeIn): provenance:str='manual';status:Literal['candidate','synthetic_fixture','llm_assisted_candidate']='candidate';group_key:str=Field(min_length=1);dataset_version:str='unversioned';source_document_id:str|None=None;source_url:str=''
class PairPatch(BaseModel): original:str|None=None;simplified:str|None=None;domain:str|None=None;context_before:str|None=None;context_after:str|None=None;group_key:str|None=None
class DocumentIn(BaseModel): jurisdiction:str='India';domain:str;title:str;source_url:str='';publisher:str|None=None;language:Literal['English','Hindi'];publication_date:str|None=None;effective_date:str|None=None;license:str='unknown; verify before reuse'
class DocumentPatch(BaseModel):title:str|None=None;source_url:str|None=None;publisher:str|None=None;domain:str|None=None;license:str|None=None;publication_date:str|None=None;effective_date:str|None=None
class AnnotationIn(BaseModel):
 pair_id:str
 score_scale:Literal['LMP_1_10']
 score:int|None=Field(default=None,ge=1,le=10) # compatibility alias; same LMP 1-10 scale
 meaning_score:int|None=Field(default=None,ge=1,le=10)
 readability_score:int|None=Field(default=None,ge=1,le=5)
 legal_accuracy_score:int|None=Field(default=None,ge=1,le=5)
 critical_error:bool=False
 critical_error_categories:list[str]=[]
 tags:list[str]=[]
 rationale:str=Field(default='',max_length=3000)
 confidence:int=Field(default=3,ge=1,le=5)
 note:str=''
class AdjudicationIn(BaseModel): pair_id:str;gold_score:int=Field(ge=1,le=10);score_scale:Literal['LMP_1_10'];rationale:str=Field(min_length=5)
class ExperimentIn(BaseModel): config:dict={};dataset_version:str|None=None
class ExperimentPatch(BaseModel): config:dict|None=None;dataset_version:str|None=None
class CandidateBatchIn(BaseModel):
 batch_size:int=Field(default=25,ge=1,le=25)
 retry_failed:bool=False

_candidate_batch_lock=threading.Lock()
_PROJECT_ROOT=Path(__file__).resolve().parents[2]
_STAGED_SOURCES=_PROJECT_ROOT/'data'/'acquisition'/'extracted'/'aws_supreme_court_2023_target_300_source_only.jsonl'
_VERIFICATION_CSV=_PROJECT_ROOT/'data'/'verification'/'human_verification_template.csv'
_GENERATION_PROGRESS=_PROJECT_ROOT/'reports'/'groq_candidate_generation_progress.json'
_GENERATION_FAILURES=_PROJECT_ROOT/'reports'/'groq_candidate_generation_failures.jsonl'

def audit(db:Session,who:str,action:str,kind:str,obj:str|None,details=None):
 db.add(AuditEvent(id=str(uuid.uuid4()),actor_id=who,action=action,object_type=kind,object_id=obj,details=details or {}))
def user_out(u):return {"id":u.id,"email":u.email,"display_name":u.display_name,"role":u.role,"active":u.active}
def pair_out(p):return {"id":p.id,"original":p.original,"simplified":p.simplified,"source_url":p.source_url,"language":p.language,"domain":p.domain,"context_before":p.context_before,"context_after":p.context_after,"provenance":p.provenance,"status":p.status,"group_key":p.group_key,"dataset_version":p.dataset_version,"source_document_id":p.source_document_id,"source_name":p.source_document.title if p.source_document else "","created_at":p.created_at.isoformat()}
def doc_out(d):return {"id":d.id,"jurisdiction":d.jurisdiction,"domain":d.domain,"title":d.title,"source_url":d.source_url,"publisher":d.publisher,"language":d.language,"publication_date":d.publication_date,"effective_date":d.effective_date,"license":d.license,"sha256":d.sha256,"provenance":d.provenance,"created_at":d.created_at.isoformat()}
def ann_out(x):return {"id":x.id,"pair_id":x.pair_id,"annotator_id":x.annotator_id,"score":x.score,"meaning_score":x.meaning_score if x.meaning_score is not None else x.score,"score_scale":x.score_scale,"readability_score":x.readability_score,"legal_accuracy_score":x.legal_accuracy_score,"critical_error":x.critical_error,"critical_error_categories":x.critical_error_categories or [],"tags":x.tags,"rationale":x.rationale,"confidence":x.confidence,"note":x.note,"created_at":x.created_at.isoformat()}

def lmp_annotation_score(body:AnnotationIn):
 if body.score is None and body.meaning_score is None:raise HTTPException(422,'Meaning Preservation score on the 1–10 LMP scale is required')
 if body.score is not None and body.meaning_score is not None and body.score!=body.meaning_score:raise HTTPException(422,'score and meaning_score must match on the LMP_1_10 scale')
 if body.critical_error!=bool(body.critical_error_categories):raise HTTPException(422,'Select at least one critical error category when Critical legal change is checked, and clear the checkbox when none apply')
 return body.meaning_score if body.meaning_score is not None else body.score

@app.middleware("http")
async def request_id(request:Request,call_next):
 rid=request.headers.get("x-request-id") or str(uuid.uuid4()); response=await call_next(request);response.headers["X-Request-ID"]=rid;return response
@app.get('/health')
def health(db:Session=Depends(get_db)):
 try: db.execute(select(1)); return {"status":"ok","database":"connected","gold":"incomplete"}
 except Exception: raise HTTPException(503,'Database unavailable')
@app.get('/ready')
def ready():return {"ready":True,"model_available":False,"model_note":"Install optional ML dependencies and train a checkpoint to enable model inference."}
@app.get('/api/v1/simplifier/status')
def simplifier_status(u:User=Depends(actor)):
 configured=provider_configured()
 return {"mode":"hosted_model_configured" if configured else "demo","provider_configured":configured,
         "provider":configured_provider() if configured else "demo",
         "model":configured_model() if configured else "rule-based phrase demo",
         "notice":"Configured hosted model is active for draft generation only; output is unvalidated." if configured else "No provider endpoint/model is configured. Rule-based demo substitutions are active; they are not model inference."}

@app.post('/api/v1/simplify')
def simplify_text(body:SimplifyIn,u:User=Depends(actor)):
 try:return {"original":body.original,"language":body.language,**simplify_candidate(body.original,body.language)}
 except ValueError as exc:raise HTTPException(422,str(exc))
 except Exception as exc:raise HTTPException(502,"Simplification provider failed: "+str(exc)[:240])

@app.get('/api/v1/demo-examples')
def demo_examples(u:User=Depends(actor)):
 path=Path(__file__).resolve().parents[2]/'reports'/'tiny_aya_fire_10_clause_test.json'
 try:
  report=json.loads(path.read_text(encoding='utf-8'))
  return [{"pair_id":r["record_id"],"language":r["language"],"source_url":r["source_url"],
           "source_title":r["document_title"],"source_page":r["source_page"],"original":r["original"],
           "simplified":r["simplified_candidate"],"original_sha256":r["original_sha256"],
           "candidate_model":report["model"],"prior_pilot_status":r.get("review_status"),
           "prior_pilot_note":r.get("review_note"),"provenance":"historical_machine_generated_pilot_candidate"}
          for r in report.get("records",[])]
 except Exception as exc:
  raise HTTPException(503,"Stored pilot examples are unavailable: "+str(exc)[:160])

@app.get('/api/v1/research/status')
def research_status(db:Session=Depends(get_db),u:User=Depends(actor)):
 root=Path(__file__).resolve().parents[2]
 staged=root/'data'/'acquisition'/'extracted'/'aws_supreme_court_2023_target_300_source_only.jsonl'
 candidates=root/'data'/'candidates'/'generated_candidates.jsonl'
 candidate_csv=root/'data'/'candidates'/'generated_candidates.csv'
 verification_csv=root/'data'/'verification'/'human_verification_template.csv'
 pilot=root/'reports'/'tiny_aya_fire_10_clause_test.json'
 demo_eval=root/'reports'/'minimum_demo_evaluation.json'
 result={"staged_source_records":0,"staged_by_language":{"English":0,"Hindi":0},"staged_human_review_pending":0,
         "staged_candidate_records":0,"candidate_records":0,"candidate_records_by_language":{"English":0,"Hindi":0},"database_imported":False,
         "verification":{"total":0,"pending":0,"candidate_not_generated":0,"candidate_awaiting_review":0,
                          "reviewed":0,"pass":0,"fail":0,"needs_human_review":0,
                          "retained_decisions_missing_candidate":0,"by_language":{}},
         "pilot":{"model":"Tiny Aya Fire","records":0,"statuses":{},"label":"historical small pilot; not an approved generator"},
         "demo_evaluation":{"records":0,"statuses":{},"label":"rule-based demo workflow; not model inference or legal validation"}}
 candidate_rows={}
 if staged.exists():
  for line in staged.read_text(encoding='utf-8').splitlines():
   if not line.strip():continue
   row=json.loads(line);result['staged_source_records']+=1
   lang=row.get('language')
   if lang in result['staged_by_language']:result['staged_by_language'][lang]+=1
   if row.get('source_extract_status')=='NEEDS HUMAN REVIEW':result['staged_human_review_pending']+=1
   candidate=(row.get('candidate_simplification') or row.get('simplified_candidate') or '').strip()
   if candidate:
    result['staged_candidate_records']+=1
    key=row.get('record_id') or row.get('group_key') or str(result['staged_source_records'])
    candidate_rows[key]={**row,'simplified':candidate}
 if candidates.exists():
  for line in candidates.read_text(encoding='utf-8').splitlines():
   if not line.strip():continue
   try:row=json.loads(line)
   except json.JSONDecodeError:continue
   original=(row.get('original') or row.get('original_clause') or '').strip()
   candidate=(row.get('simplified') or row.get('simplified_candidate') or row.get('candidate_simplification') or '').strip()
   if original and candidate:
    key=row.get('record_id') or row.get('group_key') or f"{row.get('source_url','')}:{row.get('language','')}:{hashlib.sha256(original.encode()).hexdigest()}"
    candidate_rows[key]={**row,'original':original,'simplified':candidate}
 if candidate_csv.exists():
  try:
   with candidate_csv.open(encoding='utf-8-sig',newline='') as fh:
    for row in csv.DictReader(fh):
     original=(row.get('original') or row.get('original_clause') or '').strip()
     candidate=(row.get('simplified') or row.get('simplified_candidate') or row.get('candidate_simplification') or '').strip()
     if original and candidate:
      key=row.get('record_id') or row.get('group_key') or f"{row.get('source_url','')}:{row.get('language','')}:{hashlib.sha256(original.encode()).hexdigest()}"
      candidate_rows[key]={**row,'original':original,'simplified':candidate}
  except (OSError,UnicodeError,csv.Error):pass
 # The human verification CSV is the operational queue source. Include its
 # machine candidates in readiness counts (without confusing them with human
 # reviews or training labels).
 if verification_csv.exists():
  try:
   with verification_csv.open(encoding='utf-8-sig',newline='') as fh:
    for row in csv.DictReader(fh):
     original=(row.get('original_clause') or '').strip()
     candidate=(row.get('simplified_candidate') or '').strip()
     if original and candidate and candidate.upper()!='NOT_GENERATED':
      key=row.get('record_id') or f"{row.get('source_url','')}:{row.get('language','')}:{hashlib.sha256(original.encode()).hexdigest()}"
      candidate_rows[key]={**row,'original':original,'simplified':candidate}
  except (OSError,UnicodeError,csv.Error):pass
 result['candidate_records']=len(candidate_rows)
 for row in candidate_rows.values():
  language=row.get('language')
  if language in result['candidate_records_by_language']:result['candidate_records_by_language'][language]+=1
 if verification_csv.exists():
  try:
   with verification_csv.open(encoding='utf-8-sig',newline='') as fh:
    for row in csv.DictReader(fh):
     counts=result['verification'];counts['total']+=1
     lang=row.get('language') or 'unknown';bylang=counts['by_language'].setdefault(lang,{'total':0,'pending':0,'candidate_not_generated':0,'candidate_awaiting_review':0,'reviewed':0,'pass':0,'fail':0,'needs_human_review':0})
     bylang['total']+=1
     candidate=(row.get('simplified_candidate') or row.get('candidate_simplification') or '').strip()
     decision=(row.get('reviewer_decision') or '').strip().upper()
     has_review=bool(candidate and decision in {'PASS','FAIL','NEEDS HUMAN REVIEW'}
                     and row.get('human_verification_status','').strip() in {'HUMAN_VERIFIED','HUMAN_FAILED','NEEDS HUMAN REVIEW'}
                     and row.get('reviewer_id','').strip() and row.get('verification_timestamp','').strip())
     if not candidate or candidate.upper()=='NOT_GENERATED':
      counts['candidate_not_generated']+=1;counts['pending']+=1
      bylang['candidate_not_generated']+=1;bylang['pending']+=1
      if decision:counts['retained_decisions_missing_candidate']+=1
     elif has_review:
      counts['reviewed']+=1;bylang['reviewed']+=1
      key={'PASS':'pass','FAIL':'fail','NEEDS HUMAN REVIEW':'needs_human_review'}[decision]
      counts[key]+=1;bylang[key]+=1
     else:
      counts['candidate_awaiting_review']+=1;counts['pending']+=1
      bylang['candidate_awaiting_review']+=1;bylang['pending']+=1
  except (OSError,UnicodeError,csv.Error):pass
 if pilot.exists():
  data=json.loads(pilot.read_text(encoding='utf-8'));result['pilot']['records']=len(data.get('records',[]))
  counts={}
  for row in data.get('records',[]):
   lang=row.get('language','unknown');status=row.get('review_status') or 'NOT REVIEWED'
   counts.setdefault(lang,{})[status]=counts.setdefault(lang,{}).get(status,0)+1
  result['pilot']['statuses']=counts
 if demo_eval.exists():
  data=json.loads(demo_eval.read_text(encoding='utf-8'));result['demo_evaluation']['records']=data.get('completed_examples',0)
  result['demo_evaluation']['statuses']=data.get('heuristic_status_counts',{})
 result['database_pairs']=db.scalar(select(func.count()).select_from(SentencePair)) or 0
 result['database_human_ratings']=db.scalar(select(func.count()).select_from(Annotation)) or 0
 result['database_imported']=result['database_pairs']>0
 return result

def _load_staged_source_rows():
 if not _STAGED_SOURCES.exists():
  raise HTTPException(503,'Staged source dataset is unavailable on this backend.')
 rows=[]
 try:
  for line in _STAGED_SOURCES.read_text(encoding='utf-8').splitlines():
   if line.strip():rows.append(json.loads(line))
 except (OSError,UnicodeError,json.JSONDecodeError):
  raise HTTPException(503,'Staged source dataset could not be read safely.')
 return rows

def _read_verification_rows():
 if not _VERIFICATION_CSV.exists():raise HTTPException(503,'Human verification CSV is unavailable on this backend.')
 try:
  with _VERIFICATION_CSV.open(encoding='utf-8-sig',newline='') as handle:
   reader=csv.DictReader(handle)
   return reader.fieldnames or [],list(reader)
 except (OSError,UnicodeError,csv.Error):
  raise HTTPException(503,'Human verification CSV could not be read safely.')

def _atomic_csv_write(fieldnames,rows):
 temp=_VERIFICATION_CSV.with_name(_VERIFICATION_CSV.name+'.tmp')
 try:
  with temp.open('w',encoding='utf-8-sig',newline='') as handle:
   writer=csv.DictWriter(handle,fieldnames=fieldnames,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
  os.replace(temp,_VERIFICATION_CSV)
 except OSError:
  try:temp.unlink(missing_ok=True)
  except OSError:pass
  raise

def _sync_candidate_to_verification(record_id:str,source:dict,candidate:str,model:str,checks:dict):
 fields,rows=_read_verification_rows();matches=[r for r in rows if r.get('record_id')==record_id]
 if len(matches)!=1:raise RuntimeError('verification row missing or duplicated')
 row=matches[0]
 if row.get('original_clause')!=source.get('original') or row.get('original_sha256')!=source.get('original_sha256'):
  raise RuntimeError('verification row source text/hash mismatch')
 # Only machine-candidate and machine-suggestion columns are changed here.
 row['machine_candidate_status']='GENERATED_PENDING_HUMAN_REVIEW'
 row['simplified_candidate']=candidate
 row['simplification_provenance']='machine_generated_unverified:groq:'+model
 row['candidate_origin']='machine_generated'
 row['automated_suggested_decision']=checks.get('evaluation_status','NEEDS HUMAN REVIEW')
 row['automated_suggestion_explanation']='Heuristic screen only; this is not legal approval. '+str(checks.get('evaluation_note','Human review required.'))
 row['automated_review_method']='NyayaLens heuristic marker screen; not legal validation'
 row['automated_checks_json']=json.dumps(checks,ensure_ascii=False,separators=(',',':'))
 row['verification_blocker']=''
 # Explicitly leave human-review fields as they were; candidate generation never
 # writes reviewer identities, decisions, comments, ratings or timestamps.
 _atomic_csv_write(fields,rows)

def _generation_progress_payload(db:Session,staged_rows:list[dict],failures:list[dict]|None=None):
 pairs=db.scalars(select(SentencePair)).all()
 pair_by_group={(p.group_key,p.language):p for p in pairs}
 existing_by_language={'English':0,'Hindi':0}; generated_by_language={'English':0,'Hindi':0}; pending_by_language={'English':0,'Hindi':0}
 for row in staged_rows:
  lang=row.get('language')
  pair=pair_by_group.get((row.get('record_id'),lang))
  has_candidate=bool((row.get('candidate_simplification') or row.get('simplified_candidate') or '').strip()) or pair is not None
  if has_candidate and lang in existing_by_language:existing_by_language[lang]+=1
  if pair and pair.provenance.startswith('machine_generated_unverified:groq:'):
   if lang in generated_by_language:generated_by_language[lang]+=1
   if lang in pending_by_language:pending_by_language[lang]+=1
 missing=sum(1 for row in staged_rows if not ((row.get('candidate_simplification') or row.get('simplified_candidate') or '').strip()) and (row.get('record_id'),row.get('language')) not in pair_by_group)
 counts={'English':sum(r.get('language')=='English' for r in staged_rows),'Hindi':sum(r.get('language')=='Hindi' for r in staged_rows)}
 return {'total_source_clauses':len(staged_rows),'source_by_language':counts,
         'existing_candidates_by_language':existing_by_language,'generated_by_groq_by_language':generated_by_language,
         'generated_candidates':sum(generated_by_language.values()),'generated_pending_human_review':sum(pending_by_language.values()),
         'failed_generations':len(failures or []),'failed_record_ids':[f.get('record_id') for f in (failures or [])],
         'remaining_without_candidate':missing,'database_sentence_pairs':len(pairs),
         'human_annotations':db.scalar(select(func.count()).select_from(Annotation)) or 0,
         'human_decisions_created_by_generation':0,'batch_size_limit':25,
         'notice':'Candidate generation and automated checks are machine outputs only. Every generated candidate remains pending human review; heuristic checks do not establish legal equivalence.'}

def _write_generation_progress(payload:dict):
 _GENERATION_PROGRESS.parent.mkdir(parents=True,exist_ok=True)
 temp=_GENERATION_PROGRESS.with_name(_GENERATION_PROGRESS.name+'.tmp')
 temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,_GENERATION_PROGRESS)

def _load_generation_failures():
 if not _GENERATION_FAILURES.exists():return []
 result=[]
 try:
  for line in _GENERATION_FAILURES.read_text(encoding='utf-8').splitlines():
   if line.strip():result.append(json.loads(line))
 except (OSError,UnicodeError,json.JSONDecodeError):return []
 return result

def _record_generation_failure(record_id:str,language:str,reason:str):
 _GENERATION_FAILURES.parent.mkdir(parents=True,exist_ok=True)
 # Keep diagnostics intentionally generic and never include provider response
 # bodies, request headers or environment values.
 safe={'record_id':record_id,'language':language,'reason':reason,'timestamp':datetime.now(timezone.utc).isoformat()}
 with _GENERATION_FAILURES.open('a',encoding='utf-8') as handle:handle.write(json.dumps(safe,ensure_ascii=False)+'\n')

@app.get('/api/v1/research/candidates/progress')
def candidate_generation_progress(db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 staged=_load_staged_source_rows();failures=_load_generation_failures()
 payload=_generation_progress_payload(db,staged,failures);_write_generation_progress(payload)
 return payload

@app.post('/api/v1/research/candidates/generate')
def generate_candidate_batch(body:CandidateBatchIn,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 if not _candidate_batch_lock.acquire(blocking=False):raise HTTPException(409,'A candidate-generation batch is already running.')
 try:
  if not provider_configured() or configured_provider()!='groq':
   raise HTTPException(503,'Groq is not configured inside this backend process. Start/restart FastAPI with GROQ_API_KEY configured in its environment; no fallback generation is performed.')
  try:staged=_load_staged_source_rows();fields,verification_rows=_read_verification_rows()
  except HTTPException:raise
  except Exception:raise HTTPException(503,'Candidate source files are unavailable.')
  if len(staged)!=300:raise HTTPException(409,f'Expected 300 staged source records; found {len(staged)}. No generation was started.')
  csv_by_id={r.get('record_id'):r for r in verification_rows if r.get('record_id')}
  pairs=db.scalars(select(SentencePair)).all();by_group={(p.group_key,p.language):p for p in pairs}
  failures=_load_generation_failures();failed_ids={f.get('record_id') for f in failures}
  selected=[]
  for source in staged:
   rid=source.get('record_id');lang=source.get('language');csv_row=csv_by_id.get(rid)
   if not rid or lang not in {'English','Hindi'}:continue
   existing=by_group.get((rid,lang))
   csv_candidate=(csv_row or {}).get('simplified_candidate','').strip()
   staged_candidate=(source.get('candidate_simplification') or source.get('simplified_candidate') or '').strip()
   if existing and not csv_candidate and existing.provenance.startswith('machine_generated_unverified:groq:'):
    try:
     existing_checks=analyze(existing.original,existing.simplified,lang)
     existing_model=existing.provenance.split(':',2)[-1]
     _sync_candidate_to_verification(rid,source,existing.simplified,existing_model,existing_checks)
    except Exception:
     # Leave database state intact. A later progress/generation request retries
     # the CSV projection without regenerating or duplicating the candidate.
     pass
   if existing or csv_candidate or staged_candidate:continue
   if rid in failed_ids and not body.retry_failed:continue
   selected.append(source)
   if len(selected)>=body.batch_size:break
  if not selected:
   payload=_generation_progress_payload(db,staged,failures);_write_generation_progress(payload)
   return {'batch_status':'no_eligible_records','processed':0,'results':[],'progress':payload}
  results=[];model=configured_model()
  for source in selected:
   rid=source['record_id'];lang=source['language'];original=source.get('original') or ''
   try:
    if not original or hashlib.sha256(original.encode('utf-8')).hexdigest()!=str(source.get('original_sha256') or '').lower():
     raise ValueError('source_original_hash_mismatch')
    if source.get('license_status')!='reviewed_approved':raise ValueError('source_license_not_approved')
    if source.get('source_sha256') and source.get('source_file'):
     source_path=Path(source['source_file']);source_path=source_path if source_path.is_absolute() else _PROJECT_ROOT/source_path
     if not source_path.is_file():raise ValueError('source_document_file_missing')
     digest=hashlib.sha256()
     with source_path.open('rb') as source_file:
      for chunk in iter(lambda:source_file.read(1024*1024),b''):digest.update(chunk)
     if digest.hexdigest().lower()!=str(source['source_sha256']).lower():raise ValueError('source_document_hash_mismatch')
    existing=db.scalar(select(SentencePair).where(SentencePair.group_key==rid,SentencePair.language==lang))
    if existing:
     results.append({'record_id':rid,'status':'skipped_existing','pair_id':existing.id});continue
    generated=simplify_candidate(original,lang)
    if generated.get('provider')!='groq' or generated.get('mode')!='hosted_model':raise ValueError('provider_did_not_return_groq_candidate')
    if (generated.get('language_check') or {}).get('status')!='PASS':raise ValueError('candidate_language_check_failed')
    candidate=str(generated.get('simplified') or '').strip()
    if not candidate or candidate=='CANNOT_SIMPLIFY':raise ValueError('provider_declined_or_returned_empty_candidate')
    checks=analyze(original,candidate,lang)
    # No automated output is treated as approval. Even a heuristic FAIL only
    # suggests risk and remains in the human queue.
    domain=str(source.get('legal_domain') or source.get('domain') or '').strip()
    domain_value=domain or 'unclassified'
    doc=db.scalar(select(SourceDocument).where(SourceDocument.source_url==source.get('source_url',''),
      SourceDocument.title==source.get('document_title',''),SourceDocument.language==lang,
      SourceDocument.sha256==source.get('source_sha256')))
    if doc is None:
     doc=SourceDocument(id=str(uuid.uuid4()),jurisdiction='India',domain=domain_value,
       title=source.get('document_title') or source.get('source_name') or 'Untitled source',
       source_url=source.get('source_url') or '',publisher=source.get('source_name') or None,language=lang,
       license=source.get('license') or 'unknown',sha256=source.get('source_sha256') or None,
       provenance={'record_id':rid,'document_id':source.get('document_id'),'source_file':source.get('source_file'),
         'license_status':source.get('license_status'),'attribution':source.get('attribution'),
         'license_evidence_url':source.get('license_evidence_url'),'source_language_status':source.get('source_language_status'),
         'translation_of':source.get('translation_of'),'domain_status':'NOT_PRESENT_IN_SOURCE' if not domain else 'FROM_SOURCE_METADATA'})
     db.add(doc);db.flush()
    prov='machine_generated_unverified:groq:'+model
    pair=SentencePair(id=str(uuid.uuid4()),original=original,simplified=candidate,source_url=source.get('source_url') or '',
      language=lang,domain=domain_value,context_before='',context_after='',source_document_id=doc.id,
      provenance=prov,status='llm_assisted_candidate',group_key=rid,dataset_version='aws-supreme-court-2023-v1')
    db.add(pair);db.flush()
    audit(db,u.id,'groq_candidate_generated','sentence_pair',pair.id,{'record_id':rid,'model':model,
      'automated_suggestion':checks.get('evaluation_status','NEEDS HUMAN REVIEW'),'human_review_status':'PENDING'})
    db.commit()
    try:_sync_candidate_to_verification(rid,source,candidate,model,checks)
    except Exception:
     # Database remains authoritative; surface a retryable sync warning without
     # rolling back or altering any existing human fields.
     results.append({'record_id':rid,'pair_id':pair.id,'status':'generated_pending_human_review','verification_csv_sync':'pending_retry'})
    else:results.append({'record_id':rid,'pair_id':pair.id,'status':'generated_pending_human_review',
      'automated_suggestion':checks.get('evaluation_status','NEEDS HUMAN REVIEW'),'human_verified':False})
    failed_ids.discard(rid)
   except Exception as exc:
    db.rollback()
    reason=str(exc) if str(exc) in {'source_original_hash_mismatch','source_license_not_approved','source_document_file_missing','source_document_hash_mismatch','provider_did_not_return_groq_candidate','candidate_language_check_failed','provider_declined_or_returned_empty_candidate'} else 'provider_or_persistence_error'
    _record_generation_failure(rid,lang,reason);failures.append({'record_id':rid,'language':lang,'reason':reason})
    results.append({'record_id':rid,'status':'failed','reason':reason})
  # Failures are skipped on ordinary retries to avoid an endless poison record;
  # explicitly retry_failed when correcting a transient source/provider problem.
  current_failures=_load_generation_failures()
  payload=_generation_progress_payload(db,staged,current_failures);_write_generation_progress(payload)
  return {'batch_status':'completed' if not any(r['status']=='failed' for r in results) else 'completed_with_failures',
    'processed':len(results),'results':results,'progress':payload}
 finally:_candidate_batch_lock.release()

@app.post('/api/v1/auth/login')
def login(body:LoginIn,request:Request,db:Session=Depends(get_db)):
 key=request.client.host if request.client else 'unknown';attempts=_login_attempts[key];now=time.time()
 while attempts and now-attempts[0]>300:attempts.popleft()
 if len(attempts)>=10:raise HTTPException(429,'Too many sign-in attempts; wait five minutes')
 u=db.scalar(select(User).where(User.email==body.email.lower()))
 if not u or not u.active or not verify_password(body.password,u.password_hash):attempts.append(now);raise HTTPException(401,'Invalid email or password')
 attempts.clear()
 return {"access_token":issue_token(u),"token_type":"bearer","expires_in":1800,"user":user_out(u)}
@app.get('/api/v1/auth/me')
def me(u:User=Depends(actor)):return user_out(u)
@app.post('/api/v1/users',status_code=201)
def create_user(body:UserIn,db:Session=Depends(get_db),admin:User=Depends(require('admin'))):
 if db.scalar(select(User).where(User.email==body.email.lower())):raise HTTPException(409,'Email already registered')
 u=User(id=str(uuid.uuid4()),email=body.email.lower(),display_name=body.display_name,role=body.role,password_hash=hash_password(body.password))
 db.add(u);audit(db,admin.id,'user_create','user',u.id,{'role':u.role});db.commit();return user_out(u)
@app.get('/api/v1/users')
def list_users(db:Session=Depends(get_db),admin:User=Depends(require('admin'))):return [user_out(u) for u in db.scalars(select(User).order_by(User.email)).all()]

@app.post('/api/v1/analyze')
def analyze_pair(body:AnalyzeIn,db:Session=Depends(get_db),u:User=Depends(actor)):
 result=analyze(body.original,body.simplified,body.language)
 p=Prediction(id=str(uuid.uuid4()),score=result['score'],decision=result['decision'],details=result)
 db.add(p);audit(db,u.id,'analysis','prediction',p.id,{'language':body.language,'domain':body.domain});db.commit();result['prediction_id']=p.id;return result

@app.post('/api/v1/documents',status_code=201)
async def upload_document(file:UploadFile=File(...),meta:str=Query(default='{}'),db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 name=(file.filename or '').lower()
 if not(name.endswith('.pdf') or name.endswith('.txt')):raise HTTPException(415,'Only PDF or UTF-8 plain text files are accepted')
 try: m=DocumentIn.model_validate_json(meta)
 except Exception:raise HTTPException(422,'meta must be a JSON object matching document metadata fields')
 content=await file.read(15*1024*1024+1)
 if len(content)>15*1024*1024:raise HTTPException(413,'Maximum upload size is 15 MiB')
 if name.endswith('.pdf'):
  if file.content_type not in (None,'application/pdf','application/octet-stream'):raise HTTPException(415,'PDF uploads require application/pdf content type')
  if not content.startswith(b'%PDF-'):raise HTTPException(415,'File content does not look like a PDF')
  try:
   import fitz
   doc=fitz.open(stream=content,filetype='pdf');text='\n'.join(f'[page {i+1}]\n'+page.get_text() for i,page in enumerate(doc))
  except Exception:raise HTTPException(422,'PDF extraction failed; OCR is not enabled')
 else:
  if file.content_type not in (None,'text/plain','application/octet-stream'):raise HTTPException(415,'Text uploads require text/plain content type')
  try:text=content.decode('utf-8')
  except UnicodeDecodeError:raise HTTPException(415,'Text upload must be UTF-8')
 did=str(uuid.uuid4());sha=hashlib.sha256(content).hexdigest()
 d=SourceDocument(id=did,**m.model_dump(),sha256=sha,extracted_text=text,provenance={'filename':os.path.basename(file.filename or 'upload'),'bytes':len(content),'review_required':True})
 db.add(d);audit(db,u.id,'document_upload','source_document',did,{'sha256':sha});db.commit()
 return {**doc_out(d),'text':text,'review_required':True,'note':'Review extracted text before creating pair records.'}
@app.post('/api/v1/documents/register',status_code=201)
def register_document(body:DocumentIn,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 did=str(uuid.uuid4());d=SourceDocument(id=did,**body.model_dump(),sha256=None,provenance={'registered_without_file':True,'hash_status':'not available; raw source bytes not uploaded'})
 db.add(d);audit(db,u.id,'document_register','source_document',did);db.commit();return doc_out(d)
@app.get('/api/v1/documents')
def list_documents(limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0),db:Session=Depends(get_db),u:User=Depends(actor)):
 items=db.scalars(select(SourceDocument).order_by(SourceDocument.created_at.desc(),SourceDocument.id).limit(limit).offset(offset)).all();total=db.scalar(select(func.count()).select_from(SourceDocument)) or 0;return {'items':[doc_out(x) for x in items],'limit':limit,'offset':offset,'total':total}
@app.get('/api/v1/documents/{doc_id}')
def get_document(doc_id:str,db:Session=Depends(get_db),u:User=Depends(actor)):
 d=db.get(SourceDocument,doc_id)
 if not d:raise HTTPException(404,'Document not found')
 return {**doc_out(d),'text':d.extracted_text}
@app.patch('/api/v1/documents/{doc_id}')
def patch_document(doc_id:str,body:DocumentPatch,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 d=db.get(SourceDocument,doc_id)
 if not d:raise HTTPException(404,'Document not found')
 for k,v in body.model_dump(exclude_none=True).items():setattr(d,k,v)
 audit(db,u.id,'document_update','source_document',doc_id);db.commit();return doc_out(d)
@app.delete('/api/v1/documents/{doc_id}',status_code=204)
def delete_document(doc_id:str,db:Session=Depends(get_db),u:User=Depends(require('admin'))):
 d=db.get(SourceDocument,doc_id)
 if not d:raise HTTPException(404,'Document not found')
 audit(db,u.id,'document_delete','source_document',doc_id);db.delete(d);db.commit()

@app.post('/api/v1/pairs',status_code=201)
def create_pair(body:PairIn,db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 if body.source_document_id and not db.get(SourceDocument,body.source_document_id):raise HTTPException(422,'Unknown source document')
 p=SentencePair(id=str(uuid.uuid4()),**body.model_dump());db.add(p);audit(db,u.id,'pair_create','sentence_pair',p.id,{'status':p.status});db.commit();return pair_out(p)
@app.get('/api/v1/pairs')
def list_pairs(language:Literal['English','Hindi']|None=None,status:str|None=None,domain:str|None=None,query:str|None=None,limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0),db:Session=Depends(get_db),u:User=Depends(actor)):
 q=select(SentencePair)
 if language:q=q.where(SentencePair.language==language)
 if status:q=q.where(SentencePair.status==status)
 if domain:q=q.where(SentencePair.domain==domain)
 if query:q=q.where((SentencePair.original.ilike(f'%{query}%'))|(SentencePair.simplified.ilike(f'%{query}%')))
 rows=db.scalars(q.order_by(SentencePair.created_at.desc(),SentencePair.id).limit(limit).offset(offset)).all();return {'items':[pair_out(p) for p in rows],'limit':limit,'offset':offset}
@app.get('/api/v1/pairs/{pair_id}')
def get_pair(pair_id:str,db:Session=Depends(get_db),u:User=Depends(actor)):
 p=db.get(SentencePair,pair_id)
 if not p:raise HTTPException(404,'Pair not found')
 return pair_out(p)
@app.patch('/api/v1/pairs/{pair_id}')
def patch_pair(pair_id:str,body:PairPatch,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 p=db.get(SentencePair,pair_id)
 if not p:raise HTTPException(404,'Pair not found')
 for k,v in body.model_dump(exclude_none=True).items():setattr(p,k,v)
 audit(db,u.id,'pair_update','sentence_pair',pair_id);db.commit();return pair_out(p)
@app.delete('/api/v1/pairs/{pair_id}',status_code=204)
def delete_pair(pair_id:str,db:Session=Depends(get_db),u:User=Depends(require('admin'))):
 p=db.get(SentencePair,pair_id)
 if not p:raise HTTPException(404,'Pair not found')
 audit(db,u.id,'pair_delete','sentence_pair',pair_id);db.delete(p);db.commit()

@app.post('/api/v1/dataset/import')
async def import_pairs(file:UploadFile=File(...),db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 raw=await file.read(25*1024*1024+1)
 if len(raw)>25*1024*1024:raise HTTPException(413,'Maximum import size is 25 MiB')
 try:
  if (file.filename or '').lower().endswith('.csv'):
   rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
  elif (file.filename or '').lower().endswith(('.json','.jsonl')):
   st=raw.decode('utf-8');rows=json.loads(st) if file.filename.lower().endswith('.json') else [json.loads(x) for x in st.splitlines() if x.strip()]
   if isinstance(rows,dict):rows=rows.get('items',[])
  else:raise HTTPException(415,'Use .csv, .json, or .jsonl')
 except HTTPException:raise
 except Exception:raise HTTPException(422,'Invalid UTF-8 or malformed data file')
 planned=[]
 for row_num,row in enumerate(rows,1):
  try:
   if not isinstance(row,dict):raise ValueError('each row must be an object')
   # Human annotations and adjudications are never accepted through candidate import.
   human_fields=('human_score','annotator_id','adjudicated_score','gold_score','reviewer_decision','reviewer_id','verification_timestamp')
   if any(str(row.get(key) or '').strip() for key in human_fields):raise ValueError('candidate import cannot contain human ratings or verification decisions')
   if row.get('record_id'):
    original=row.get('original') or row.get('original_clause') or ''
    simplified=row.get('simplified') or row.get('simplified_candidate') or ''
    if not original.strip():raise ValueError('original text is required')
    if not simplified.strip() or simplified.strip().upper()=='NOT_GENERATED':raise ValueError('simplified candidate is required; NOT_GENERATED rows cannot be imported')
    if not row.get('original_sha256'):raise ValueError('original_sha256 is required for source-locked records')
    if hashlib.sha256(original.encode('utf-8')).hexdigest()!=str(row['original_sha256']).strip().lower():raise ValueError('original text hash mismatch; source text must remain exact')
    required=('source_name','source_url','language','domain','group_key','generation_method','license','license_status','attribution')
    missing=[key for key in required if not str(row.get(key) or '').strip()]
    if missing:raise ValueError('required source/candidate metadata missing: '+', '.join(missing))
    if row['language'] not in {'English','Hindi'}:raise ValueError('language must be English or Hindi')
    if row['license_status']!='reviewed_approved':raise ValueError('source license must be reviewed_approved before import')
    method=str(row['generation_method']).strip()
    provenance='machine_generated_unverified:'+method
    if len(provenance)>100:raise ValueError('generation_method is too long to preserve in provenance')
    status='llm_assisted_candidate' if method.lower().startswith(('llm:','hosted_llm:','local_llm:')) else 'candidate'
    payload={'original':original,'simplified':simplified,'source_url':row['source_url'],'language':row['language'],
             'domain':row['domain'],'context_before':'','context_after':'','provenance':provenance,'status':status,
             'group_key':row['group_key'],'dataset_version':'candidate-import-v1','source_document_id':None}
    body=PairIn.model_validate(payload)
   else:
    body=PairIn.model_validate(row)
    if not body.original.strip() or not body.simplified.strip():raise ValueError('original and simplified text must not be blank')
    if body.status=='adjudicated' or str(row.get('gold_score') or '').strip():raise ValueError('imports cannot create adjudicated labels')
    if row.get('original_sha256') and hashlib.sha256(body.original.encode('utf-8')).hexdigest()!=str(row['original_sha256']).strip().lower():raise ValueError('original text hash mismatch')
   planned.append((row,body))
  except Exception as e:raise HTTPException(422,f'Invalid candidate row {row_num}: {str(e)[:200]}')
 created=[];skipped=[];documents={}
 try:
  for row,body in planned:
   existing=db.scalar(select(SentencePair).where(SentencePair.group_key==body.group_key,SentencePair.language==body.language))
   if existing:
    if existing.original!=body.original or existing.simplified!=body.simplified:
     raise HTTPException(409,f'Conflicting pair already exists for group_key {body.group_key}')
    skipped.append(existing.id);continue
   document_id=body.source_document_id
   if row.get('record_id'):
    doc_key=(row['source_url'],row['source_name'],row['language'],row['domain'])
    doc=documents.get(doc_key)
    if doc is None:
     doc=db.scalar(select(SourceDocument).where(SourceDocument.source_url==row['source_url'],SourceDocument.title==row['source_name'],SourceDocument.language==row['language'],SourceDocument.domain==row['domain']))
     if doc is None:
      doc=SourceDocument(id=str(uuid.uuid4()),jurisdiction='India',domain=row['domain'],title=row['source_name'],source_url=row['source_url'],
                         language=row['language'],license=row['license'],sha256=row.get('source_sha256') or None,
                         provenance={'license_status':row['license_status'],'attribution':row['attribution'],'document_id':row.get('document_id') or '',
                                     'license_evidence_url':row.get('license_evidence_url') or '', 'source_language_status':row.get('source_language_status') or '',
                                     'translation_of':row.get('translation_of') or '', 'source_file':row.get('source_file') or ''})
      db.add(doc)
     documents[doc_key]=doc
    document_id=doc.id
   values=body.model_dump();values['source_document_id']=document_id
   p=SentencePair(id=str(uuid.uuid4()),**values);db.add(p);created.append(p.id)
   details={'status':p.status,'language':p.language,'source_url':p.source_url}
   if row.get('record_id'):details.update({'record_id':row['record_id'],'original_sha256':row['original_sha256'],'generation_method':row['generation_method'],
                                           'license_status':row['license_status'],'source_page':row.get('source_page') or '',
                                           'section_number':row.get('section_number') or '', 'translation_of':row.get('translation_of') or ''})
   audit(db,u.id,'dataset_import_pair','sentence_pair',p.id,details)
  audit(db,u.id,'dataset_import','dataset',None,{'imported':len(created),'skipped_identical':len(skipped),'filename':os.path.basename(file.filename or '')})
  db.commit()
 except HTTPException:
  db.rollback();raise
 except Exception:
  db.rollback();raise HTTPException(422,'Candidate import failed; no rows were committed')
 return {'imported':len(created),'skipped_identical':len(skipped),'status':'candidate','ids':created}

@app.get('/api/v1/dataset/candidate-template')
def candidate_import_template(u:User=Depends(require('researcher','admin'))):
 path=Path(__file__).resolve().parents[2]/'data'/'templates'/'candidate_pair_import_template.csv'
 if not path.exists():raise HTTPException(404,'Candidate CSV template is unavailable')
 return FileResponse(path,media_type='text/csv',filename='nyayalens_candidate_pair_import_template.csv')
@app.get('/api/v1/dataset/export')
def export_pairs(format:Literal['json','jsonl','csv']='jsonl',status:str|None=None,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 q=select(SentencePair).order_by(SentencePair.id)
 if status:q=q.where(SentencePair.status==status)
 rows=[pair_out(x) for x in db.scalars(q).all()]
 if format=='csv':
  s=io.StringIO();cols=['id','original','simplified','source_url','language','domain','context_before','context_after','provenance','status','group_key','dataset_version','source_document_id'];w=csv.DictWriter(s,fieldnames=cols);w.writeheader();w.writerows([{k:r[k] for k in cols} for r in rows]);data=s.getvalue();media='text/csv';suffix='csv'
 elif format=='json':data=json.dumps(rows,ensure_ascii=False,indent=2);media='application/json';suffix='json'
 else:data='\n'.join(json.dumps(r,ensure_ascii=False) for r in rows);media='application/x-ndjson';suffix='jsonl'
 return StreamingResponse(iter([data]),media_type=media,headers={'Content-Disposition':f'attachment; filename=nyayalens-pairs.{suffix}'})

@app.post('/api/v1/annotations',status_code=201)
def annotate(body:AnnotationIn,db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 score=lmp_annotation_score(body)
 if not db.get(SentencePair,body.pair_id):raise HTTPException(404,'Pair not found')
 if set(body.tags)-TAGS:raise HTTPException(422,'Unknown annotation tag')
 if set(body.critical_error_categories)-CRITICAL_CATEGORIES:raise HTTPException(422,'Unknown critical error category')
 values=body.model_dump();values['score']=score;values['meaning_score']=score
 if db.scalar(select(Annotation).where(Annotation.pair_id==body.pair_id,Annotation.annotator_id==u.id)):raise HTTPException(409,'This annotator has already rated this pair')
 a=Annotation(id=str(uuid.uuid4()),annotator_id=u.id,**values);db.add(a)
 pair=db.get(SentencePair,body.pair_id)
 if pair.status=='candidate':pair.status='human_annotated'
 audit(db,u.id,'annotation_submit','annotation',a.id,{'pair_id':body.pair_id,'score':score,'score_scale':body.score_scale});db.commit();return ann_out(a)
@app.patch('/api/v1/annotations/{annotation_id}')
def edit_annotation(annotation_id:str,body:AnnotationIn,db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 a=db.get(Annotation,annotation_id)
 if not a:raise HTTPException(404,'Annotation not found')
 if a.score_scale!='LMP_1_10':raise HTTPException(409,'Legacy-scale ratings are immutable and cannot be relabeled as current LMP_1_10 annotations')
 if u.role=='annotator' and a.annotator_id!=u.id:raise HTTPException(403,'Annotators may edit only their own explicit submission')
 if body.pair_id!=a.pair_id:raise HTTPException(422,'Editing cannot move a rating to another pair')
 score=lmp_annotation_score(body)
 if set(body.tags)-TAGS or set(body.critical_error_categories)-CRITICAL_CATEGORIES:raise HTTPException(422,'Unknown annotation category')
 previous=ann_out(a);values=body.model_dump();values['score']=score;values['meaning_score']=score
 for key in ('score','meaning_score','score_scale','readability_score','legal_accuracy_score','critical_error','critical_error_categories','tags','rationale','confidence','note'):setattr(a,key,values[key])
 audit(db,u.id,'annotation_edit','annotation',a.id,{'pair_id':a.pair_id,'before':previous,'after':values});db.commit();return ann_out(a)
@app.get('/api/v1/annotations/queue')
def queue(limit:int=Query(50,ge=1,le=200),language:Literal['English','Hindi']|None=None,domain:str|None=None,flagged:bool=False,db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 rated=select(Annotation.pair_id).where(Annotation.annotator_id==u.id)
 q=select(SentencePair).where(SentencePair.status.in_(['candidate','human_annotated','llm_assisted_candidate']),~SentencePair.id.in_(rated))
 if language:q=q.where(SentencePair.language==language)
 if domain:q=q.where(SentencePair.domain==domain)
 if flagged:q=q.where((SentencePair.status=='llm_assisted_candidate')|(SentencePair.provenance.ilike('%flagged%')))
 rows=db.scalars(q.order_by(SentencePair.created_at,SentencePair.id).limit(limit)).all()
 return {'items':[pair_out(p) for p in rows]}
@app.get('/api/v1/annotations/progress')
def annotation_progress(db:Session=Depends(get_db),u:User=Depends(actor)):
 slots=db.scalar(select(func.count()).select_from(CollectionSlot)) or 0
 pairs=db.scalar(select(func.count()).select_from(SentencePair)) or 0
 rated=db.scalar(select(func.count()).select_from(Annotation)) or 0
 adjudicated=db.scalar(select(func.count()).select_from(Adjudication)) or 0
 completed=db.scalar(select(func.count(func.distinct(Annotation.pair_id)))) or 0
 legacy=db.scalar(select(func.count()).select_from(Annotation).where(Annotation.score_scale!='LMP_1_10')) or 0
 current=db.scalar(select(func.count()).select_from(Annotation).where(Annotation.score_scale=='LMP_1_10')) or 0
 return {'target_slots':slots,'pairs_collected':pairs,'annotation_submissions':rated,'lmp_1_10_submissions':current,'legacy_scale_submissions':legacy,'pairs_with_human_annotations':completed,'adjudicated_pairs':adjudicated,'remaining_pair_slots':max(0,slots-pairs)}
@app.get('/api/v1/annotations/mine')
def my_annotations(db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 return [ann_out(x) for x in db.scalars(select(Annotation).where(Annotation.annotator_id==u.id).order_by(Annotation.created_at.desc())).all()]
@app.get('/api/v1/annotations/repeat-queue')
def repeat_queue(db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 chosen=db.scalars(select(RepeatSelection).where(RepeatSelection.annotator_id==u.id).order_by(RepeatSelection.selected_at)).all()
 done={x.pair_id for x in db.scalars(select(RepeatAnnotation).where(RepeatAnnotation.annotator_id==u.id,RepeatAnnotation.score_scale=='LMP_1_10')).all()}
 return {'target':30,'pool_available':db.scalar(select(func.count()).select_from(Annotation).where(Annotation.annotator_id==u.id,Annotation.score_scale=='LMP_1_10')) or 0,'selected':len(chosen),'completed':len(done),'remaining':max(0,len(chosen)-len(done)),'items':[{'pair':pair_out(db.get(SentencePair,x.pair_id)),'repeat_id':x.pair_id} for x in chosen if x.pair_id not in done]}
@app.post('/api/v1/annotations/repeat-queue/initialize')
def initialize_repeat_queue(db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 existing=db.scalar(select(func.count()).select_from(RepeatSelection).where(RepeatSelection.annotator_id==u.id)) or 0
 if not existing:
  rated=db.scalars(select(Annotation).where(Annotation.annotator_id==u.id,Annotation.score_scale=='LMP_1_10').order_by(func.random()).limit(30)).all()
  if len(rated)<30:return {'target':30,'selected':0,'completed':0,'pool_available':len(rated),'remaining':0,'items':[],'status':'need_30_original_ratings'}
  for a in rated:db.add(RepeatSelection(id=str(uuid.uuid4()),annotator_id=u.id,pair_id=a.pair_id))
  audit(db,u.id,'repeat_sample_select','annotation_batch',None,{'selected_count':30,'method':'database_random_sample'});db.commit()
 return repeat_queue(db,u)
@app.post('/api/v1/annotations/repeat',status_code=201)
def submit_repeat(body:AnnotationIn,db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 orig=db.scalar(select(Annotation).where(Annotation.pair_id==body.pair_id,Annotation.annotator_id==u.id))
 if not orig:raise HTTPException(403,'Repeat rating is only available for pairs you originally rated')
 if orig.score_scale!='LMP_1_10':raise HTTPException(409,'Legacy-scale ratings cannot enter the 1–10 LMP repeat queue')
 if not db.scalar(select(RepeatSelection).where(RepeatSelection.pair_id==body.pair_id,RepeatSelection.annotator_id==u.id)):raise HTTPException(403,'Pair is not in the selected blind repeat sample')
 if set(body.tags)-TAGS:raise HTTPException(422,'Unknown annotation tag')
 if set(body.critical_error_categories)-CRITICAL_CATEGORIES:raise HTTPException(422,'Unknown critical error category')
 score=lmp_annotation_score(body)
 if db.scalar(select(RepeatAnnotation).where(RepeatAnnotation.pair_id==body.pair_id,RepeatAnnotation.annotator_id==u.id)):raise HTTPException(409,'Repeat rating already submitted')
 x=RepeatAnnotation(id=str(uuid.uuid4()),pair_id=body.pair_id,annotator_id=u.id,score=score,meaning_score=score,score_scale=body.score_scale,readability_score=body.readability_score,legal_accuracy_score=body.legal_accuracy_score,critical_error=body.critical_error,critical_error_categories=body.critical_error_categories,tags=body.tags,rationale=body.rationale);db.add(x);audit(db,u.id,'repeat_annotation','sentence_pair',body.pair_id,{'score':score,'score_scale':body.score_scale});db.commit();return {'pair_id':x.pair_id,'score':x.score,'score_scale':x.score_scale,'annotator_id':x.annotator_id,'created_at':x.created_at.isoformat()}
@app.get('/api/v1/annotations/intra-consistency')
def intra_consistency(db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 original=db.scalars(select(Annotation).where(Annotation.annotator_id==u.id,Annotation.score_scale=='LMP_1_10').order_by(Annotation.pair_id)).all();repeat=db.scalars(select(RepeatAnnotation).where(RepeatAnnotation.annotator_id==u.id,RepeatAnnotation.score_scale=='LMP_1_10')).all();rmap={x.pair_id:x.meaning_score if x.meaning_score is not None else x.score for x in repeat};sample={x.pair_id for x in db.scalars(select(RepeatSelection).where(RepeatSelection.annotator_id==u.id)).all()};pairs=[(x.meaning_score if x.meaning_score is not None else x.score,rmap[x.pair_id]) for x in original if x.pair_id in sample and x.pair_id in rmap]
 if len(sample)<30 or len(pairs)<30:return {'status':'incomplete','required':30,'completed':len(pairs),'statistics':None}
 diffs=[abs(a-b) for a,b in pairs]
 dimensions={'meaning_preservation':(Annotation.meaning_score,RepeatAnnotation.meaning_score),'readability':(Annotation.readability_score,RepeatAnnotation.readability_score),'legal_correctness':(Annotation.legal_accuracy_score,RepeatAnnotation.legal_accuracy_score)}
 descriptive={};consistency_by_dimension={}
 for name,(original_field,repeat_field) in dimensions.items():
  vals=[getattr(x,name_field) for x in original for name_field in [original_field.key] if getattr(x,name_field) is not None]
  if name=='meaning_preservation':vals=[x.meaning_score if x.meaning_score is not None else x.score for x in original]
  descriptive[name]={'n':len(vals),'mean':round(statistics.mean(vals),3),'median':statistics.median(vals),'stdev':round(statistics.stdev(vals),3) if len(vals)>1 else 0.0,'minimum':min(vals),'maximum':max(vals)} if vals else {'n':0}
  matched=[(getattr(a,original_field.key),getattr(r,repeat_field.key)) for a in original if a.pair_id in sample for r in repeat if r.pair_id==a.pair_id and getattr(a,original_field.key) is not None and getattr(r,repeat_field.key) is not None]
  if name=='meaning_preservation':matched=[(a.meaning_score if a.meaning_score is not None else a.score,r.meaning_score if r.meaning_score is not None else r.score) for a in original if a.pair_id in sample for r in repeat if r.pair_id==a.pair_id]
  if matched:
   ds=[abs(a-b) for a,b in matched];consistency_by_dimension[name]={'n':len(ds),'exact_agreement':sum(d==0 for d in ds)/len(ds),'within_one_point':sum(d<=1 for d in ds)/len(ds),'mean_absolute_difference':sum(ds)/len(ds)}
 return {'status':'computed','required':30,'completed':len(pairs),'exact_agreement':sum(d==0 for d in diffs)/len(diffs),'within_one_point':sum(d<=1 for d in diffs)/len(diffs),'mean_absolute_score_difference':sum(diffs)/len(diffs),'pairs':len(pairs),'descriptive_statistics':descriptive,'dimension_consistency':consistency_by_dimension}
@app.get('/api/v1/annotations/summary')
def annotation_summary(pair_id:str|None=None,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 q=select(Annotation).where(Annotation.score_scale=='LMP_1_10')
 if pair_id:q=q.where(Annotation.pair_id==pair_id)
 groups={}
 for a in db.scalars(q.order_by(Annotation.pair_id,Annotation.created_at)).all():groups.setdefault(a.pair_id,[]).append(a.score)
 return [{'pair_id':k,'annotation_count':len(v),'score_scale':'LMP_1_10','average_score':sum(v)/len(v),'score_range':max(v)-min(v),'disagreement_flag':len(v)>1 and max(v)-min(v)>=3} for k,v in groups.items()]
@app.get('/api/v1/annotations/export')
def export_annotations(format:Literal['json','csv']='json',db:Session=Depends(get_db),u:User=Depends(require('annotator','researcher','admin'))):
 q=select(Annotation,SentencePair,Adjudication).join(SentencePair,Annotation.pair_id==SentencePair.id).outerjoin(Adjudication,Adjudication.pair_id==SentencePair.id)
 if u.role=='annotator':q=q.where(Annotation.annotator_id==u.id)
 rows=db.execute(q.order_by(SentencePair.id,Annotation.created_at)).all()
 ratings={}
 for a,p,g in rows:
  item=ratings.setdefault(p.id,{'pair_id':p.id,'original':p.original,'simplified':p.simplified,'language':p.language,'legal_domain':p.domain,'source_url':p.source_url,'group_key':p.group_key,'provenance':p.provenance,'status':p.status,'annotations':[],'repeat_annotations':[],'adjudication':None})
  item['annotations'].append({'annotator_id':a.annotator_id,'meaning_preservation':a.meaning_score if a.meaning_score is not None else a.score,'score_scale':a.score_scale,'readability_score':a.readability_score,'legal_correctness_score':a.legal_accuracy_score,'critical_error':a.critical_error,'critical_error_categories':a.critical_error_categories or [],'explanation':a.rationale,'tags':a.tags,'confidence':a.confidence,'timestamp':a.created_at.isoformat()})
  if g:item['adjudication']={'gold_score':g.gold_score,'score_scale':g.score_scale,'reviewer_id':g.reviewer_id,'rationale':g.rationale,'timestamp':g.created_at.isoformat()}
 for x in ratings.values():
  reps=db.scalars(select(RepeatAnnotation).where(RepeatAnnotation.pair_id==x['pair_id']).order_by(RepeatAnnotation.created_at)).all()
  x['repeat_annotations']=[{'annotator_id':r.annotator_id,'meaning_preservation':r.meaning_score if r.meaning_score is not None else r.score,'score_scale':r.score_scale,'readability_score':r.readability_score,'legal_correctness_score':r.legal_accuracy_score,'critical_error':r.critical_error,'critical_error_categories':r.critical_error_categories or [],'explanation':r.rationale,'tags':r.tags,'timestamp':r.created_at.isoformat()} for r in reps]
 data=list(ratings.values())
 if format=='json':body=json.dumps(data,ensure_ascii=False,indent=2);media='application/json';suffix='json'
 else:
  flat=[]
  for p in data:
   for a in p['annotations']:flat.append({**{k:v for k,v in p.items() if k not in {'annotations','repeat_annotations','adjudication'}},**a,'repeat_annotations':json.dumps(p['repeat_annotations'],ensure_ascii=False),'adjudication':json.dumps(p['adjudication'],ensure_ascii=False) if p['adjudication'] else ''})
  stream=io.StringIO();fields=list(flat[0]) if flat else ['pair_id','original','simplified','language','legal_domain','source_url','group_key','provenance','status','annotator_id','meaning_preservation','score_scale','readability_score','legal_correctness_score','critical_error','critical_error_categories','explanation','tags','confidence','timestamp','repeat_annotations','adjudication'];w=csv.DictWriter(stream,fieldnames=fields);w.writeheader();w.writerows(flat);body=stream.getvalue();media='text/csv';suffix='csv'
 audit(db,u.id,'annotation_export','dataset',None,{'pairs':len(data),'format':format});db.commit()
 return StreamingResponse(iter([body]),media_type=media,headers={'Content-Disposition':f'attachment; filename=nyayalens-annotations.{suffix}'})
@app.get('/api/v1/annotations')
def list_annotations(pair_id:str|None=None,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 q=select(Annotation)
 if pair_id:q=q.where(Annotation.pair_id==pair_id)
 return [ann_out(x) for x in db.scalars(q.order_by(Annotation.created_at,Annotation.id)).all()]
@app.get('/api/v1/annotations/agreement')
def agreement(db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 groups={}
 for a in db.scalars(select(Annotation).where(Annotation.score_scale=='LMP_1_10').order_by(Annotation.pair_id)).all():groups.setdefault(a.pair_id,[]).append(a.score)
 groups={k:v for k,v in groups.items() if len(v)>=2}; pooled=[x for v in groups.values() for x in v]
 if len(groups)<2:return {'metric':'Krippendorff alpha (ordinal, squared-distance form)','alpha':None,'units':len(groups),'ratings':len(pooled),'status':'insufficient ratings; need at least two multiply-rated units'}
 nobs=sum(len(v)*(len(v)-1) for v in groups.values());Do=sum(sum((x-y)**2 for i,x in enumerate(v) for y in v[i+1:])*2 for v in groups.values())/nobs
 N=len(pooled);De=sum((x-y)**2 for i,x in enumerate(pooled) for y in pooled[i+1:])*2/(N*(N-1))
 alpha=None if De==0 else 1-Do/De
 return {'metric':'Krippendorff alpha (ordinal, squared-distance form)','alpha':alpha,'units':len(groups),'ratings':N,'status':'computed from current independent annotations' if alpha is not None else 'undefined: no pooled disagreement'}
@app.get('/api/v1/annotations/{annotation_id}')
def get_annotation(annotation_id:str,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 a=db.get(Annotation,annotation_id)
 if not a:raise HTTPException(404,'Annotation not found')
 return ann_out(a)
@app.delete('/api/v1/annotations/{annotation_id}',status_code=204)
def retract_annotation(annotation_id:str,reason:str=Query(min_length=5),db:Session=Depends(get_db),u:User=Depends(require('admin'))):
 a=db.get(Annotation,annotation_id)
 if not a:raise HTTPException(404,'Annotation not found')
 if db.get(Adjudication,a.pair_id):raise HTTPException(409,'Cannot retract a rating after adjudication')
 audit(db,u.id,'annotation_retract','annotation',annotation_id,{'pair_id':a.pair_id,'score':a.score,'annotator_id':a.annotator_id,'reason':reason});db.delete(a);db.commit()
@app.post('/api/v1/adjudications',status_code=201)
def adjudicate(body:AdjudicationIn,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 p=db.get(SentencePair,body.pair_id)
 if not p:raise HTTPException(404,'Pair not found')
 if p.status=='synthetic_fixture' or p.provenance=='synthetic_fixture':raise HTTPException(409,'Synthetic fixtures cannot be adjudicated as human gold')
 ratings=db.scalars(select(Annotation).where(Annotation.pair_id==body.pair_id,Annotation.score_scale=='LMP_1_10').order_by(Annotation.created_at)).all()
 reviewer_ids={a.annotator_id for a in ratings}
 if len(reviewer_ids)<2:raise HTTPException(409,'At least two independent LMP_1_10 human ratings are required')
 if u.id in reviewer_ids:raise HTTPException(409,'The adjudicator must be different from both primary reviewers')
 if db.scalar(select(Adjudication).where(Adjudication.pair_id==body.pair_id)):raise HTTPException(409,'Pair already adjudicated; adjudication is immutable')
 scores=[a.score for a in ratings]
 spread=sum((x-sum(scores)/len(scores))**2 for x in scores)/len(scores)
 x=Adjudication(pair_id=body.pair_id,gold_score=body.gold_score,score_scale=body.score_scale,reviewer_id=u.id,disagreement=spread,rationale=body.rationale);db.add(x);p.status='adjudicated';audit(db,u.id,'adjudication','sentence_pair',p.id,{'n_ratings':len(reviewer_ids),'disagreement_variance':spread,'score_scale':body.score_scale});db.commit()
 return {'pair_id':p.id,'gold_score':x.gold_score,'score_scale':x.score_scale,'decision':'Preserved' if x.gold_score>=8 else 'Partially Preserved' if x.gold_score>=4 else 'Not Preserved','status':'adjudicated','independent_ratings':len(reviewer_ids),'disagreement_variance':spread}
@app.get('/api/v1/adjudications/queue')
def adjudication_queue(db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 rows=db.scalars(select(SentencePair).where(SentencePair.status=='human_annotated').order_by(SentencePair.created_at)).all();out=[]
 for p in rows:
  anns=db.scalars(select(Annotation).where(Annotation.pair_id==p.id,Annotation.score_scale=='LMP_1_10').order_by(Annotation.created_at)).all()
  if len(anns)>=2:
   scores=[a.score for a in anns];average=sum(scores)/len(scores);spread=max(scores)-min(scores)
   out.append({'pair':pair_out(p),'ratings':[{'annotator_id':a.annotator_id,'score':a.score,'score_scale':a.score_scale,'tags':a.tags,'critical_error':a.critical_error,'critical_error_categories':a.critical_error_categories or [],'rationale':a.rationale,'confidence':a.confidence,'created_at':a.created_at.isoformat()} for a in anns],'average_score':average,'disagreement_range':spread,'disagreement_flag':spread>=3})
 return {'items':out}

@app.get('/api/v1/metrics/overview')
def overview(db:Session=Depends(get_db),u:User=Depends(actor)):
 counts=dict(db.execute(select(SentencePair.status,func.count()).group_by(SentencePair.status)).all());langs=dict(db.execute(select(SentencePair.language,func.count()).group_by(SentencePair.language)).all());gold=db.scalar(select(func.count()).select_from(Adjudication)) or 0
 return {'pairs':sum(counts.values()),'candidate':counts.get('candidate',0),'human_annotated':counts.get('human_annotated',0),'synthetic':counts.get('synthetic_fixture',0),'human_gold':gold,'gold_target':300,'gold_status':'Gold dataset incomplete' if gold<300 else '300 target reached; verify study balance and protocol','languages':langs,'evaluation':'Not yet evaluated'}
@app.get('/api/v1/dataset/gold-export')
def export_gold(format:Literal['jsonl','json','csv']='jsonl',db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 rows=db.execute(select(SentencePair,Adjudication).join(Adjudication,Adjudication.pair_id==SentencePair.id).where(SentencePair.status=='adjudicated',SentencePair.provenance!='synthetic_fixture').order_by(SentencePair.id)).all()
 data=[]
 for p,g in rows:
  item={'pair_id':p.id,'original':p.original,'simplified':p.simplified,'source_url':p.source_url,'language':p.language,'domain':p.domain,'context_before':p.context_before,'context_after':p.context_after,'group_key':p.group_key,'dataset_version':p.dataset_version,'provenance':p.provenance,'status':'adjudicated','gold_score':g.gold_score,'decision':'Preserved' if g.gold_score>=8 else 'Partially Preserved' if g.gold_score>=4 else 'Not Preserved','source_document_id':p.source_document_id,'disagreement':g.disagreement}
  if p.source_document_id:
   d=db.get(SourceDocument,p.source_document_id);item['source_url']=d.source_url if d else None;item['source_sha256']=d.sha256 if d else None;item['source_title']=d.title if d else None
  data.append(item)
 if format=='json':body=json.dumps(data,ensure_ascii=False,indent=2);media='application/json';suffix='json'
 elif format=='csv':
  s=io.StringIO();fields=list(data[0]) if data else ['pair_id','original','simplified','language','domain','group_key','provenance','status','gold_score']
  w=csv.DictWriter(s,fieldnames=fields);w.writeheader();w.writerows(data);body=s.getvalue();media='text/csv';suffix='csv'
 else:body='\n'.join(json.dumps(x,ensure_ascii=False) for x in data);media='application/x-ndjson';suffix='jsonl'
 audit(db,u.id,'gold_export','dataset',None,{'rows':len(data),'format':format});db.commit()
 return StreamingResponse(iter([body]),media_type=media,headers={'Content-Disposition':f'attachment; filename=nyayalens-gold.{suffix}'})
@app.get('/api/v1/models')
def models(u:User=Depends(actor)):return {'active':None,'available':[{'name':'NyayaLens-XLMR (JUDGEBERT-inspired)','status':'trainable; checkpoint must exist'}]}
@app.get('/api/v1/experiments')
def experiments(db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 rows=db.scalars(select(ExperimentRun).order_by(ExperimentRun.created_at.desc())).all();return [{'id':x.id,'name':x.name,'status':x.status,'config':x.config,'metrics':x.metrics,'error':x.error,'created_at':x.created_at.isoformat()} for x in rows]
@app.post('/api/v1/experiments/{name}/run',status_code=202)
def create_experiment(name:str,body:ExperimentIn,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 if name not in {'baselines','language','domain','sanity','qualitative','all'}:raise HTTPException(404,'Unknown experiment')
 x=ExperimentRun(id=str(uuid.uuid4()),name=name,config=body.config,dataset_version=body.dataset_version,status='pending',created_by=u.id)
 db.add(x);audit(db,u.id,'experiment_create','experiment_run',x.id,{'name':name});db.commit()
 return {'id':x.id,'name':name,'status':'pending','instruction':'Run the matching `python -m ml.run_experiment` command. API does not report unexecuted metrics.'}
@app.get('/api/v1/experiments/{run_id}')
def get_experiment(run_id:str,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 x=db.get(ExperimentRun,run_id)
 if not x:raise HTTPException(404,'Experiment run not found')
 return {'id':x.id,'name':x.name,'status':x.status,'config':x.config,'metrics':x.metrics,'error':x.error}
@app.patch('/api/v1/experiments/{run_id}')
def patch_experiment(run_id:str,body:ExperimentPatch,db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 x=db.get(ExperimentRun,run_id)
 if not x:raise HTTPException(404,'Experiment run not found')
 if body.config is not None:x.config=body.config
 if body.dataset_version is not None:x.dataset_version=body.dataset_version
 audit(db,u.id,'experiment_update','experiment_run',run_id,{'config_updated':body.config is not None,'dataset_version_updated':body.dataset_version is not None})
 db.commit()
 return {'id':x.id,'name':x.name,'status':x.status,'config':x.config,'dataset_version':x.dataset_version,'metrics':x.metrics,'error':x.error}
@app.delete('/api/v1/experiments/{run_id}',status_code=204)
def delete_experiment(run_id:str,db:Session=Depends(get_db),u:User=Depends(require('admin'))):
 x=db.get(ExperimentRun,run_id)
 if not x:raise HTTPException(404,'Experiment run not found')
 db.delete(x);db.commit()
@app.get('/api/v1/audit')
def audit_log(limit:int=Query(100,ge=1,le=500),db:Session=Depends(get_db),u:User=Depends(require('researcher','admin'))):
 rows=db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)).all();return [{'id':x.id,'actor_id':x.actor_id,'action':x.action,'object_type':x.object_type,'object_id':x.object_id,'details':x.details,'created_at':x.created_at.isoformat()} for x in rows]
