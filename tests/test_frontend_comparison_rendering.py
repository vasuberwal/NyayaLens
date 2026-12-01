"""Smoke-test the actual comparison renderer with English/Hindi API payloads."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.app.analyzer import analyze


ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "backend/app/website/app.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is optional for the served frontend")
def test_comparison_cards_render_api_evidence_and_structured_errors():
    cases = [
        {
            "language": "English",
            "original": "The tenant shall pay the rent within 30 days unless the tenant disputes the invoice in good faith.",
            "simplified": "The tenant may pay the rent within 60 days.",
            "phrases": ["Obligation / permission", "shall", "may", "30 days", "60 days", "unless"],
        },
        {
            "language": "Hindi",
            "original": "किरायेदार को 30 दिनों के भीतर भुगतान करना होगा, सिवाय सद्भावपूर्वक विवाद की स्थिति में।",
            "simplified": "किरायेदार 60 दिनों के भीतर भुगतान कर सकता है।",
            "phrases": ["Obligation / permission", "करना होगा", "कर सकता है", "30 दिन", "60 दिन", "सिवाय"],
        },
    ]
    payload = [
        {**case, "result": analyze(case["original"], case["simplified"], case["language"])}
        for case in cases
    ]
    identical = "The consumer shall receive a refund within 30 days."
    payload.append({"result": analyze(identical, identical, "English")})
    script = r"""
const fs=require('fs'),vm=require('vm'),payload=JSON.parse(fs.readFileSync(0,'utf8'));
const root={innerHTML:''},document={querySelector:()=>root};
const source=fs.readFileSync(process.argv[1],'utf8');
const wanted=['const $=','function structuredText(','function apiErrorMessage(','function analysisItems(','function drawCompareResult('];
const lines=source.split(/\r?\n/).filter(line=>wanted.some(prefix=>line.startsWith(prefix)));
if(lines.length!==wanted.length)throw Error('Comparison rendering helpers missing from app.js');
const sandbox={document,root,payload,data:{result:null}};vm.createContext(sandbox);
vm.runInContext(lines.join('\n')+String.raw`
globalThis.renderComparison=(result)=>{data={result};drawCompareResult();return root.innerHTML};
globalThis.formatApiError=(payload)=>apiErrorMessage(payload,'Request failed.');`,sandbox);
for(const test of sandbox.payload.slice(0,2)){
 const html=sandbox.renderComparison(test.result);
 if(!html.includes('2.8')||!html.includes('Not Preserved')||!html.includes('FAIL'))throw Error('Preservation score/status not rendered');
 for(const phrase of test.phrases)if(!html.includes(phrase))throw Error('Missing rendered legal phrase: '+phrase);
 if(!html.includes('Simplified:</b> <span class="muted">No matching phrase detected.</span>'))throw Error('Removed exception is not shown as absent in the simplified text');
 if(html.includes('[object Object]')||html.includes('undefined')||html.includes('{"risk_tag"'))throw Error('Unfriendly object/raw JSON rendered');
}
const unchanged=sandbox.renderComparison(sandbox.payload[2].result);
if(!unchanged.includes('NOT SIMPLIFIED')||!unchanged.includes('NEEDS HUMAN REVIEW')||!unchanged.includes('Not assessed')||unchanged.includes('10.0'))throw Error('Identical text was shown as a scored or approved comparison');
const message=sandbox.formatApiError({detail:[
 {type:'missing',loc:['body','original'],msg:'Field required'},
 {type:'missing',loc:['body','simplified'],msg:'Field required'}
]});
if(!message.includes('original: Field required')||!message.includes('simplified: Field required')||message.includes('[object Object]'))throw Error('Structured API error details not readable');
console.log('English and Hindi result cards and structured API errors rendered cleanly');
"""
    run = subprocess.run(
        [shutil.which("node"), "-e", script, str(APP_JS)],
        input=json.dumps(payload, ensure_ascii=False), text=True, capture_output=True,
        cwd=ROOT, check=False,
    )
    assert run.returncode == 0, run.stderr or run.stdout
    assert "rendered cleanly" in run.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is optional for the served frontend")
def test_comparison_submit_handles_empty_fields_api_errors_and_valid_result():
    original = "The tenant shall pay the rent within 30 days unless the tenant disputes the invoice in good faith."
    simplified = "The tenant may pay the rent within 60 days."
    result = analyze(original, simplified, "English")
    lines = APP_JS.read_text(encoding="utf-8").splitlines()
    prefixes = [
        "const $=", "function structuredText(", "function apiErrorMessage(",
        "async function compare(", "function analysisItems(", "function drawCompareResult(",
    ]
    functions = [line for line in lines if any(line.startswith(prefix) for prefix in prefixes)]
    assert len(functions) == len(prefixes)
    script = r"""
const fs=require('fs'),vm=require('vm'),payload=JSON.parse(fs.readFileSync(0,'utf8'));
const ids=['#original','#simple','#language','#domain','#cmpmsg','#result'];
const elements=Object.fromEntries(ids.map(id=>[id,{value:'',textContent:'',innerHTML:''}]));
const document={querySelector:(selector)=>elements[selector]||{textContent:'',innerHTML:''}};
const sandbox={document,elements,data:{result:null},mode:'empty',apiCalls:0,payload};vm.createContext(sandbox);
vm.runInContext(payload.functions.join('\n')+String.raw`
globalThis.api=async()=>{apiCalls++;if(mode==='validation')throw Error(apiErrorMessage({detail:[
 {type:'missing',loc:['body','original'],msg:'Field required'},
 {type:'missing',loc:['body','simplified'],msg:'Field required'}
]},'Request failed.'));return payload.result};
globalThis.submit=async(nextMode,original,simplified)=>{mode=nextMode;apiCalls=0;elements['#original'].value=original;elements['#simple'].value=simplified;elements['#language'].value='English';elements['#domain'].value='contracts';elements['#cmpmsg'].innerHTML='';elements['#result'].innerHTML='';await compare();return {error:elements['#cmpmsg'].innerHTML,result:elements['#result'].innerHTML,calls:apiCalls}};`,sandbox);
(async()=>{
 const empty=await sandbox.submit('empty','','');
 if(empty.calls!==0||!empty.error.includes('original legal clause')||!empty.error.includes('simplified version'))throw Error('Empty form did not receive local field validation');
 const invalid=await sandbox.submit('validation','Original clause','Simplified clause');
 if(invalid.calls!==1||!invalid.error.includes('original: Field required')||!invalid.error.includes('simplified: Field required')||invalid.error.includes('[object Object]'))throw Error('API validation errors were not formatted by field');
 const valid=await sandbox.submit('valid',payload.original,payload.simplified);
 if(valid.calls!==1||!valid.result.includes('2.8')||!valid.result.includes('Not Preserved')||!valid.result.includes('shall')||!valid.result.includes('may')||!valid.result.includes('unless'))throw Error('Valid comparison result did not render');
 if(valid.error||valid.result.includes('[object Object]')||valid.result.includes('undefined'))throw Error('Valid result contains stale or unsafe text');
 console.log('empty, API validation, and valid comparison flows passed');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    input_payload = {
        "functions": functions,
        "original": original,
        "simplified": simplified,
        "result": result,
    }
    run = subprocess.run(
        [shutil.which("node"), "-e", script, str(APP_JS)],
        input=json.dumps(input_payload, ensure_ascii=False), text=True, capture_output=True,
        cwd=ROOT, check=False,
    )
    assert run.returncode == 0, run.stderr or run.stdout
    assert "flows passed" in run.stdout
