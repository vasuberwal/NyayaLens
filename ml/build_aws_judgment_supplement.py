#!/usr/bin/env python3
"""Select a small real-source buffer to replace PDFs without extractable paragraphs."""
import json, re, tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE='https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com'
REG='https://registry.opendata.aws/indian-supreme-court-judgments/'
REPO='https://github.com/vanga/indian-supreme-court-judgments'
def main():
 base=[json.loads(x) for x in (ROOT/'data/provenance/aws_supreme_court_2023_150_en_150_hi.jsonl').read_text().splitlines()]
 existing={r['document_id'] for r in base}
 ei=json.loads((ROOT/'data/acquisition/raw/aws_s3/metadata/english.index.json').read_text())
 ri=json.loads((ROOT/'data/acquisition/raw/aws_s3/metadata/regional.index.json').read_text())
 en={n for p in ei['parts'] for n in p['files']}; regional={n for p in ri['parts'] for n in p['files']}
 with tarfile.open(ROOT/'data/acquisition/raw/aws_s3/metadata/metadata.tar') as tf:
  md={Path(m.name).name:json.load(tf.extractfile(m)) for m in tf.getmembers() if m.isfile() and m.name.endswith('.json')}
 add=[]; added_groups=set()
 for hf in sorted(n for n in regional if n.endswith('_HIN.pdf')):
  case=hf[:-len('_HIN.pdf')]; ef=case+'_EN.pdf'; m=md.get(case+'.json')
  if case in added_groups or ef not in en or not m or not re.search(r"value=['\"]HIN['\"]",m.get('raw_html','')): continue
  if case+'_HIN' in existing or case+'_EN' in existing: continue
  title=re.search(r'aria-label="\s*([^\"]+?)\s+pdf"',m.get('raw_html',''),re.I)
  title=title.group(1).strip() if title else case
  for lang,filename,sub,role in [('English',ef,'english','English judgment text'),('Hindi',hf,'regional','Official Hindi regional-language translation; not Hindi-authored')]:
   url=f'{BASE}/data/pdf/year=2023/{sub}/{filename}'
   add.append({'document_id':case+('_EN' if lang=='English' else '_HIN'),'record_group_id':case,'source_name':'Indian Supreme Court Judgments (AWS Open Data Registry)','source_url':url,'download_url':url,'source_metadata_url':f'{BASE}/metadata/json/year=2023/{case}.json','source_file':f'data/acquisition/raw/aws_s3/target_2023/{filename}','language':lang,'document_title':title,'citation':m.get('nc_display') or case,'citation_year':'2023','case_id':case,'source_language_status':role,'translation_of':case if lang=='Hindi' else None,'license':'CC BY 4.0 at corpus level per AWS Open Data Registry and corpus repository; attribution required','license_status':'reviewed_approved','license_evidence_url':REG,'attribution':f'Indian Supreme Court Judgments, accessed 2026-11-30; corpus from e-Courts; CC BY 4.0. Cite {REG} and {REPO}; disclose adaptation.','source_notice':'Hindi translation for general information only; no legal effect for compliance/enforcement; cross-check with English.' if lang=='Hindi' else None,'human_score':None,'annotator_id':None})
  added_groups.add(case)
  if len(added_groups)>=4: break
 paired_en={r['document_id'] for r in add if r['language']=='English'}
 for ef in sorted(en):
  case=ef[:-len('_EN.pdf')]
  if case+'_EN' in existing or case+'_EN' in paired_en: continue
  m=md.get(case+'.json')
  if not m: continue
  title=re.search(r'aria-label="\s*([^\"]+?)\s+pdf"',m.get('raw_html',''),re.I)
  title=title.group(1).strip() if title else case
  url=f'{BASE}/data/pdf/year=2023/english/{ef}'
  add.append({'document_id':case+'_EN','record_group_id':case,'source_name':'Indian Supreme Court Judgments (AWS Open Data Registry)','source_url':url,'download_url':url,'source_metadata_url':f'{BASE}/metadata/json/year=2023/{case}.json','source_file':f'data/acquisition/raw/aws_s3/target_2023/{ef}','language':'English','document_title':title,'citation':m.get('nc_display') or case,'citation_year':'2023','case_id':case,'source_language_status':'English judgment text','translation_of':None,'license':'CC BY 4.0 at corpus level per AWS Open Data Registry and corpus repository; attribution required','license_status':'reviewed_approved','license_evidence_url':REG,'attribution':f'Indian Supreme Court Judgments, accessed 2026-11-30; corpus from e-Courts; CC BY 4.0. Cite {REG} and {REPO}; disclose adaptation.','source_notice':None,'human_score':None,'annotator_id':None})
  paired_en.add(case+'_EN')
  if sum(r['language']=='English' for r in add)>=6: break
 assert len(added_groups)==4 and sum(r['language']=='English' for r in add)==6 and sum(r['language']=='Hindi' for r in add)==4
 out=ROOT/'data/provenance/aws_supreme_court_2023_source_supplement.jsonl'
 out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in add),encoding='utf-8')
 print(json.dumps({'supplement_docs':len(add),'English':sum(r['language']=='English' for r in add),'Hindi':sum(r['language']=='Hindi' for r in add),'manifest':str(out)},indent=2))
if __name__=='__main__':main()
