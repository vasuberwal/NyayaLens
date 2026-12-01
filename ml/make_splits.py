import argparse,json
from pathlib import Path
from .data import read_gold,grouped_split,domain_split
def main():
 p=argparse.ArgumentParser();p.add_argument('--gold',required=True);p.add_argument('--out',default='data/splits/locked_v1.json');p.add_argument('--seed',type=int,default=42);p.add_argument('--test-domain');a=p.parse_args()
 rows=read_gold(a.gold);parts=domain_split(rows,a.test_domain,a.seed) if a.test_domain else grouped_split(rows,a.seed)
 out={'seed':parts['seed'],'data_sha256':parts['data_sha256'],'group_disjoint':parts['group_disjoint'],'test_domain':parts.get('test_domain'),'train_domains':parts.get('train_domains'),'ids':{k:[x['pair_id'] for x in parts[k]] for k in ('train','validation','test')},'groups':{k:sorted({x['group_key'] for x in parts[k]}) for k in ('train','validation','test')}}
 path=Path(a.out);path.parent.mkdir(parents=True,exist_ok=True)
 # Check every output before writing any artifact so a version cannot be partially replaced.
 paths={k:path.with_name(path.stem+f'.{k}.jsonl') for k in ('train','validation','test')}
 if path.exists() or any(paths[k].exists() for k in paths):raise SystemExit(f'Split artifact already exists; choose a new versioned output path: {path}')
 path.write_text(json.dumps(out,indent=2),encoding='utf8')
 for k in ('train','validation','test'):
  f=paths[k]
  f.write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in parts[k])+'\n',encoding='utf8')
 print(json.dumps({'counts':{k:len(parts[k]) for k in ('train','validation','test')},'groups':{k:len(out['groups'][k]) for k in out['groups']},'data_sha256':out['data_sha256']},indent=2))
if __name__=='__main__':main()
