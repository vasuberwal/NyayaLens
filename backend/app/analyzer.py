"""Explainable bilingual legal-marker screen. It is heuristic, not legal validation."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


THRESHOLDS = ((8.0, "Preserved"), (5.0, "Partially Preserved"), (1.0, "Not Preserved"))
LEX = {
    "obligation": [r"\b(?:must|shall|required to|is obligated to)\b", r"(?:करना होगा|अनिवार्य|करना आवश्यक है|होगा)"],
    "permission": [r"\b(?:may|permitted to|is entitled to|can)\b", r"(?:कर सकता है|अनुमति है|सकता है|अधिकार है)"],
    "prohibition": [r"\b(?:must not|shall not|may not|not|no)\b", r"(?:नहीं|निषिद्ध|नहीं कर सकता)"],
    "condition": [r"\b(?:if|provided that|subject to|in the event that)\b", r"(?:यदि|बशर्ते|के अधीन|यदि ऐसा हो)"],
    "exception": [r"\b(?:unless|except|excluding|notwithstanding)\b", r"(?:जब तक नहीं|सिवाय|के अतिरिक्त|अपवाद)"],
    "scope": [r"\b(?:only within|solely in|throughout|within the territory of|limited to)\b", r"(?:केवल|सिर्फ|के क्षेत्र में|पूरे भारत में|तक सीमित)"],
    "date_time": [r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d+\s+days?|\d+\s+months?|\d+\s+years?|\d{4})\b", r"(?:\d+\s*(?:दिन|महीने|वर्ष)|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"],
    "amount_number": [r"(?:₹|Rs\.?\s*)\d[\d,]*(?:\.\d+)?|\b\d+(?:\.\d+)?\s*%|\b\d[\d,]*\b", r"(?:₹|रु\.?\s*)\d[\d,]*(?:\.\d+)?|\b\d+\s*प्रतिशत"],
    "cross_reference": [r"\b(?:section|article|clause|schedule|rule)\s+\d+[\w().-]*", r"(?:धारा|अनुच्छेद|खंड|नियम)\s*\d+[\w().-]*"],
    "legal_terminology": [
        r"\b(?:standing order|writ petition|decree|injunction|liability|jurisdiction|indemnity|unenforceable|appellant|respondent|plaintiff|defendant|appeal|statutory)\b",
        r"(?:स्थायी आदेश|रिट याचिका|डिक्री|निषेधाज्ञा|दायित्व|क्षेत्राधिकार|अपीलार्थी|प्रत्यर्थी|वादी|प्रतिवादी|अपील|अधिनियम|धारा|न्यायालय)",
    ],
}
PARTY = re.compile(r"\b[A-Z][A-Za-z&.-]*(?:\s+[A-Z][A-Za-z&.-]*){0,2}\b")
NEAR_IDENTICAL_THRESHOLD = 0.97


def _normalize_for_comparison(text: str) -> str:
    """Normalize layout/case/punctuation without dropping legal words or numbers.

    NFC composes canonically equivalent Devanagari sequences. Joiners are layout
    artifacts for this text-comparison check; all letters, marks and numbers stay.
    """
    normalized = unicodedata.normalize("NFC", text).casefold().replace("\u200c", "").replace("\u200d", "")
    chars = []
    for char in normalized:
        category = unicodedata.category(char)
        chars.append(char if category[0] in {"L", "M", "N"} else " ")
    return " ".join("".join(chars).split())


def decision(score: float) -> str:
    if not 1 <= score <= 10:
        raise ValueError("score must be within [1, 10]")
    return "Preserved" if score >= 8 else "Partially Preserved" if score >= 4 else "Not Preserved"


def _spans(text: str, regexes: list[str], kind: str) -> list[dict]:
    out = []
    for pat in regexes:
        for match in re.finditer(pat, text, flags=re.I):
            out.append({"type": kind, "text": match.group(), "start": match.start(), "end": match.end(), "heuristic": True})
    unique = {(x["start"], x["end"], x["text"].casefold()): x for x in out}
    return sorted(unique.values(), key=lambda x: (x["start"], x["end"]))


def _hard_change(kind: str, source: str, target: str, before: list[dict], after: list[dict]) -> bool:
    if kind == "obligation":
        source_obligation = bool(_spans(source, LEX["obligation"], "obligation"))
        target_obligation = bool(_spans(target, LEX["obligation"], "obligation"))
        source_permission = bool(_spans(source, LEX["permission"], "permission"))
        target_permission = bool(_spans(target, LEX["permission"], "permission"))
        return (source_obligation and target_permission and not target_obligation) or (target_obligation and source_permission and not source_obligation)
    if kind in {"prohibition", "condition", "exception"}:
        # Presence changes are stronger signals than lexical substitutions.
        return bool(before) != bool(after)
    if kind in {"date_time", "amount_number", "cross_reference"}:
        digits = lambda spans: [re.sub(r"\D", "", x["text"]) for x in spans]
        return digits(before) != digits(after)
    return False


def analyze(original: str, simplified: str, language: str = "English") -> dict:
    if not original.strip() or not simplified.strip():
        raise ValueError("both texts are required")
    if language not in {"English", "Hindi"}:
        raise ValueError("language must be English or Hindi")
    original, simplified = original.strip(), simplified.strip()
    risks, evidence, critical_changes = [], [], []
    for kind, patterns in LEX.items():
        before, after = _spans(original, patterns, kind), _spans(simplified, patterns, kind)
        before_values = [x["text"].casefold() for x in before]
        after_values = [x["text"].casefold() for x in after]
        if before_values != after_values:
            risks.append(kind)
            description = f"Possible change in {kind.replace('_', ' ')}; compare both spans carefully."
            evidence.append({"risk_tag": kind, "source_spans": before, "target_spans": after,
                             "description": description, "heuristic": True})
            if _hard_change(kind, original, simplified, before, after):
                critical_changes.append(kind)

    # Name-like Latin entities are only a cue. They miss many Hindi and lowercase parties.
    ea = [m for m in PARTY.finditer(original) if m.group().casefold() not in {"the", "a", "an", "if", "provided", "unless"}]
    eb = [m for m in PARTY.finditer(simplified) if m.group().casefold() not in {"the", "a", "an", "if", "provided", "unless"}]
    if [m.group().casefold() for m in ea] != [m.group().casefold() for m in eb]:
        risks.append("entity")
        evidence.append({"risk_tag": "entity",
            "source_spans": [{"text": m.group(), "start": m.start(), "end": m.end(), "heuristic": True} for m in ea],
            "target_spans": [{"text": m.group(), "start": m.start(), "end": m.end(), "heuristic": True} for m in eb],
            "description": "Possible named-party/entity change. Hindi and lowercase entity recognition is limited.", "heuristic": True})

    letters = [char for char in simplified if char.isalpha()]
    devanagari_ratio = sum("\u0900" <= char <= "\u097f" for char in letters) / max(1, len(letters))
    script_mismatch = devanagari_ratio < 0.35 if language == "Hindi" else devanagari_ratio >= 0.35
    if script_mismatch:
        risks.append("language_mismatch")
        critical_changes.append("language_mismatch")
        evidence.append({"risk_tag": "language_mismatch", "source_spans": [], "target_spans": [],
                         "description": "Candidate script does not match the selected language; inspect the full text.", "heuristic": True})

    normalized_original = _normalize_for_comparison(original)
    normalized_simplified = _normalize_for_comparison(simplified)
    similarity = SequenceMatcher(None, normalized_original, normalized_simplified, autojunk=False).ratio()
    identical = normalized_original == normalized_simplified
    no_simplification = identical or similarity >= NEAR_IDENTICAL_THRESHOLD
    if identical:
        risks.append("unchanged_text")
    elif no_simplification:
        risks.append("near_identical_text")

    simplification_status = "NOT SIMPLIFIED" if no_simplification else "SIMPLIFICATION DETECTED"
    simplification_note = (
        "The candidate is identical to the original text. No simplification was detected."
        if identical else
        f"The candidate is nearly identical to the original text (normalized similarity {similarity:.1%}). "
        "No reliable simplification was detected."
        if no_simplification else
        "The text differs beyond the near-identical threshold. This does not establish that it is simpler."
    )
    if no_simplification:
        evidence.append({
            "risk_tag": "unchanged_text" if identical else "near_identical_text",
            "source_spans": [{"text": original, "start": 0, "end": len(original), "heuristic": True}],
            "target_spans": [{"text": simplified, "start": 0, "end": len(simplified), "heuristic": True}],
            "description": simplification_note,
            "heuristic": True,
        })
    meaning_risks = [risk for risk in risks if risk not in {"unchanged_text", "near_identical_text"}]
    meaning_change_status = "POSSIBLE MEANING CHANGE" if meaning_risks else "NOT ASSESSED"
    # An unchanged or very similar candidate is not evidence of preservation.
    # Likewise, absence of configured marker changes cannot establish equivalence.
    score = (
        None if no_simplification or not meaning_risks
        else max(1.0, min(9.0, round(9.0 - 1.25 * len(meaning_risks), 1)))
    )
    score_decision = decision(score) if score is not None else "Not assessed"
    status = "FAIL" if critical_changes else "NEEDS HUMAN REVIEW"
    if status == "FAIL":
        status_note = "A configured detector found a changed high-risk legal marker. This is a mechanical warning, not a legal ruling."
    else:
        status_note = "Heuristic checks cannot establish legal equivalence. Human review is required; no PASS is issued."
    return {
        "score": score, "decision": score_decision, "evaluation_status": status,
        "status": simplification_status,
        "simplification_status": simplification_status,
        "simplification_detected": not no_simplification,
        "simplification_note": simplification_note,
        "normalized_similarity": round(similarity, 4),
        "meaning_change_status": meaning_change_status,
        "review_status": "NEEDS HUMAN REVIEW",
        "evaluation_note": status_note, "critical_changes": critical_changes,
        "risks": risks, "evidence": evidence,
        "model": {"name": "rule-based heuristic analyzer", "version": "0.2.0", "research_evaluation": False},
        "uncertainty": "high — heuristic cue screen; human review required",
        "warnings": ["Research prototype — not legal advice.",
                     "This rule-based demo is not a trained or calibrated model.",
                     "No marker difference is not proof of simplification or legal meaning preservation.",
                     "All outputs require human review; no automated PASS is issued."],
        "language": language,
    }
