from pathlib import Path


def test_next_comparison_uses_structured_evidence_and_safe_error_text():
    source = (Path(__file__).resolve().parents[1] / "frontend/app/page.tsx").read_text(encoding="utf-8")
    assert "formatApiError(body.detail??body.message??body.error" in source
    assert "evidence?:unknown[]" in source
    assert "const raw=Array.isArray(result.evidence)?result.evidence:[]" in source
    assert "change.category" in source and "change.description" in source
    assert "change.original.map" in source and "change.simplified.map" in source
    assert "No matching legal phrase detected." in source
    assert "result.evidence.map" not in source
    assert "Error(body.detail||" not in source


def test_compare_form_validates_empty_fields_and_clears_stale_errors():
    source = (Path(__file__).resolve().parents[1] / "frontend/app/page.tsx").read_text(encoding="utf-8")
    assert "function openTab(next:string){if(next==='Compare'){setError('');setResult(null)}" in source
    assert "function resetComparison(){setOriginal('');setSimple('');setBefore('');setAfter('');setResult(null);setError('')}" in source
    assert "!original.trim()?'original legal clause':''" in source
    assert "!simple.trim()?'simplified version':''" in source
    assert "Enter the ${missing.join(' and ')} before analyzing." in source
    assert "onClick={resetComparison}" in source
