#!/usr/bin/env python3
"""Local-only, single-record reviewer UI for the NyayaLens verification CSV."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data/verification/human_verification_template.csv"
ALLOWED = {"PASS", "FAIL", "NEEDS HUMAN REVIEW"}
LOCK = threading.RLock()

PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>NyayaLens · Human Verification</title>
<style>
:root{--navy:#14243a;--blue:#1f5f94;--ink:#1c2a3a;--muted:#617184;--line:#dce4ec;--bg:#f3f6f9;--white:#fff;--green:#13795b;--red:#b42318;--amber:#a35a00}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}.top{background:var(--navy);color:white;padding:18px clamp(18px,4vw,54px);display:flex;align-items:center;justify-content:space-between}.brand{font-size:19px;font-weight:750}.brand small{display:block;font-size:11px;letter-spacing:.12em;color:#b8c8dc}.wrap{max-width:1180px;margin:26px auto;padding:0 18px}.stats{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:18px}.stat,.panel{background:var(--white);border:1px solid var(--line);border-radius:12px;box-shadow:0 3px 15px #18314a0a}.stat{padding:13px 17px;min-width:160px}.stat b{display:block;font-size:23px;color:var(--navy)}.stat span{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.panel{padding:20px;margin-bottom:16px}.rowhead{display:flex;justify-content:space-between;gap:14px;align-items:center;flex-wrap:wrap}.tag{background:#e8f0f7;color:var(--blue);border-radius:999px;padding:5px 10px;font-weight:650;font-size:12px}.source{margin-top:10px;color:var(--muted);font-size:13px}.source a{color:var(--blue);overflow-wrap:anywhere}.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:18px}.clause{border:1px solid var(--line);border-radius:10px;overflow:hidden}.clause h3{font-size:12px;margin:0;background:#f7f9fb;padding:10px 13px;letter-spacing:.07em}.text{white-space:pre-wrap;overflow-wrap:anywhere;min-height:185px;max-height:360px;overflow:auto;padding:14px;font-family:Georgia,"Noto Serif Devanagari",serif;font-size:16px}.missing{color:var(--amber);font-weight:750}.comment{width:100%;min-height:82px;border:1px solid var(--line);border-radius:8px;padding:11px;font:inherit;resize:vertical}.input{border:1px solid var(--line);border-radius:8px;padding:9px 11px;font:inherit}.btn{border:1px solid var(--line);background:white;color:var(--ink);padding:9px 14px;border-radius:8px;cursor:pointer;font-weight:650}.btn:hover{filter:brightness(.97)}.btn:disabled{opacity:.48;cursor:not-allowed}.btn.primary{background:var(--blue);border-color:var(--blue);color:white}.btn.pass{background:var(--green);color:white;border-color:var(--green)}.btn.fail{background:var(--red);color:white;border-color:var(--red)}.btn.review{background:#fff7e8;color:#784500;border-color:#efcf9e}.controls{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin-top:14px}.message{min-height:24px;margin-top:10px;color:var(--muted)}.banner{padding:11px 14px;border-radius:9px;background:#fff6df;color:#704800;margin-bottom:14px}.decision{font-size:13px;font-weight:700}.automated{border:1px solid #d5e2ed;background:#f5f9fc;border-radius:10px;padding:14px;margin-top:14px}.automated h3{margin:0 0 8px;font-size:14px}.automated p{margin:6px 0}.automated ul{margin:8px 0;padding-left:20px}.automated .pill{display:inline-block;border-radius:999px;padding:3px 9px;background:#e8f0f7;color:var(--blue);font-size:12px;font-weight:700}.progress{height:7px;background:#e6ebf0;border-radius:8px;overflow:hidden;margin-top:7px}.progress i{display:block;height:100%;background:#2a79ad}#filter{margin-left:auto} @media(max-width:760px){.grid{grid-template-columns:1fr}.text{min-height:135px}.wrap{margin:14px auto}.top{padding:15px 18px}}
</style></head><body><header class="top"><div class="brand">NyayaLens <small>HUMAN SOURCE & MEANING VERIFICATION</small></div><div id="reviewerBadge">LOCAL CSV WORKFLOW</div></header><main class="wrap">
<div class="banner"><b>Human decisions only.</b> No row is approved automatically. Candidate-missing records remain PENDING; automated suggestions are separate and never count as human review. Source-boundary priority records appear first. Keep the CSV closed in spreadsheet software while saving reviews.</div>
<section class="stats"><div class="stat"><b id="total">—</b><span>Total records</span></div><div class="stat"><b id="missingCount">—</b><span>Candidate not generated</span></div><div class="stat"><b id="awaiting">—</b><span>Candidate awaiting review</span></div><div class="stat"><b id="reviewed">—</b><span>Human reviewed</span></div><div class="stat"><b id="decisions">—</b><span>PASS · FAIL · Needs review</span></div><div class="stat"><b id="legacy">—</b><span>Retained entries not counted as verification</span></div></section>
<section class="panel"><div class="rowhead"><div><strong id="counter">Loading records…</strong><div class="progress"><i id="bar" style="width:0%"></i></div></div><div class="toolbar"><select class="input" id="language"><option value="">All languages</option><option>English</option><option>Hindi</option></select><select class="input" id="queue"><option value="awaiting" selected>Candidate available, awaiting review</option><option value="missing">Candidate Not Generated — Meaning Preservation Not Assessed</option><option value="reviewed">Human reviewed</option><option value="all">All records</option></select><button class="btn" id="prev">← Previous</button><button class="btn" id="next">Next →</button></div></div>
<div class="rowhead" style="margin-top:18px"><h2 id="recordTitle" style="font-size:18px;margin:0">—</h2><span class="tag" id="recordLanguage">—</span></div><div class="source" id="source"></div>
<div class="grid"><article class="clause"><h3>ORIGINAL CLAUSE · IMMUTABLE</h3><div class="text" id="original"></div><div class="source" style="padding:0 13px 12px">SHA-256: <code id="hash"></code></div></article><article class="clause"><h3>SIMPLIFIED CANDIDATE</h3><div class="text" id="candidate"></div></article></div>
<div class="source" id="machineStatus" style="margin-top:12px"></div><section class="automated" id="automatedReview"><h3>Automated pre-review suggestion · not a human decision</h3><span class="pill" id="autoDecision">—</span> <span class="pill" id="autoPriority">—</span><p id="autoExplanation"></p><p class="source" id="autoMethod"></p><ul id="autoChecks"></ul></section><div style="margin-top:15px"><label for="reviewer"><b>Reviewer ID</b></label> <input class="input" id="reviewer" placeholder="Your reviewer ID" maxlength="100" required></div><div style="margin-top:12px"><label for="comments"><b>Reviewer comments</b> <span class="source">(required for FAIL or NEEDS HUMAN REVIEW)</span></label><textarea class="comment" id="comments" maxlength="5000" placeholder="Record source/extraction or meaning-preservation evidence…"></textarea></div>
<div class="controls"><button class="btn pass" id="pass">PASS</button><button class="btn fail" id="fail">FAIL</button><button class="btn review" id="needsReview">NEEDS HUMAN REVIEW</button><span class="source" id="savedDecision"></span></div><div class="message" id="message" role="status"></div></section>
<p class="source">The tool records your explicit decision, reviewer ID, comment and UTC timestamp to the CSV. It does not validate legal correctness. Source text and hashes are checked before every save.</p></main>
<script>
let rows=[],index=0,reviewer=localStorage.getItem('nyaya-reviewer')||'';const $=x=>document.getElementById(x);$('reviewer').value=reviewer;
function hasCandidate(r){let s=(r.simplified_candidate||'').trim();return !!s&&s.toUpperCase()!=='NOT_GENERATED'}
function reviewedCandidate(r){return hasCandidate(r)&&['PASS','FAIL','NEEDS HUMAN REVIEW'].includes((r.reviewer_decision||'').trim())&&['HUMAN_VERIFIED','HUMAN_FAILED','NEEDS HUMAN REVIEW'].includes((r.human_verification_status||'').trim())&&!!(r.reviewer_id||'').trim()&&!!(r.verification_timestamp||'').trim()}
function showAutomatedSuggestion(r,missing){let d=r.automated_suggested_decision||(missing?'CANDIDATE NOT GENERATED':'NEEDS HUMAN REVIEW');$('autoDecision').textContent=d;$('autoPriority').textContent=r.automated_review_priority||'UNASSESSED';$('autoExplanation').textContent=r.automated_suggestion_explanation||'Automated suggestion has not been run. No human decision is implied.';$('autoMethod').textContent=r.automated_review_method||'No model inference is configured.';let checks={};try{checks=JSON.parse(r.automated_checks_json||'{}')}catch(e){}let entries=[];if(!hasCandidate(r)){entries=[['Meaning preservation','NOT ASSESSED — candidate missing'],['Obligations, permissions and prohibitions','NOT ASSESSED'],['Exceptions and conditions','NOT ASSESSED'],['Dates and amounts','NOT ASSESSED'],['Parties and entities','NOT ASSESSED'],['Missing or added information','NOT ASSESSED'],['Language preservation','NOT ASSESSED']]}else{entries.push(['Meaning preservation',checks.meaning_preservation||'NOT VALIDATED']);for(let [key,value] of Object.entries(checks.invariants||{}))entries.push([key.replaceAll('_',' '),value.status||'NOT ASSESSED']);for(let key of ['dates_amounts_numbers','sections_citations','parties_entities'])if(checks[key])entries.push([key.replaceAll('_',' '),checks[key].status||'NOT ASSESSED']);if(checks.language)entries.push(['language',checks.language.status||'NOT ASSESSED']);if(checks.lexical_change)entries.push(['missing/added information',checks.lexical_change.status||'SURFACE DIFFERENCE ONLY'])} $('autoChecks').innerHTML=entries.map(([k,v])=>`<li><b>${esc(k)}:</b> ${esc(v)}</li>`).join('')}
function counts(){let missing=rows.filter(x=>!hasCandidate(x)).length,reviewed=rows.filter(reviewedCandidate).length,awaiting=rows.length-missing-reviewed,legacy=rows.filter(x=>!reviewedCandidate(x)&&(x.reviewer_decision||'').trim()).length,decisions=rows.filter(reviewedCandidate);$('total').textContent=rows.length;$('missingCount').textContent=missing;$('awaiting').textContent=awaiting;$('reviewed').textContent=reviewed;$('legacy').textContent=legacy;$('decisions').textContent=`${decisions.filter(x=>x.reviewer_decision==='PASS').length} · ${decisions.filter(x=>x.reviewer_decision==='FAIL').length} · ${decisions.filter(x=>x.reviewer_decision==='NEEDS HUMAN REVIEW').length}`;$('bar').style.width=(rows.length?reviewed/rows.length*100:0)+'%'}
function filtered(){let l=$('language').value,q=$('queue').value;return rows.map((r,i)=>({r,i})).filter(x=>{let c=hasCandidate(x.r),d=reviewedCandidate(x.r);return(!l||x.r.language===l)&&(q==='all'||(q==='missing'?!c:q==='reviewed'?d:c&&!d))}).sort((a,b)=>{let pa=a.r.automated_review_priority||'',pb=b.r.automated_review_priority||'';return (pa.startsWith('HIGH')?0:1)-(pb.startsWith('HIGH')?0:1)})}
function render(){counts();let list=filtered();if(!list.length){let q=$('queue').value;$('counter').textContent=q==='awaiting'?'No candidate-available records are awaiting review.':'No records in this filter.';$('recordTitle').textContent=q==='awaiting'?'Review queue is clear':'No records';$('original').textContent='';$('candidate').textContent='';$('source').textContent='';$('machineStatus').textContent=q==='awaiting'?'All current records are pending because simplified candidates have not been generated. Missing candidates are excluded from this queue.':'';$('automatedReview').hidden=true;$('pass').disabled=true;$('fail').disabled=true;$('needsReview').disabled=true;$('prev').disabled=true;$('next').disabled=true;return}if(!list.some(x=>x.i===index))index=list[0].i;let pos=list.findIndex(x=>x.i===index),r=rows[index],missing=!hasCandidate(r),candidateReviewed=reviewedCandidate(r);$('counter').textContent=`Record ${pos+1} of ${list.length} in this view · ${r.record_id}`;$('recordTitle').textContent=`${r.document_title||'Legal source'} · ${r.section_number||'paragraph n/a'}`;$('recordLanguage').textContent=r.language;$('source').innerHTML=`Source: ${esc(r.source_name)} · page ${esc(r.source_page)} · <a href="${esc(r.source_url)}" target="_blank" rel="noopener">Open source document</a>${r.translation_of?` · translated from ${esc(r.translation_of)}`:''}`;$('original').textContent=r.original_clause||'';$('hash').textContent=r.original_sha256||'';$('candidate').innerHTML=missing?'<span class="missing">Candidate Not Generated — Meaning Preservation Not Assessed</span><br><br>This record remains PENDING; no human meaning-preservation decision can be made without a candidate.':esc(r.simplified_candidate);$('automatedReview').hidden=false;showAutomatedSuggestion(r,missing);let category=missing?'Candidate Not Generated — Meaning Preservation Not Assessed':candidateReviewed?'HUMAN REVIEWED':'CANDIDATE AVAILABLE · AWAITING HUMAN REVIEW';$('machineStatus').textContent=`Queue category: ${category} · Machine candidate: ${r.machine_candidate_status||'UNKNOWN'} · Human status: ${r.human_verification_status||'PENDING'}${(!missing&&r.candidate_sync_note)?' · '+r.candidate_sync_note:r.verification_reason?' · '+r.verification_reason:''}${r.verification_timestamp?' · Recorded entry '+r.verification_timestamp:''}`;$('reviewer').value=reviewer;$('comments').value=r.reviewer_comments||'';$('savedDecision').textContent=r.reviewer_decision?`${candidateReviewed?'Human-reviewed':'Retained entry (not counted as verification)'}: ${r.reviewer_decision} · ${r.reviewer_id||'reviewer unavailable'}${r.verification_timestamp?' · '+r.verification_timestamp:''}${!candidateReviewed?' (row remains PENDING until this candidate is explicitly reviewed)':''}`:'Not reviewed';for(let b of [$('pass'),$('fail'),$('needsReview')])b.disabled=missing;$('prev').disabled=pos<=0;$('next').disabled=pos===list.length-1}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function load(){try{let r=await fetch('/api/records');if(!r.ok)throw Error(await r.text());rows=await r.json();render()}catch(e){$('message').textContent='Could not load CSV: '+e.message}}
async function decide(decision){let rid=$('reviewer').value.trim(),comment=$('comments').value.trim(),r=rows[index];if(!hasCandidate(r)){$('message').textContent='Review is blocked: Candidate Not Generated — Meaning Preservation Not Assessed.';return}if(!rid){$('message').textContent='Enter your reviewer ID before saving.';return}if(decision!=='PASS'&&!comment){$('message').textContent='Add a comment explaining this review decision.';return}for(let b of [$('pass'),$('fail'),$('needsReview')])b.disabled=true;$('message').textContent='Saving review…';try{let response=await fetch('/api/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({record_id:r.record_id,reviewer_id:rid,decision,comments:comment})});let data=await response.json();if(!response.ok)throw Error(data.error||'Save failed');reviewer=rid;localStorage.setItem('nyaya-reviewer',rid);rows[index]=data.record;$('message').textContent=`Saved ${decision} at ${data.record.verification_timestamp} UTC.`;counts();render()}catch(e){$('message').textContent='Not saved: '+e.message}finally{render()}}
function move(delta){let l=filtered(),pos=l.findIndex(x=>x.i===index);if(pos>=0&&l[pos+delta]){index=l[pos+delta].i;$('message').textContent='';render()}}
$('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);$('language').onchange=()=>{index=0;render()};$('queue').onchange=()=>{index=0;render()};$('pass').onclick=()=>decide('PASS');$('fail').onclick=()=>decide('FAIL');$('needsReview').onclick=()=>decide('NEEDS HUMAN REVIEW');load();
</script></body></html>'''


def read_records(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 300:
        raise ValueError(f"Expected 300 verification records; found {len(rows)}")
    ids = [row.get("record_id", "") for row in rows]
    if not all(ids) or len(ids) != len(set(ids)):
        raise ValueError("CSV contains missing or duplicate record IDs")
    return rows


def has_candidate(row: dict[str, str]) -> bool:
    candidate = (row.get("simplified_candidate") or "").strip()
    return bool(candidate) and candidate.upper() != "NOT_GENERATED"


def is_human_reviewed_candidate(row: dict[str, str]) -> bool:
    return (
        has_candidate(row)
        and (row.get("reviewer_decision") or "").strip() in ALLOWED
        and (row.get("human_verification_status") or "").strip() in {"HUMAN_VERIFIED", "HUMAN_FAILED", "NEEDS HUMAN REVIEW"}
        and bool((row.get("reviewer_id") or "").strip())
        and bool((row.get("verification_timestamp") or "").strip())
    )


def summarize_records(rows: list[dict[str, str]]) -> dict[str, int]:
    missing = sum(not has_candidate(row) for row in rows)
    reviewed = sum(is_human_reviewed_candidate(row) for row in rows)
    return {
        "total": len(rows),
        "candidate_not_generated": missing,
        "candidate_awaiting_human_review": len(rows) - missing - reviewed,
        "human_reviewed": reviewed,
        "retained_decisions_on_missing_candidates": sum(
            not has_candidate(row) and bool((row.get("reviewer_decision") or "").strip())
            for row in rows
        ),
        "pass": sum(is_human_reviewed_candidate(row) and row.get("reviewer_decision") == "PASS" for row in rows),
        "fail": sum(is_human_reviewed_candidate(row) and row.get("reviewer_decision") == "FAIL" for row in rows),
        "needs_human_review": sum(
            is_human_reviewed_candidate(row) and row.get("reviewer_decision") == "NEEDS HUMAN REVIEW"
            for row in rows
        ),
    }


def save_review(path: Path, record_id: str, reviewer_id: str, decision: str, comments: str) -> dict:
    if decision not in ALLOWED:
        raise ValueError("Invalid reviewer decision")
    if not reviewer_id.strip() or len(reviewer_id) > 100:
        raise ValueError("Reviewer ID is required (max 100 characters)")
    if len(comments) > 5000:
        raise ValueError("Comments exceed 5000 characters")
    if decision != "PASS" and not comments.strip():
        raise ValueError("Comments are required for FAIL and NEEDS HUMAN REVIEW")
    with LOCK:
        rows = read_records(path)
        row = next((item for item in rows if item["record_id"] == record_id), None)
        if row is None:
            raise ValueError("Record not found")
        original_hash = hashlib.sha256(row["original_clause"].encode("utf-8")).hexdigest()
        if original_hash != row.get("original_sha256"):
            raise ValueError("Original clause hash mismatch; refusing to save review")
        if not has_candidate(row):
            raise ValueError("Review is unavailable: simplified candidate not generated; record remains pending")
        row["reviewer_decision"] = decision
        row["reviewer_comments"] = comments.strip()
        row["reviewer_id"] = reviewer_id.strip()
        row["verification_timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row["human_verification_status"] = {"PASS": "HUMAN_VERIFIED", "FAIL": "HUMAN_FAILED", "NEEDS HUMAN REVIEW": "NEEDS HUMAN REVIEW"}[decision]
        row["verification_reason"] = ""
        # Explicitly confirm these immutable columns did not change before writing.
        if hashlib.sha256(row["original_clause"].encode("utf-8")).hexdigest() != row["original_sha256"]:
            raise ValueError("Immutable original text changed; refusing to save")
        fields = list(rows[0].keys())
        fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
                writer.writeheader()
                writer.writerows(rows)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        return row


class Handler(BaseHTTPRequestHandler):
    csv_path: Path

    def log_message(self, fmt, *args):
        print("[review-dashboard] " + fmt % args)

    def send_bytes(self, code: int, body: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urlparse(self.path).path
        if route == "/":
            self.send_bytes(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif route == "/api/records":
            try:
                body = json.dumps(read_records(self.csv_path), ensure_ascii=False).encode("utf-8")
                self.send_bytes(200, body, "application/json; charset=utf-8")
            except Exception as exc:
                self.send_bytes(500, json.dumps({"error": str(exc)}).encode(), "application/json")
        else:
            self.send_bytes(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self):
        if urlparse(self.path).path != "/api/review":
            self.send_bytes(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 12000:
                raise ValueError("Invalid request size")
            body = json.loads(self.rfile.read(length))
            row = save_review(self.csv_path, str(body.get("record_id", "")),
                              str(body.get("reviewer_id", "")), str(body.get("decision", "")),
                              str(body.get("comments", "")))
            self.send_bytes(200, json.dumps({"record": row}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_bytes(400, json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        except Exception as exc:
            self.send_bytes(500, json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        parser.error("Dashboard binds to localhost only")
    if not args.csv.is_file():
        parser.error(f"Verification CSV not found: {args.csv}")
    # Validate at startup before opening the local listener.
    read_records(args.csv)
    Handler.csv_path = args.csv.resolve()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Human verification dashboard: http://{args.host}:{args.port}")
    print(f"Review CSV: {Handler.csv_path}")
    server.serve_forever()


if __name__ == "__main__":
    main()
