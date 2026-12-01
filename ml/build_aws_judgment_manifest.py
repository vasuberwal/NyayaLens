#!/usr/bin/env python3
"""Build a deterministic 150-English/150-Hindi source-document manifest from AWS indexes.

This creates source URLs only. It does not download PDFs or create clauses.
"""
from __future__ import annotations
import argparse, json, re, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
REGISTRY = "https://registry.opendata.aws/indian-supreme-court-judgments/"
REPO = "https://github.com/vanga/indian-supreme-court-judgments"


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--metadata-index', default='data/acquisition/raw/aws_s3/metadata/metadata.index.json')
    p.add_argument('--english-index', default='data/acquisition/raw/aws_s3/metadata/english.index.json')
    p.add_argument('--regional-index', default='data/acquisition/raw/aws_s3/metadata/regional.index.json')
    p.add_argument('--metadata-tar', default='data/acquisition/raw/aws_s3/metadata/metadata.tar')
    p.add_argument('--limit', type=int, default=150)
    p.add_argument('--out', default='data/provenance/aws_supreme_court_2023_150_en_150_hi.jsonl')
    a = p.parse_args()
    read = lambda x: json.loads((ROOT / x).read_text(encoding='utf-8'))
    ei, ri = read(a.english_index), read(a.regional_index)
    en = {n for part in ei['parts'] for n in part['files']}
    regional = {n for part in ri['parts'] for n in part['files']}
    hin = sorted(n for n in regional if n.endswith('_HIN.pdf'))
    metadata = {}
    with tarfile.open(ROOT / a.metadata_tar) as tf:
        for m in tf.getmembers():
            if m.isfile() and m.name.endswith('.json'):
                name = Path(m.name).name
                metadata[name] = json.load(tf.extractfile(m))
    selected = []
    for hfile in hin:
        rootname = hfile.removesuffix('_HIN.pdf')
        efile = rootname + '_EN.pdf'
        mname = rootname + '.json'
        meta = metadata.get(mname)
        if efile not in en or not meta or not re.search(r"value=['\"]HIN['\"]", meta.get('raw_html', '')):
            continue
        selected.append((rootname, efile, hfile, meta))
        if len(selected) == a.limit:
            break
    if len(selected) != a.limit:
        raise SystemExit(f"Need {a.limit} matched Hindi/English source judgments; found {len(selected)}")
    records = []
    for case_id, ename, hname, meta in selected:
        title_match = re.search(r'aria-label="\s*([^\"]+?)\s+pdf"', meta.get('raw_html', ''), re.I)
        title = title_match.group(1).strip() if title_match else case_id
        citation = meta.get('nc_display') or case_id
        for language, filename, subdir, role in (
            ('English', ename, 'english', 'English judgment text'),
            ('Hindi', hname, 'regional', 'Official Hindi regional-language translation; not Hindi-authored'),
        ):
            pdf_url = f"{BASE}/data/pdf/year=2023/{subdir}/{filename}"
            records.append({
                'document_id': f'{case_id}_{"EN" if language == "English" else "HIN"}',
                'record_group_id': case_id,
                'source_name': 'Indian Supreme Court Judgments (AWS Open Data Registry)',
                'source_url': pdf_url,
                'download_url': pdf_url,
                'source_metadata_url': f'{BASE}/metadata/json/year=2023/{case_id}.json',
                'source_file': f'data/acquisition/raw/aws_s3/target_2023/{filename}',
                'language': language,
                'document_title': title,
                'citation': citation,
                'citation_year': '2023',
                'case_id': case_id,
                'source_language_status': role,
                'translation_of': case_id if language == 'Hindi' else None,
                'license': 'CC BY 4.0 at corpus level per AWS Open Data Registry and corpus repository; attribution required',
                'license_status': 'reviewed_approved',
                'license_evidence_url': REGISTRY,
                'attribution': f'Indian Supreme Court Judgments, accessed 2026-11-30; source corpus from e-Courts; CC BY 4.0. Cite {REGISTRY} and {REPO}; disclose any adaptation.',
                'source_notice': 'Hindi regional translation for general information only; not legally authoritative for compliance/enforcement; cross-check with English.' if language == 'Hindi' else None,
                'human_score': None,
                'annotator_id': None,
            })
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in records), encoding='utf-8')
    counts = {lang: sum(r['language'] == lang for r in records) for lang in ('English', 'Hindi')}
    print(json.dumps({'source_documents_manifested': len(records), 'judgment_groups': len(selected), 'by_language': counts,
                      'documents_downloaded_by_this_script': 0, 'clauses_extracted_by_this_script': 0,
                      'manifest': str(out)}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
