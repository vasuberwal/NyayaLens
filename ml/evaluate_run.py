"""Evaluate baseline/model predictions on an immutable ID list and report standard metrics."""
import argparse,json
from pathlib import Path
from .data import read_gold,metrics
from .baselines import MODELS,batch_similarity

def main():
 p=argparse.ArgumentParser();p.add_argument('--test',required=True);p.add_argument('--train',required=True,help='Training rows used to fit TF-IDF vocabulary');p.add_argument('--out',default='reports/evaluation.json');p.add_argument('--checkpoint');p.add_argument('--include-transformers',action='store_true');a=p.parse_args()
 test=read_gold(a.test);train=read_gold(a.train) if a.train else test
 if set(x['pair_id'] for x in test)&set(x['pair_id'] for x in train):raise SystemExit('Training/test pair ID leakage detected')
 if set(x['group_key'] for x in test)&set(x['group_key'] for x in train):raise SystemExit('Training/test source group leakage detected')
 expected_ids=json.loads(Path(a.out+'.ids.json').read_text()) if Path(a.out+'.ids.json').exists() else None
 ids=[x['pair_id'] for x in test]
 if expected_ids and ids!=expected_ids:raise SystemExit('Locked test pair ID manifest mismatch')
 try:
  from sklearn.feature_extraction.text import TfidfVectorizer
  from sklearn.metrics.pairwise import cosine_similarity
 except ImportError as e:raise SystemExit('Install backend[ml] for TF-IDF baseline') from e
 vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,max_features=100000)
 vectorizer.fit([x['original'] for x in train]+[x['simplified'] for x in train])
 names={"tfidf":[]};truth=[float(x['gold_score']) for x in test]
 for x in test:
  v=vectorizer.transform([x['original'],x['simplified']]);cos=float(cosine_similarity(v[0],v[1])[0,0]);names['tfidf'].append(1+9*cos)
 if a.include_transformers:
  for key,model in MODELS.items():
   names[key]=batch_similarity(model,[x['original'] for x in test],[x['simplified'] for x in test])
 if a.checkpoint:
  try:
   import torch
   from transformers import AutoTokenizer
   from .model import build_model
   cp=Path(a.checkpoint);cfg=json.loads((cp/'run.json').read_text());split_ids=cfg.get('split_ids',{})
   if set(split_ids.get('test',[]))!=set(ids):raise SystemExit('Checkpoint locked test IDs do not match evaluation test file')
   if set(split_ids.get('train',[]))!=set(x['pair_id'] for x in train):raise SystemExit('Checkpoint training IDs do not match training file')
   if set(split_ids.get('train',[]))&set(ids):raise SystemExit('Training/test pair leakage detected for checkpoint')
   net=build_model(str(cp/'encoder'));net.load_state_dict(torch.load(cp/'regression.pt',map_location='cpu',weights_only=True));net.eval();tok=AutoTokenizer.from_pretrained(cp/'tokenizer');pred=[]
   with torch.no_grad():
    for x in test:
     enc=tok(x['original'],x['simplified'],truncation=True,max_length=256,return_tensors='pt');pred.append(float(net(**enc).item()))
   names['xlmr']=pred
  except Exception as e:raise SystemExit(f'Could not load checkpoint: {e}')
 slices={}
 for key,field in [('language','language'),('domain','domain')]:
  slices[key]={}
  for value in sorted({x[field] for x in test}):
   indices=[i for i,x in enumerate(test) if x[field]==value]
   slices[key][value]={"n":len(indices),"models":{m:metrics([truth[i] for i in indices],[pred[i] for i in indices]) for m,pred in names.items()}}
 result={"test_n":len(test),"test_ids_sha256":__import__('hashlib').sha256('\n'.join(ids).encode()).hexdigest(),"models":{k:metrics(truth,v) for k,v in names.items()},"subgroups":slices,"comparison_complete":set(['tfidf','labse','mpnet','xlmr']).issubset(names),"not_run_models":sorted(set(['labse','mpnet','xlmr'])-set(names)),"metrics_source":"human adjudicated gold only","status":"executed"}
 out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf8');Path(a.out+'.ids.json').write_text(json.dumps(ids,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
