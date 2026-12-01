#!/usr/bin/env python3
"""Stage one complete, numbered paragraph per downloaded AWS judgment PDF.

Outputs remain source-only and NEEDS HUMAN REVIEW. This is not bulk verification.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, tarfile
from collections import Counter
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"

def sha(p: Path) -> str: return hashlib.sha256(p.read_bytes()).hexdigest()

def para_blocks(page_text: str, page_no: int):
    lines=page_text.splitlines()
    starts=[]
    for i,line in enumerate(lines):
        m=re.match(r"^\s*(\d{1,3})\.\s+\S",line)
        if m: starts.append((i,int(m.group(1))))
    for j,(start,num) in enumerate(starts):
        end=starts[j+1][0] if j+1<len(starts) else len(lines)
        text="\n".join(lines[start:end]).strip()
        if len(text)<70 or len(text)>3000: continue
        if not re.search(r"(?:[.!?।॥]|[.!?][\"'’”])\s*$",text): continue
        yield num,text,page_no

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--manifest',default='data/provenance/aws_supreme_court_2023_150_en_150_hi.jsonl')
    ap.add_argument('--download-report',default='reports/aws_2023_download_summary.jsonl')
    ap.add_argument('--out',default='data/acquisition/extracted/aws_supreme_court_2023_source_only.jsonl')
    args=ap.parse_args()
    rows=[json.loads(x) for x in (ROOT/args.manifest).read_text(encoding='utf-8').splitlines() if x.strip()]
    downloads={x['document_id']:x for x in (json.loads(s) for s in (ROOT/args.download_report).read_text(encoding='utf-8').splitlines() if s.strip())}
    tar_path=ROOT/'data/acquisition/raw/aws_s3/metadata/metadata.tar'
    with tarfile.open(tar_path) as tf:
        meta={Path(m.name).name:json.load(tf.extractfile(m)) for m in tf.getmembers() if m.isfile() and m.name.endswith('.json')}
    extracted=[]; excluded=[]; counts=Counter()
    for row in rows:
        dl=downloads.get(row['document_id'])
        path=ROOT/row['source_file']
        if not dl or dl.get('status')!='downloaded' or not path.is_file() or sha(path)!=dl.get('source_sha256'):
            excluded.append({'document_id':row['document_id'],'reason':'download_missing_or_hash_mismatch'}); continue
        m=meta.get(row['case_id']+'.json')
        if not m:
            excluded.append({'document_id':row['document_id'],'reason':'metadata_missing'}); continue
        try: doc=pymupdf.open(path)
        except Exception as e:
            excluded.append({'document_id':row['document_id'],'reason':'invalid_pdf:'+str(e)}); continue
        candidates=[]
        for i,page in enumerate(doc):
            if i<2: continue # skip cover, case details and headnotes
            for para_no,text,page_no in para_blocks(page.get_text('text'),i+1):
                if para_no>=8: candidates.append((para_no,text,page_no))
        if not candidates:
            excluded.append({'document_id':row['document_id'],'reason':'no_complete_numbered_body_paragraph_found'}); continue
        # Deterministically prefer a substantial but bounded paragraph near paragraph 12.
        candidates.sort(key=lambda x:(abs(x[0]-12), 0 if 120<=len(x[1])<=1200 else 1, abs(len(x[1])-500), x[2]))
        para_no,original,page_no=candidates[0]
        src_url=row['source_url']; is_hi=row['language']=='Hindi'
        rec={**row,'source_file':str(path.relative_to(ROOT)),'source_sha256':dl['source_sha256'],
             'record_id':f"{row['document_id']}-P{para_no}",'paragraph_number':str(para_no),'section_number':None,
             'source_page':page_no,'original':original,'original_sha256':hashlib.sha256(original.encode('utf-8')).hexdigest(),
             'metadata_url':row['source_metadata_url'],'nc_display':m.get('nc_display'),'citation_year':m.get('citation_year'),
             'source_language_status':'official Hindi translation; not Hindi-authored' if is_hi else 'English judgment text',
             'translation_of':row['case_id'] if is_hi else None,
             'source_notice':'Hindi translation for general information only; no legal effect for compliance/enforcement; check English original.' if is_hi else None,
             'extraction_method':'PyMuPDF embedded text layer; numbered paragraph kept with source line breaks; no paraphrase or OCR correction',
             'source_extract_status':'NEEDS HUMAN REVIEW','candidate_simplification':None,
             'simplified_provenance':None,'human_score':None,'annotator_id':None,'adjudication':None,
             'source_document_sha256':dl['source_sha256'],'license':row['license'],
             'attribution':row['attribution'],'license_evidence_url':row['license_evidence_url']}
        extracted.append(rec); counts[row['language']]+=1
    out=ROOT/args.out; out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in extracted),encoding='utf-8')
    ex=out.with_name(out.stem+'.excluded.jsonl'); ex.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in excluded),encoding='utf-8')
    fields=list(dict.fromkeys(k for x in extracted for k in x))
    with out.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(extracted)
    summary={'source_documents_in_manifest':len(rows),'downloaded_and_hash_verified':sum(x.get('status')=='downloaded' for x in downloads.values()),
             'source_paragraphs_extracted':len(extracted),'by_language':dict(counts),'excluded_documents':len(excluded),
             'complete_original_simplification_pairs':0,'human_ratings':0,'verification_run':False,'database_import':False,
             'jsonl':str(out),'csv':str(out.with_suffix('.csv')),'excluded_jsonl':str(ex),
             'note':'Each extracted paragraph is source-only and NEEDS HUMAN REVIEW; PDF text extraction is not visual source verification.'}
    report=ROOT/'reports/aws_2023_extraction_summary.json';report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
