#!/usr/bin/env python3
"""Select exactly 150 English and 150 Hindi source paragraphs after extraction.

Source text remains unverified and simplified/human fields stay blank.
"""
import argparse, csv, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',default='data/acquisition/extracted/aws_supreme_court_2023_source_only_all.jsonl')
    p.add_argument('--base-manifest',default='data/provenance/aws_supreme_court_2023_150_en_150_hi.jsonl')
    p.add_argument('--supplement-manifest',default='data/provenance/aws_supreme_court_2023_source_supplement.jsonl')
    p.add_argument('--out',default='data/acquisition/extracted/aws_supreme_court_2023_target_300_source_only.jsonl')
    a=p.parse_args()
    rows=[json.loads(x) for x in (ROOT/a.input).read_text(encoding='utf-8').splitlines() if x.strip()]
    base_ids={json.loads(x)['document_id'] for x in (ROOT/a.base_manifest).read_text(encoding='utf-8').splitlines() if x.strip()}
    supplement=[json.loads(x) for x in (ROOT/a.supplement_manifest).read_text(encoding='utf-8').splitlines() if x.strip()]
    candidates={r['document_id']:r for r in rows}
    selected=[r for r in rows if r['document_id'] in base_ids]
    counts={lang:sum(r['language']==lang for r in selected) for lang in ('English','Hindi')}
    if counts!={'English':146,'Hindi':148}:
        raise SystemExit(f'Expected 146/148 extractable base records, found {counts}; inspect report before selecting supplement.')
    groups=[]
    for x in supplement:
        if x['language']=='Hindi' and x['record_group_id'] not in groups:
            groups.append(x['record_group_id'])
    for group in groups[:2]:
        for x in (x for x in supplement if x['record_group_id']==group):
            if x['document_id'] not in candidates:
                raise SystemExit(f'Missing supplemental extraction {x["document_id"]}')
            selected.append(candidates[x['document_id']])
    standalone=[x for x in supplement if x['language']=='English' and x['record_group_id'] not in groups]
    for x in standalone[:2]:
        if x['document_id'] not in candidates:
            raise SystemExit(f'Missing supplemental extraction {x["document_id"]}')
        selected.append(candidates[x['document_id']])
    counts={lang:sum(r['language']==lang for r in selected) for lang in ('English','Hindi')}
    if len(selected)!=300 or counts!={'English':150,'Hindi':150}:
        raise SystemExit(f'Target selection mismatch: {len(selected)} rows, {counts}')
    for r in selected:
        source=ROOT/r['source_file']
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest()!=r['source_sha256']:
            raise SystemExit(f'Source hash mismatch for {r["record_id"]}')
        if r['source_extract_status']!='NEEDS HUMAN REVIEW':
            raise SystemExit(f'Unexpected extraction status for {r["record_id"]}')
        if r.get('candidate_simplification') is not None or r.get('human_score') is not None or r.get('annotator_id') is not None:
            raise SystemExit(f'Candidate/human fields must remain empty for {r["record_id"]}')
    out=ROOT/a.out;out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in selected),encoding='utf-8')
    fields=list(dict.fromkeys(k for r in selected for k in r))
    with out.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(selected)
    summary={'source_records_selected':len(selected),'by_language':counts,'all_source_paragraphs_need_human_review':True,
             'complete_pairs':0,'human_ratings':0,'database_import':False,'jsonl':str(out),'csv':str(out.with_suffix('.csv'))}
    (ROOT/'reports/aws_2023_target_source_selection.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
