"""Extract same-language clauses from locally reviewed official PDFs (no network fetch)."""
import argparse,hashlib,json,re
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--pdf',required=True);p.add_argument('--source-name',required=True);p.add_argument('--source-url',required=True);p.add_argument('--domain',default='constitutional law');p.add_argument('--language',choices=['English','Hindi','auto'],default='auto');p.add_argument('--license-status',default='pending');p.add_argument('--out',default='data/candidates/source_clauses.jsonl');a=p.parse_args()
 try:import fitz
 except ImportError as e:raise SystemExit('Install backend dependency pymupdf') from e
 path=Path(a.pdf);raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest();doc=fitz.open(stream=raw,filetype='pdf');rows=[]
 for page_no,page in enumerate(doc,1):
  for block in page.get_text('blocks'):
   text=block[4].strip()
   if len(text)<45:continue
   devanagari=bool(re.search(r'[\u0900-\u097f]',text));latin=bool(re.search(r'[A-Za-z]',text))
   if a.language=='auto':
    if devanagari and latin:continue
    lang='Hindi' if devanagari else 'English' if latin else None
   else:lang=a.language
   if not lang:continue
   if lang=='Hindi' and not devanagari:continue
   if lang=='English' and not latin:continue
   text=re.sub(r'\s+',' ',text)
   rows.append({'source_name':a.source_name,'source_url':a.source_url,'license_status':a.license_status,'language':lang,'domain':a.domain,'group_key':f'{path.stem}:page-{page_no}:block-{int(block[5]) if len(block)>5 else len(rows)}','source_sha256':sha,'source_page':page_no,'original':text,'source_text_exactness':'PDF text extraction; visually verify against source before use'})
 out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf8')
 print(json.dumps({'pdf':str(path),'sha256':sha,'clauses_extracted':len(rows),'languages':{x:sum(r['language']==x for r in rows) for x in ('English','Hindi')},'status':'source-derived clauses; visual/source review required'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
