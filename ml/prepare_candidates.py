"""Reproducible candidate generator. It never emits human ratings or imports unapproved sources."""
import argparse,csv,json,os,re,sys,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from ml.provider_settings import resolve_provider

FIELDS={'source_name','source_url','license_status','language','domain','group_key','original'}
PATTERNS={
 'obligation':{'English':r'\b(?:shall|must|required to|is obligated to)\b','Hindi':r'(?:करना होगा|अनिवार्य|करना आवश्यक है|होगा)'},
 'permission':{'English':r'\b(?:may|permitted to|is entitled to|can)\b','Hindi':r'(?:कर सकता है|अनुमति है|सकता है|अधिकार है)'},
 'prohibition':{'English':r'\b(?:shall not|must not|may not|not|no)\b','Hindi':r'(?:नहीं|निषिद्ध|नहीं कर सकता)'},
 'date_deadline':{'English':r'\b\d+(?:\s+(?:days?|months?|years?))?\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b','Hindi':r'\d+(?:\s*(?:दिन|महीने|वर्ष))?'},
 'amount_number':{'English':r'(?:₹|Rs\.?\s*)?\b\d[\d,]*(?:\.\d+)?\b','Hindi':r'(?:₹|रु\.?\s*)?\b\d[\d,]*(?:\.\d+)?\b'},
 'condition':{'English':r'\b(?:if|provided that|subject to|in the event that)\b','Hindi':r'(?:यदि|बशर्ते|के अधीन)'},
 'exception':{'English':r'\b(?:unless|except|excluding|notwithstanding)\b','Hindi':r'(?:जब तक नहीं|सिवाय|के अतिरिक्त|अपवाद)'} }
def invariants(text,lang):
 return {k:[m.group(0).casefold() for m in re.finditer(v[lang],text,re.I)] for k,v in PATTERNS.items()}
def generate(original,lang,meta):
 provider=resolve_provider();base=provider['base_url'].rstrip('/');model=provider['model'];key=provider['api_key']
 if not base or not model: raise RuntimeError('Configure GROQ_API_KEY and GROQ_MODEL for Groq, or the NYAYALENS_LLM_* provider settings.')
 if provider['provider']=='groq' and not key: raise RuntimeError('GROQ_API_KEY is required for Groq requests.')
 langname='English' if lang=='English' else 'Hindi'
 prompt=f"Rewrite this {langname} legal clause in plain language, in the SAME language. Preserve all legal effect, parties, obligations, permissions, prohibitions, conditions, exceptions, numbers and deadlines exactly. Return only the rewrite. If unsafe to simplify, return exactly CANNOT_SIMPLIFY. Clause: {original}"
 payload=json.dumps({'model':model,'messages':[{'role':'system','content':'You propose candidate simplifications for human review. Never add legal advice.'},{'role':'user','content':prompt}],'temperature':0.0}).encode()
 headers={'Content-Type':'application/json','User-Agent':'NyayaLens/0.1 (legal text research prototype)'}
 if key: headers['Authorization']='Bearer '+key
 req=urllib.request.Request(base+'/chat/completions',data=payload,headers=headers,method='POST')
 with urllib.request.urlopen(req,timeout=120) as r: out=json.load(r)['choices'][0]['message']['content'].strip()
 return out

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--sources',default='data/candidates/source_clauses.jsonl');ap.add_argument('--out',default='data/candidates/generated_candidates.jsonl');ap.add_argument('--report',default='reports/dataset_preparation.json');ap.add_argument('--allow-unverified-license',action='store_true');a=ap.parse_args()
 src=Path(a.sources);rows=[]
 if src.exists():
  for n,line in enumerate(src.read_text(encoding='utf8').splitlines(),1):
   if not line.strip():continue
   x=json.loads(line);miss=FIELDS-set(x)
   if miss:raise SystemExit(f'line {n}: missing {sorted(miss)}')
   if x['language'] not in ('English','Hindi'):raise SystemExit(f'line {n}: invalid language')
   if x['license_status']!='reviewed_approved' and not a.allow_unverified_license:continue
   if not x['original'].strip() or not x['source_url'].startswith('https://'):continue
   rows.append(x)
 counts={k:sum(x['language']==k for x in rows) for k in ('English','Hindi')};out=[];rejected=[]
 for x in rows:
  try:simp=generate(x['original'],x['language'],x)
  except Exception as e:rejected.append({'source_url':x['source_url'],'reason':str(e)});continue
  if not simp or simp=='CANNOT_SIMPLIFY' or simp==x['original']:
   rejected.append({'source_url':x['source_url'],'reason':'empty/unsafe/unchanged generation'});continue
  before=invariants(x['original'],x['language']);after=invariants(simp,x['language']);changed=[k for k in before if before[k]!=after[k]]
  provider=resolve_provider()
  out.append({**x,'simplified':simp,'provenance':f"machine_generated_unverified:{provider['provider']}",'generation_method':provider['model'] or 'configured-chat-completions','human_score':None,'annotator_id':None,'adjudicated_score':None,'status':'candidate' if not changed else 'candidate_flagged','validation':{'invariant_changes':changed,'requires_human_review':True,'source_license_reviewed':x['license_status']=='reviewed_approved'}})
 Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf8')
 csvpath=Path(a.out).with_suffix('.csv');cols=['source_name','source_url','language','domain','group_key','original','simplified','provenance','generation_method','status','human_score','annotator_id','adjudicated_score','validation'];
 with csvpath.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows([{**x,'validation':json.dumps(x['validation'],ensure_ascii=False)} for x in out])
 provider=resolve_provider()
 report={'source_rows_eligible':len(rows),'eligible_by_language':counts,'generated_candidates':len(out),'generated_by_language':{k:sum(x['language']==k for x in out) for k in ('English','Hindi')},'flagged_candidates':sum(x['status']=='candidate_flagged' for x in out),'rejected_or_generation_failures':len(rejected),'human_ratings_created':0,'db_imported':0,'target_per_language':150,'candidate_rows':a.out,'candidate_csv':str(csvpath),'model_endpoint_configured':bool(provider['base_url'] and provider['model'] and (provider['provider']!='groq' or provider['api_key'])),'provider':provider['provider'],'model':provider['model'] or None,'rejections':rejected,'limitations':['No source rows are accepted unless each carries source URL/name and reviewed_approved license status.','Invariant checks are heuristic flags, not proof of semantic preservation.','Human review is required; no model score is emitted.']}
 Path(a.report).parent.mkdir(parents=True,exist_ok=True);Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
 reportcsv=Path(a.report).with_suffix('.csv')
 with reportcsv.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['source_url','language','status','invariant_changes','requires_human_review','reason']);w.writeheader()
  for x in out:w.writerow({'source_url':x['source_url'],'language':x['language'],'status':x['status'],'invariant_changes':';'.join(x['validation']['invariant_changes']),'requires_human_review':True,'reason':''})
  for x in rejected:w.writerow({'source_url':x['source_url'],'status':'rejected','reason':x['reason']})
 report['validation_csv']=str(reportcsv);Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
