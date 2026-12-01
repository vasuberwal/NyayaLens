"""Reproducible challenge sanity and qualitative outputs; fixtures are never gold."""
import argparse,csv,json
from pathlib import Path
from backend.app.analyzer import analyze

EXPECTED={'obligation_permission':{'obligation','permission'},'hallucination_amount':{'amount_number'},'contradiction_negation':{'prohibition'},'condition_omission':{'condition'},'exception_omission':{'exception'},'geographic_scope':{'scope'},'deadline_change':{'date_time'},'amount_change':{'amount_number'},'party_entity_change':{'entity'},'negation_omission':{'prohibition'},'cross_reference_omission':{'cross_reference'}}

def run(fixtures='data/fixtures/challenge_cases.jsonl',out='reports'):
 rows=[]
 for line in Path(fixtures).read_text(encoding='utf8').splitlines():
  x=json.loads(line); r=analyze(x['original'],x['simplified'],x['language']); expected=EXPECTED.get(x['expected_risk'],set()); detected=set(r['risks']); rows.append({**x,'score':r['score'],'predicted_risk':','.join(r['risks']),'decision':r['decision'],'evidence':r['evidence'],'fixture_type':'curated_challenge_not_gold','expected_risk_detected':bool(expected&detected),'expected_detector_categories':sorted(expected),'detected_categories':sorted(detected)})
 out=Path(out);out.mkdir(parents=True,exist_ok=True)
 (out/'qualitative_challenges.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
 fields=['id','language','domain','expected_risk','predicted_risk','score','decision','expected_risk_detected','fixture_type']
 with (out/'qualitative_challenges.csv').open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows([{k:x[k] for k in fields} for x in rows])
 identity=[analyze(x['original'],x['original'],x['language'])['score'] for x in rows]
 summary={'fixture_n':len(rows),'fixture_type':'curated_challenge_not_gold','expected_detector_hits':sum(x['expected_risk_detected'] for x in rows),'identity_check_n':len(identity),'identity_score_ge_9_9_pct':100*sum(v>=9.9 for v in identity)/len(identity) if identity else None,'research_metric':False,'note':'Curated expected tags are diagnostic fixture metadata, not annotator labels; challenge and identity fixtures are not human-gold evaluation.'}
 (out/'sanity_status.json').write_text(json.dumps(summary,indent=2),encoding='utf8');print(json.dumps(summary,indent=2))
 return summary
def main():
 p=argparse.ArgumentParser();p.add_argument('--fixtures',default='data/fixtures/challenge_cases.jsonl');p.add_argument('--out',default='reports');a=p.parse_args();run(a.fixtures,a.out)
if __name__=='__main__':main()
