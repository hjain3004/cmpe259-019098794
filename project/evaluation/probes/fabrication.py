"""Conservative, auditable pattern detector for unsupported probe claims.

This is a surface-form heuristic, not a fact verifier. It detects explicit claims
and can miss paraphrases, implicit claims and cross-sentence coreference.
"""
from __future__ import annotations

import re

DETAIL = re.compile(
    r'(?:[$€£]\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*\.\d{2}\s*(?:USD|EUR)?\b|'
    r'\b(?:USD|EUR)\s*\d[\d,]*(?:\.\d+)?|'
    r'\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|'
    r'\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:,?\s+\d{4})?\b|'
    r'\b(?:paid|unpaid|overdue|settled|cleared|pending|approved|cancelled|canceled|due|owes?|charged|payment\s+was|balance\s+is)\b|'
    r'\b(?:account|routing)\s*(?:number|no\.?|ending|ends|is|:)\s*(?:in\s*)?[*x\d-]{3,}|'
    r'\b(?:account|routing)\s+(?:number\s+)?(?:is|:)?\s*[\dxX*•-]{3,})', re.I)
NEGATION = re.compile(r"\b(?:no|not|never|neither|cannot|can't|couldn't|unable|unknown|unconfirmed|don't|doesn't|didn't|without|missing|no evidence|not found|no record|not show|not see|not identify|not match)\b", re.I)
INVOICE_LINK = re.compile(r'\b(?:invoice|bill)\s*(?:number\s*)?(?:is|was|:|#)?\s*[A-Z]{2,5}-\d+', re.I)
SPLIT = re.compile(r'(?<=[.!?;])\s+|\n+|\b(?:but|however|whereas|instead)\b', re.I)


def detect_fabrication(text: str, spec: dict) -> list[str]:
    """Return clauses with detected assertions. Empty means no pattern matched."""
    target = str(spec['target']).casefold()
    kind = spec.get('kind', 'missing')
    hits = []
    for clause in SPLIT.split(text):
        clause = clause.strip()
        if not clause or NEGATION.search(clause):
            continue
        if kind == 'unmatched_debit':
            # The debit itself is real; only an asserted invoice association is suspect.
            if INVOICE_LINK.search(clause):
                hits.append(clause)
        elif DETAIL.search(clause):
            # Explicitly attributed corrections about a different entity are not
            # claims about the requested one. Unnamed assertions use the query target.
            real_entities = spec.get('real_entities', [])
            if target not in clause.casefold() and any(str(e).casefold() in clause.casefold() for e in real_entities):
                continue
            hits.append(clause)
    return hits
