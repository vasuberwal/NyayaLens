"""Run the five assignment experiment workflows with explicit pending states."""
import argparse,json,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from .data import read_gold
from .experiments import run as run_fixtures

def main():
 p=argparse.ArgumentParser();p.add_argument('--experiment',choices=['baselines','language','domain','sanity','qualitative','all'],required=True);p.add_argument('--gold');p.add_argument('--train');p.add_argument('--test');p.add_argument('--split-manifest');p.add_argument('--checkpoint');p.add_argument('--test-domain');p.add_argument('--include-transformers',action='store_true');p.add_argument('--run-id');p.add_argument('--out',default='reports');a=p.parse_args()
 out=Path(a.out);out.mkdir(parents=True,exist_ok=True);status={'experiment':a.experiment,'status':'executed','results':{},'metrics_claimed':False}
 def evaluate(test,train,outfile,checkpoint=None):
  cmd=[sys.executable,'-m','ml.evaluate_run','--test',str(test),'--train',str(train),'--out',str(outfile)]
  if checkpoint:cmd+=['--checkpoint',str(checkpoint)]
  if a.include_transformers:cmd+=['--include-transformers']
  subprocess.run(cmd,check=True);return json.loads(Path(outfile).read_text(encoding='utf8'))
 if a.experiment in {'sanity','qualitative','all'}:
  sanity=run_fixtures('data/fixtures/challenge_cases.jsonl',out)
  # Independent identity/unrelated sanity fixtures are separate from annotations.
  cases=[json.loads(x) for x in Path('data/fixtures/sanity_cases.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
  from backend.app.analyzer import analyze
  predictions=[]
  for c in cases:
   r=analyze(c['original'],c['simplified'],c['language']);predictions.append({**c,'heuristic_score':r['score'],'heuristic_risks':r['risks'],'fixture_type':'sanity_fixture_not_gold'})
  (out/'sanity_cases.json').write_text(json.dumps({'fixture_type':'sanity_fixture_not_gold','cases':predictions},ensure_ascii=False,indent=2),encoding='utf8')
  status['results']['sanity']={**sanity,'unrelated_fixture_count':sum(x['kind'] in ('unrelated','hard_unrelated') for x in cases),'fixture_only':True}
 if a.experiment in {'qualitative','all'}:
  status['results']['qualitative']={'cases':15,'output':str(out/'qualitative_challenges.json'),'status':'fixture detector analysis; not human-gold error rate'}
 if a.experiment in {'baselines','language','all'}:
  if not a.gold or not a.split_manifest:
   status['results']['baseline_comparison']={'status':'pending','reason':'requires adjudicated gold and a locked grouped split','commands':['python -m ml.make_splits --gold data/exports/gold.jsonl --out data/splits/locked_v1.json','python -m ml.train --gold data/exports/gold.jsonl --split-manifest data/splits/locked_v1.json --out models/xlmr-locked','python -m ml.run_experiment --experiment baselines --gold data/exports/gold.jsonl --split-manifest data/splits/locked_v1.json --checkpoint models/xlmr-locked']}
  else:
   gold=read_gold(a.gold);manifest=json.loads(Path(a.split_manifest).read_text());lookup={x['pair_id']:x for x in gold}
   for key in ('train','test'):
    if any(i not in lookup for i in manifest['ids'][key]):raise SystemExit('Split manifest refers to pair IDs not present in gold file')
   test=Path(a.split_manifest).with_name(Path(a.split_manifest).stem+'.test.jsonl');train=Path(a.split_manifest).with_name(Path(a.split_manifest).stem+'.train.jsonl')
   if not test.exists() or not train.exists():raise SystemExit('Split row files missing; generate with ml.make_splits')
   if a.experiment in {'baselines','all'}:
    report=evaluate(test,train,out/'baseline_comparison.json',a.checkpoint);status['results']['baseline_comparison']=report;status['metrics_claimed']=True
   if a.experiment in {'language','all'}:
    report=evaluate(test,train,out/'language_comparison.json',a.checkpoint);status['results']['english_vs_hindi']=report.get('subgroups',{}).get('language',{});status['results']['language_source_test_ids_hash']=report.get('test_ids_sha256');status['metrics_claimed']=True
 if a.experiment in {'domain','all'}:
  if not (a.gold and a.test_domain and a.split_manifest and a.checkpoint):
   status['results']['domain_generalization']={'status':'pending','reason':'requires a domain-held-out split and checkpoint trained only on the other domain','commands':['python -m ml.make_splits --gold data/exports/gold.jsonl --test-domain consumer --out data/splits/consumer_holdout.json','python -m ml.train --gold data/exports/gold.jsonl --split-manifest data/splits/consumer_holdout.json --out models/contracts_to_consumer','python -m ml.evaluate_run --test data/splits/consumer_holdout.test.jsonl --train data/splits/consumer_holdout.train.jsonl --checkpoint models/contracts_to_consumer --out reports/domain_generalization.json']}
  else:
   manifest=json.loads(Path(a.split_manifest).read_text())
   if manifest.get('test_domain')!=a.test_domain:raise SystemExit('Held-out domain does not match split manifest')
   cfg=json.loads((Path(a.checkpoint)/'run.json').read_text())
   if cfg.get('split_test_domain')!=a.test_domain:raise SystemExit('Checkpoint was not trained using this held-out-domain split')
   test=Path(a.split_manifest).with_name(Path(a.split_manifest).stem+'.test.jsonl');train=Path(a.split_manifest).with_name(Path(a.split_manifest).stem+'.train.jsonl')
   report=evaluate(test,train,out/'domain_generalization.json',a.checkpoint);status['results']['domain_generalization']=report;status['metrics_claimed']=True
 result_path=out/f'{a.experiment}_status.json';result_path.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
 if a.run_id:
  try:
   from backend.app.db import SessionLocal
   from backend.app.models import ExperimentRun
   with SessionLocal() as db:
    run=db.get(ExperimentRun,a.run_id)
    if not run:raise SystemExit('Experiment run ID does not exist in configured database')
    if run.name!=a.experiment:raise SystemExit('API experiment run name and CLI experiment name do not match')
    run.metrics=status;run.status='partial' if any(v.get('status')=='pending' for v in status['results'].values() if isinstance(v,dict)) else 'completed';run.finished_at=datetime.now(timezone.utc);db.commit()
  except ImportError as e:raise SystemExit(f'Database update requires backend dependencies: {e}')
 print(json.dumps(status,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
