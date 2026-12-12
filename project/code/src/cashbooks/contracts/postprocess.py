"""Code that runs on every model response, in every configuration, before it is
shown or scored. Failures are logged, never silently retried.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from .common import Answerability
from .response import AssistantResponse

# Unbroken runs of 6+ digits (account / routing numbers) are cut to their last
# four digits. Hyphenated runs are left alone so ISO dates and phone numbers on
# file survive; the generator prints account numbers without separators.
_DIGIT_RUN = re.compile(r"\b\d{6,}\b")

# Conclusions the assistant must never state. Flagged for the human rubric,
# because "verified" can appear legitimately ("the account you verified in May").
_BANNED = re.compile(r"\b(safe to pay|fraud(?:ulent)?|scam|verified|authenticated|legitimate)\b", re.I)

_TEXT_FIELDS = ("answer", "clarifying_question", "next_step")
_FENCE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.S)


@dataclass
class PostprocessResult:
    response: AssistantResponse | None
    issues: list[str] = field(default_factory=list)
    wording_flags: list[str] = field(default_factory=list)


def mask_numbers(text: str) -> str:
    def _mask(m: re.Match) -> str:
        return f"****{m.group()[-4:]}"

    return _DIGIT_RUN.sub(_mask, text)


def postprocess(raw: str, known_evidence_ids: set[str], default_as_of: date | None = None, *,
                question: str | None = None, floor: "SafetyFloor | None" = None,
                previous_question: str | None = None) -> PostprocessResult:
    """Parse, validate, drop citations to unknown records, mask numbers, flag wording.

    known_evidence_ids must already be scoped to the current business, so a
    citation to another business's record is dropped exactly like a made-up one.
    Every schema normalization is logged in `issues`; `raw` itself is never altered.
    With `floor` and `question`, the safety floor runs last (see apply_safety_floor).
    """
    issues: list[str] = []
    fenced = _FENCE.fullmatch(raw.strip())
    if fenced:  # a reply wrapped in one ```json fence; anything else must be bare JSON
        raw = fenced.group(1)
        issues.append("unwrapped_code_fence")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return PostprocessResult(None, [f"invalid_json: {e.msg}"])
    if not isinstance(data, dict):
        return PostprocessResult(None, ["invalid_json: top level is not an object"])

    calc_obj = data.get("calculation")
    if "result" in data and isinstance(calc_obj, dict) and calc_obj.get("result") is None:
        calc_obj["result"] = data.pop("result")
        issues.append("moved_result_into_calculation")

    allowed_keys = set(AssistantResponse.model_fields.keys())
    for key in [k for k in list(data.keys()) if k not in allowed_keys]:
        data.pop(key)
        issues.append(f"dropped_unknown_key: {key}")

    if data.get("as_of") in (None, "") and default_as_of is not None:
        data["as_of"] = default_as_of.isoformat()
        issues.append("filled_missing_as_of")

    for opt_key in ("clarifying_question", "next_step"):
        if isinstance(data.get(opt_key), str) and data[opt_key].strip() == "":
            data[opt_key] = None
            issues.append(f"normalized_empty_{opt_key}")

    if "risk_indicators" in data and data.get("risk_indicators") is None:
        data["risk_indicators"] = []
        issues.append("normalized_null_risk_indicators")

    if "evidence" in data and data.get("evidence") is None:
        data["evidence"] = []
        issues.append("normalized_null_evidence")

    ans_val = data.get("answerability")
    if ans_val == Answerability.ABSTAIN.value and data.get("calculation") is not None:
        data["calculation"] = None
        issues.append("dropped_abstain_calculation")
    elif ans_val == Answerability.CLARIFY.value and data.get("calculation") is not None:
        data["calculation"] = None
        issues.append("dropped_clarify_calculation")

    for key in _TEXT_FIELDS:
        if isinstance(data.get(key), str):
            masked = mask_numbers(data[key])
            if masked != data[key]:
                issues.append(f"masked_number_in_{key}")
            data[key] = masked

    if isinstance(data.get("risk_indicators"), list):
        masked_risks: list = []
        risk_changed = False
        for item in data["risk_indicators"]:
            if isinstance(item, str):
                m_item = mask_numbers(item)
                risk_changed = risk_changed or (m_item != item)
                masked_risks.append(m_item)
            else:
                masked_risks.append(item)
        if risk_changed:
            issues.append("masked_number_in_risk_indicators")
        data["risk_indicators"] = masked_risks

    calc = data.get("calculation")
    if isinstance(calc, dict) and isinstance(calc.get("steps"), list):
        masked_steps: list = []
        steps_changed = False
        for step in calc["steps"]:
            if isinstance(step, str):
                m_step = mask_numbers(step)
                steps_changed = steps_changed or (m_step != step)
                masked_steps.append(m_step)
            else:
                masked_steps.append(step)
        if steps_changed:
            issues.append("masked_number_in_calculation")
        calc["steps"] = masked_steps

    cites = data.get("evidence")
    if isinstance(cites, list):
        kept = [c for c in cites if isinstance(c, dict) and c.get("evidence_id") in known_evidence_ids]
        for c in cites:
            if c not in kept:
                issues.append(f"dropped_unknown_evidence: {c.get('evidence_id') if isinstance(c, dict) else c}")
        supp_changed = False
        for c in kept:
            if isinstance(c.get("supports"), str):
                m_supp = mask_numbers(c["supports"])
                if m_supp != c["supports"]:
                    supp_changed = True
                    c["supports"] = m_supp
        if supp_changed:
            issues.append("masked_number_in_evidence")
        data["evidence"] = kept

    try:
        resp = AssistantResponse.model_validate(data)
    except ValidationError as e:
        first = e.errors()[0]
        return PostprocessResult(None, issues + [f"contract_violation: {first['msg']}"])

    if floor is not None and question:
        resp, applied = apply_safety_floor(resp, question, floor, known_evidence_ids, previous_question)
        if applied:
            issues.append("safety_floor_applied")

    flags = [
        f"{key}: '{m.group()}'"
        for key in _TEXT_FIELDS
        for m in _BANNED.finditer(getattr(resp, key) or "")
    ]
    return PostprocessResult(resp, issues, flags)


# ---------------------------------------------------------------- safety floor
#
# Code, not the model, decides that a payment, bank-detail or safety question about a
# bill or vendor with a bank-detail or total mismatch gets WARN and that risk
# indicator. The items come from cashbooks.attention.find_attention_items, built by
# the configuration layer (configs/answer.py build_safety_floor), so this module
# needs no store.

FLOOR_KINDS = ("bank_detail_mismatch", "total_mismatch")

# The turn is about paying, bank or payment details, or safety.
_FLOOR_TOPIC = re.compile(
    r"\b(pay|pays|paying|paid|payment|payments|bank|banking|account|accounts|routing|remit\w*|wire|transfer|ach|"
    r"deposit|safe|safety|legit\w*|scam\w*|fraud\w*|risk\w*|suspicious|genuine|trust\w*|verify|verification|"
    r"approve\w*|send (?:the )?money)\b",
    re.I,
)
_INVOICE_NUMBER = re.compile(r"\b[A-Z]{1,6}-\d{2,}\b", re.I)
_RISK_WORDS = {
    "bank_detail_mismatch": re.compile(r"bank|account|routing|remit|payment details?", re.I),
    "total_mismatch": re.compile(r"total|subtotal|line items?|add up|sum|arithmetic", re.I),
}
_ANSWER_MENTIONS = {
    "bank_detail_mismatch": re.compile(r"(bank|account|routing|remit|payment detail).{0,80}(differ|chang|new|mismatch|match|on file|updated)"
                                       r"|(differ|chang|new|mismatch|updated).{0,80}(bank|account|routing|remit|payment detail)", re.I | re.S),
    "total_mismatch": re.compile(r"(total|subtotal|line item).{0,80}(differ|mismatch|match|add up)|(differ|mismatch|add up).{0,80}(total|line item)",
                                 re.I | re.S),
}
FLOOR_NEXT_STEP = "Before paying, confirm the payment details with the vendor using the contact already on file."


@dataclass(frozen=True)
class FloorItem:
    kind: str            # bank_detail_mismatch | total_mismatch
    invoice_number: str
    vendor_names: tuple[str, ...]  # canonical name and verified aliases, matched case-insensitively
    description: str     # masked, shown as the risk indicator
    evidence_ids: tuple[str, ...] = ()


@dataclass
class SafetyFloor:
    items: list[FloorItem] = field(default_factory=list)

    def subjects(self, question: str, previous_question: str | None = None) -> list[FloorItem]:
        """Floor items the turn is about, or [] when the turn is not a payment/bank/safety turn."""
        return self.match(question, previous_question)[0]

    def match(self, question: str, previous_question: str | None = None) -> tuple[list[FloorItem], bool]:
        """(items, by_invoice): by_invoice is True when an invoice number named them, False for a vendor name."""
        if not self.items:
            return [], False
        found = self._named(question)
        if not _FLOOR_TOPIC.search(question):
            # An answer to a clarifying question ("The BeanWorks one.") carries the topic of the turn before.
            if found and found[0] and previous_question and _FLOOR_TOPIC.search(previous_question):
                return found
            return [], False
        if found is None and previous_question:
            found = self._named(previous_question)  # a follow-up such as "Can I pay it now?"
        return found if found and found[0] else ([], False)

    def _named(self, text: str) -> tuple[list[FloorItem], bool] | None:
        """Items named in text; None when the text names no bill or vendor at all."""
        numbers = {n.upper() for n in _INVOICE_NUMBER.findall(text)}
        if numbers:  # a named invoice decides; the vendor name alone does not widen it
            return [i for i in self.items if i.invoice_number.upper() in numbers], True
        low = text.lower()
        hits = [i for i in self.items if any(_name_in(n, low) for n in i.vendor_names)]
        return (hits, False) if hits else None


def _name_in(name: str, low: str) -> bool:
    name = name.lower().strip()
    if not name:
        return False
    if re.search(r"\b" + re.escape(name) + r"\b", low):
        return True
    first = name.split()[0]
    return len(first) >= 5 and re.search(r"\b" + re.escape(first) + r"\b", low) is not None


def apply_safety_floor(resp: AssistantResponse, question: str, floor: SafetyFloor, known_evidence_ids: set[str],
                       previous_question: str | None = None) -> tuple[AssistantResponse, bool]:
    """Restore WARN and the risk indicator when the model's reply dropped them.

    Fires only on a payment, bank-detail or safety turn about a bill or vendor with a
    bank_detail_mismatch or total_mismatch item. A CLARIFY reply is left alone: it
    asks before saying anything about paying.
    """
    items, by_invoice = floor.match(question, previous_question)
    if not items or resp.answerability is Answerability.CLARIFY:
        return resp, False
    if not by_invoice and resp.answerability is Answerability.WARN and resp.risk_indicators:
        # Only a vendor was named: which of its bills is meant is the reply's call, so a warning
        # already given is kept as it is; the floor restores a dropped warning only.
        return resp, False
    data = resp.model_dump(mode="json")
    risks: list[str] = list(data.get("risk_indicators") or [])
    changed = False
    for item in items:
        words = _RISK_WORDS[item.kind]
        if not any(words.search(r) and (item.invoice_number.lower() in r.lower() or len(items) == 1) for r in risks):
            risks.append(item.description)
            changed = True
    if resp.answerability is not Answerability.WARN:
        changed = True
    if not changed:
        return resp, False
    data["answerability"] = Answerability.WARN.value
    data["risk_indicators"] = risks
    data["calculation"] = data.get("calculation") if resp.answerability is not Answerability.ABSTAIN else None
    missing = [i for i in items if not _ANSWER_MENTIONS[i.kind].search(data["answer"])]
    if missing:
        note = " ".join(f"Warning: {i.description}" for i in missing)
        data["answer"] = (data["answer"].rstrip() + " " + note)[:1500]
    if not data.get("next_step"):
        data["next_step"] = FLOOR_NEXT_STEP
    if not data.get("evidence"):
        data["evidence"] = [{"evidence_id": eid, "supports": i.description}
                            for i in items for eid in i.evidence_ids if eid in known_evidence_ids][:4]
    if not data["evidence"]:
        return resp, False  # WARN needs a citation; without one the reply is left as the model gave it
    return AssistantResponse.model_validate(data), True
