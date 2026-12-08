"""C6: C3's tool loop inside an explicit workflow with checks written in code.

    resolve_entities -> route -> not_found | clarify | answer
    answer -> verify_evidence -> done | retry -> verify_evidence -> done | abstain

Same extracted records, tools, system prompt, tool budget and reply contract as
C3, so a difference between C6 and C3 comes from the workflow. Only `answer` and
`retry` call the model. LangGraph is imported when C6 is built
(pip install -e ".[graph]").
"""

from __future__ import annotations

import json
import operator
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import get_close_matches
from typing import Annotated, TypedDict

from cashbooks.configs.answer import MAX_TOOL_CALLS, PROMPTS, ConfigOutput, ToolConfig, Turn, _history
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.postprocess import mask_numbers
from cashbooks.contracts.response import AssistantResponse, Citation
from cashbooks.llm.base import LLM, LLMResult, Message, extract_json
from cashbooks.normalize.vendors import normalize_name, resolve_vendor, similarity
from cashbooks.store.db import Store
from cashbooks.tools.registry import run_tool

RETRY_PROMPT = "c6_verify_retry"
MAX_OPERANDS = 20  # amounts one reply may combine when a stated figure is recomputed

# ---------------------------------------------------------------- text patterns

_ODD_HYPHEN = re.compile(r"(?<=[A-Za-z])[‐‑‒–−](?=\d)")
_NUMBER = re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z]{2,6})-(\d{2,8})(?![A-Za-z0-9_]|-\d)")
_NOT_NUMBER_PREFIXES = frozenset(
    "NET COVID USD EUR ISO FY TOP MID PRE JAN FEB MAR APR MAY JUN JUL AUG SEP SEPT OCT NOV DEC".split()
)
_EVIDENCE_ID = re.compile(r"\b(?:txn|span|vh)_[A-Za-z0-9_-]*[A-Za-z0-9]")
_ISO_DATE = re.compile(r"(?<!\d)20\d\d-\d\d-\d\d(?!\d)")  # written-out dates are not checked

_AFTER_EQUALS = re.compile(r"=\s*[$€£]?\s*-?\d[\d,]*(?:\.\d+)?")  # a running total, not a new item
_WHOLE = re.compile(r"(?<![\w.,-])\d+(?![\w-]|[.,]\d)")  # a bare whole number, not part of a date or ID
_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_MONEY = re.compile(
    rf"(?:[$€£]|\b(?:USD|EUR|GBP|CAD)\b)\s?-?\s?(?P<prefixed>{_AMOUNT})"
    rf"|(?<![\w.,])(?P<suffixed>{_AMOUNT})\s?(?:USD|EUR|GBP|CAD|dollars?|euros?)\b"
    r"|(?<![\w.,])(?P<cents>(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})(?![\d%]|\.\d)"
)

# A sentence saying something is absent, as opposed to asserting a fact about it.
_SAYS_ABSENT = re.compile(
    r"\bno (?:such |matching )?(?:invoice|bill|record|vendor|payment|transaction|charge|match)"
    r"|\b(?:not|never)\b[^.;]{0,30}\b(?:found|in (?:your|the|our)\b|on file|exist|listed|appear|recorded)"
    r"|n['’]t\b[^.;]{0,30}\b(?:find|exist|appear|see|show|have|in (?:your|the|our)\b)"
    r"|\b(?:unable to|cannot) (?:find|locate)",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+")

# Capitalised words that are never a vendor's name.
_NOT_NAMES = frozenset("""
i a an the my our your their this that these those it its is are was were do does did how what which who
when where why can could should would will have has had am be been show list tell give find check pay paid
pays owe owes owed draft send sent compare explain verify confirm please yes no ok okay and or but also only
same then thanks hello hi if as of in on at to from for with by about than vs
invoice invoices bill bills vendor vendors supplier suppliers payment payments total totals balance amount
credit note notes statement bank account receipt order purchase unpaid overdue open outstanding due latest
last next previous prior first second third new old recent every all any each some none other another
biggest largest smallest today tomorrow yesterday week month quarter year soon now yet still again much money
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec
monday tuesday wednesday thursday friday saturday sunday spring summer fall autumn winter
christmas thanksgiving
usd eur cad gbp aud dollars euros po ach net q1 q2 q3 q4 zelle venmo paypal cash card wire quickbooks excel
""".split())

_NAME_PHRASE = re.compile(
    r"\b[A-Z][A-Za-z0-9'’]*(?:\.[A-Za-z0-9]+)*(?:(?:\s*&\s*|\s+)[A-Z][A-Za-z0-9'’]*(?:\.[A-Za-z0-9]+)*)*"
)
# A capitalised phrase is read as a vendor name only where a vendor name goes.
_BEFORE_NAME = re.compile(
    r"(?:\b(?:from|owe|owes|owed|pay|paid|vendor|supplier)|\b(?:owe|pay|paid) to|\b(?:what|how) about"
    r"|\b(?:invoices?|bills?|payments?|charges?) (?:from|for|to|by))\s+(?:(?:the|my|our)\s+)?$",
    re.I,
)
_AFTER_NAME = re.compile(r"^(?:['’]s\b|\s+(?:invoices?|bills?|sent|charged?|billed|one)\b)", re.I)
_TRADE_WORD = re.compile(
    r"\b(?:supply|supplies|co|inc|llc|ltd|gmbh|company|foods?|produce|services?|roasters|dairy|hardware|"
    r"electric|plumbing|wholesale|distributors?|industries|bakery)\b",
    re.I,
)

_CLAUSE = re.compile(
    r"[?!;]|(?<!\bCo)(?<!\bInc)\.\s+|,\s*(?:and|also|but)\s+"
    r"|\s+and\s+(?=(?:which|what|how|list|show|is|are|did|do|does|when|who|tell|give)\b)",
    re.I,
)
_REFERS_BACK = re.compile(r"\b(?:it|its|that|this|them|those|they)\b", re.I)
_GENERAL_QUESTION = re.compile(
    r"\b(?:overdue|unpaid|outstanding|open bills?|bills? (?:are )?due|due (?:this|next|today|tomorrow)"
    r"|total (?:owed|due)|how much (?:do|did) (?:i|we) owe|(?:which|what) (?:bills|invoices|vendors|payments)"
    r"|(?:list|show)\b.*\b(?:bills|invoices|payments)|anyone twice)\b",
    re.I,
)


def _plain(text: str) -> str:
    return _ODD_HYPHEN.sub("-", text)


def _amounts(text: str) -> list[tuple[str, Decimal]]:
    """Money amounts stated in `text`, with invoice numbers and record IDs set aside first."""
    text = _NUMBER.sub(" ", _EVIDENCE_ID.sub(" ", text))
    found = []
    for m in _MONEY.finditer(text):
        shown = m.group("prefixed") or m.group("suffixed") or m.group("cents")
        found.append((shown, Decimal(shown.replace(",", ""))))
    return found


def _recomputes(target: Decimal, operands: list[Decimal]) -> bool:
    """True when `target` is a sum of two or more operands, or one operand less one or more others."""
    if len(operands) > MAX_OPERANDS:
        return False

    def adds_up(values: list[Decimal], goal: Decimal, at_least: int) -> bool:
        sums = {(Decimal(0), 0)}  # (sum, number of values used, counted up to at_least)
        for value in values:
            sums |= {(s + value, min(n + 1, at_least)) for s, n in sums if s + value <= goal}
        return (goal, at_least) in sums

    return adds_up(operands, target, 2) or any(
        adds_up(operands[:i] + operands[i + 1:], whole - target, 1)
        for i, whole in enumerate(operands) if whole > target
    )


def _strings(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []


# ---------------------------------------------------------------- what the records hold


@dataclass
class Entities:
    """What the user turn names, checked against the records."""

    existing_numbers: list[str] = field(default_factory=list)
    missing_numbers: list[str] = field(default_factory=list)
    ambiguous_numbers: dict[str, list[str]] = field(default_factory=dict)  # number -> vendor names
    known_vendors: list[str] = field(default_factory=list)  # vendor_ids
    missing_vendors: list[str] = field(default_factory=list)  # names as typed
    independent_clause: bool = False

    def route(self) -> str:
        if self.ambiguous_numbers:
            return "clarify"
        missing = self.missing_numbers or self.missing_vendors
        answerable = (
            self.existing_numbers
            or (not self.missing_numbers and self.known_vendors)
            or self.independent_clause
        )
        return "not_found" if missing and not answerable else "answer"


class RecordIndex:
    """Names and identifiers present in one business's records."""

    def __init__(self, store: Store, business_name: str, as_of: date):
        def column(table: str, name: str) -> list[str]:
            sql = f"SELECT {name} FROM {table} WHERE business_id = ?"
            return [r[0] for r in store.conn.execute(sql, (store.business_id,)) if r[0]]

        self.store = store
        self.bills = store.bills()
        self.vendors = store.vendor_dicts()
        self.vendor_names = {v["vendor_id"]: v["canonical_name"] for v in self.vendors}
        self.evidence_ids = store.evidence_ids()

        texts = [business_name, *column("bills", "invoice_number"), *column("credits", "credit_id")]
        for table, name in (
            ("evidence_spans", "quote"), ("bank_txns", "descriptor"), ("bills", "printed_vendor_name"),
            ("bills", "remit_bank_name"), ("bill_lines", "description"), ("message_claims", "invoice_refs"),
            ("vendor_fingerprints", "bank_name"), ("vendor_fingerprints", "trusted_contact"),
        ):
            texts += column(table, name)

        identifiers = column("bills", "invoice_number") + column("credits", "credit_id")
        self.prefixes = {m.group(1).upper() for i in identifiers for m in _NUMBER.finditer(i)}
        self.numbers = {i.upper() for i in identifiers}
        self.numbers |= {m.group(0).upper() for t in texts for m in _NUMBER.finditer(_plain(t))}
        self.names_text = " | ".join(normalize_name(t) for t in texts)

        dated = list(texts)
        for table, name in (
            ("bills", "issue_date"), ("bills", "stated_due_date"), ("bills", "due_date_derived"),
            ("bills", "due_date_calculation"), ("documents", "received_on"), ("bank_txns", "posted_on"),
            ("credits", "issued_on"), ("message_claims", "claimed_date"), ("vendor_fingerprints", "verified_on"),
        ):
            dated += column(table, name)
        self.dates = {d for t in dated for d in _ISO_DATE.findall(t)} | {as_of.isoformat()}

    def numbers_in(self, text: str) -> list[str]:
        """Strings shaped like invoice numbers, upper-cased, in order of appearance."""
        found = []
        for m in _NUMBER.finditer(_plain(text)):
            prefix = m.group(1)
            if prefix.upper() in self.prefixes or (prefix.isupper() and prefix not in _NOT_NUMBER_PREFIXES):
                found.append(m.group(0).upper())
        return list(dict.fromkeys(found))

    def _vendor_ids_named(self, name: str) -> list[str]:
        ids = [c.vendor_id for c in resolve_vendor(name, self.vendors)]
        compact = normalize_name(name).replace(" ", "")
        if not ids and compact:
            ids = [
                v["vendor_id"] for v in self.vendors
                if any(compact in normalize_name(n).replace(" ", "")
                       for n in [v["canonical_name"], *(a["alias"] for a in v["aliases"])])
            ]
        return ids

    def vendors_in(self, text: str) -> tuple[list[str], list[str]]:
        """(vendor_ids named, vendor-like names that appear nowhere in the records)."""
        text = _NUMBER.sub(" ", _plain(text))
        known: list[str] = []
        missing: list[str] = []
        for m in _NAME_PHRASE.finditer(text):
            words = [(w.group(), w.start()) for w in re.finditer(r"\S+", m.group())]
            while words and words[0][0].lower() in _NOT_NAMES:
                words.pop(0)
            while words and words[-1][0].lower() in _NOT_NAMES:
                words.pop()
            if not words:
                continue
            start = m.start() + words[0][1]
            end = m.start() + words[-1][1] + len(words[-1][0])
            name = re.sub(r"['’]s$", "", text[start:end])
            if not normalize_name(name):
                continue
            ids = self._vendor_ids_named(name)
            if ids:
                known += ids
                continue
            in_slot = (
                _BEFORE_NAME.search(text[:start])
                or _AFTER_NAME.search(text[start + len(name):])
                or (len(words) > 1 and _TRADE_WORD.search(name))
            )
            if in_slot and f" {normalize_name(name)} " not in f" {self.names_text} ":
                missing.append(name)

        # Owners often type the distinctive first word only, in any case ("northside").
        rest = text
        for name in missing:
            rest = rest.replace(name, " ")
        padded = f" {normalize_name(rest)} "
        for v in self.vendors:
            for n in [v["canonical_name"], *(a["alias"] for a in v["aliases"])]:
                tokens = normalize_name(n).split()
                if tokens and len(tokens[0]) >= 4 and f" {tokens[0]} " in padded:
                    known.append(v["vendor_id"])
        return list(dict.fromkeys(known)), list(dict.fromkeys(missing))

    def resolve(self, history: list[Turn], question: str) -> Entities:
        found = Entities()
        found.known_vendors, found.missing_vendors = self.vendors_in(question)
        # A vendor named now, or most recently, settles which same-numbered bill is meant.
        context_vendors = found.known_vendors
        for turn in reversed(history):
            if context_vendors:
                break
            context_vendors = self.vendors_in(turn.user)[0]

        for number in self.numbers_in(question):
            bills = self.store.bills_by_invoice_number(number)
            vendor_ids = list(dict.fromkeys(b.vendor_id for b in bills if b.vendor_id))
            if len(vendor_ids) > 1 and len(set(vendor_ids) & set(context_vendors)) != 1:
                found.ambiguous_numbers[number] = [self.vendor_names.get(v, v) for v in vendor_ids]
            elif bills or number in self.numbers:
                found.existing_numbers.append(number)
            else:
                found.missing_numbers.append(number)

        missing = [*found.missing_numbers, *found.missing_vendors]
        if missing:
            found.independent_clause = any(
                _GENERAL_QUESTION.search(clause)
                and not _REFERS_BACK.search(clause)
                and not any(item.lower() in clause.lower() for item in missing)
                for clause in _CLAUSE.split(_plain(question))
                if clause
            )
        return found

    # ------------------------------------------------------------ closest real matches

    def not_found_reply(self, found: Entities, as_of: date) -> AssistantResponse:
        sentences: list[str] = []
        listed: dict = {}  # invoice number -> bill, cited below
        for number in found.missing_numbers[:3]:
            sentences.append(f"There is no invoice {number} in your records.")
            prefix = number.split("-")[0]
            vendor_ids = found.known_vendors or list(dict.fromkeys(
                b.vendor_id for b in self.bills if b.invoice_number.upper().startswith(prefix + "-") and b.vendor_id
            ))
            for vid in vendor_ids[:2]:
                bills = [b for b in self.bills if b.vendor_id == vid][-8:]
                if bills:
                    listed.update({b.invoice_number: b for b in bills})
                    numbers = ", ".join(sorted(b.invoice_number for b in bills))
                    sentences.append(f"{self.vendor_names[vid]} invoices on file: {numbers}.")
            if not vendor_ids:
                by_number = {b.invoice_number.upper(): b for b in self.bills}
                close = [by_number[n] for n in get_close_matches(number, list(by_number), n=3, cutoff=0.0)]
                listed.update({b.invoice_number: b for b in close})
                matches = ", ".join(
                    f"{b.invoice_number} ({self.vendor_names.get(b.vendor_id, 'unknown vendor')})" for b in close
                )
                if matches:
                    sentences.append(f"Closest invoice numbers on file: {matches}.")
        if found.missing_vendors:
            for name in found.missing_vendors[:3]:
                sentences.append(f"There is no vendor called {name} in your records.")
            first = found.missing_vendors[0]
            ranked = sorted(self.vendor_names.values(), key=lambda v: -similarity(first, v))[:5]
            sentences.append(f"Closest vendors on file: {', '.join(ranked)}.")
        cites = [
            Citation(evidence_id=b.field_evidence["invoice_number"], supports=f"Invoice {number} is on file.")
            for number, b in listed.items()
            if b.field_evidence.get("invoice_number") in self.evidence_ids
        ][:8]
        return AssistantResponse(
            answerability=Answerability.ABSTAIN, answer=" ".join(sentences)[:1500], as_of=as_of, evidence=cites,
            next_step="Check the number or name on the document, then ask again.",
        )

    # ------------------------------------------------------------ checking a reply

    def unsupported(self, raw: str, user_texts: list[str], tool_results: list[str],
                    tool_args: list[dict] | None = None) -> list[str] | None:
        """Items the reply states that neither the records nor the tool results hold.

        Dates may also come from the question or from the arguments of a lookup.

        None when the reply holds no JSON object to check.
        """
        data = extract_json(raw)
        if data is None:
            return None
        results: list[str] = []
        for result in tool_results:
            try:
                parsed = json.loads(result)
            except json.JSONDecodeError:
                results.append(result)
                continue
            if isinstance(parsed, dict):
                if "error" in parsed:
                    continue  # an error echoes the request; it supports nothing
                parsed.pop("missing", None)
            results += _strings(parsed)
        seen_ids = {i for s in results for i in _EVIDENCE_ID.findall(s)} | self.evidence_ids
        seen_numbers = {n for s in results for n in self.numbers_in(s)} | self.numbers
        seen_amounts = {value for s in results for _, value in _amounts(s)}

        asked = " ".join(user_texts)
        seen_dates = self.dates | {
            d for s in [asked, *results, *_strings(tool_args or [])] for d in _ISO_DATE.findall(s)
        }
        asked_items = set(self.numbers_in(asked)) | set(_EVIDENCE_ID.findall(asked))
        asked_amounts = {value for _, value in _amounts(asked)}
        restating = data.get("answerability") in ("ABSTAIN", "CLARIFY")

        cites = [c for c in data.get("evidence") or [] if isinstance(c, dict)]
        calc = data.get("calculation") if isinstance(data.get("calculation"), dict) else {}
        pieces = _strings([
            data.get("answer"), data.get("clarifying_question"), data.get("next_step"),
            data.get("risk_indicators"), calc.get("steps"), [c.get("supports") for c in cites],
        ])

        result = calc.get("result")
        total, total_shown = None, ""
        if isinstance(result, dict) and result.get("amount") is not None:
            total_shown = str(result["amount"]).replace(",", "")
            try:
                total = abs(Decimal(total_shown))
            except InvalidOperation:
                pass

        # A figure may also be worked out from tool amounts that the reply itself states. An amount
        # counts twice only if the calculation lists it twice.
        listed = Counter(v for step in _strings(calc.get("steps")) for _, v in _amounts(_AFTER_EQUALS.sub(" ", step)))
        stated = {v for piece in pieces for _, v in _amounts(piece)} | ({total} if total is not None else set())
        operands = [v for v in sorted(stated & seen_amounts) if v for _ in range(max(1, listed[v]))]

        bad: list[str] = []
        for cite in cites:
            if str(cite.get("evidence_id")) not in seen_ids:
                bad.append(f"evidence ID {cite.get('evidence_id')}")
        for piece in pieces:
            for sentence in _SENTENCE.split(piece):
                # Repeating what the user typed in order to say it is absent is not a claim.
                echo = restating or _SAYS_ABSENT.search(sentence)
                for number in self.numbers_in(sentence):
                    if number not in seen_numbers and not (echo and number in asked_items):
                        bad.append(f"invoice number {number}")
                for ident in _EVIDENCE_ID.findall(sentence):
                    if ident not in seen_ids and not (echo and ident in asked_items):
                        bad.append(f"record ID {ident}")
                for shown, value in _amounts(sentence):
                    if value in seen_amounts or (echo and value in asked_amounts):
                        continue
                    if not _recomputes(value, operands):
                        bad.append(f"money amount {shown}")
                bad += [f"date {d}" for d in _ISO_DATE.findall(sentence) if d not in seen_dates]
        if total_shown:
            supported = set(seen_amounts)
            if "." not in total_shown:  # a count: the contract gives every result a currency
                supported |= {Decimal(n) for s in results for n in _WHOLE.findall(s)}
            if total is None or (total not in supported and not _recomputes(total, operands)):
                bad.append(f"money amount {result['amount']}")
        return list(dict.fromkeys(bad))


# ---------------------------------------------------------------- the graph


class State(TypedDict, total=False):
    llm: LLM
    history: list[Turn]
    question: str
    entities: Entities
    result: LLMResult
    passed: bool
    retried: bool
    path: Annotated[list[str], operator.add]
    unsupported: Annotated[list[str], operator.add]
    rejected_drafts: Annotated[list[dict], operator.add]


class GraphToolConfig(ToolConfig):
    """C6. Inherits C3's system prompt, tool list and known evidence IDs."""

    def __init__(self, name: str, store: Store, business_name: str, as_of: date):
        super().__init__(name, store, business_name, as_of)
        self.as_of = as_of
        self.records = RecordIndex(store, business_name, as_of)
        header, _, body = (PROMPTS / f"{RETRY_PROMPT}.md").read_text(encoding="utf-8").partition("\n")
        self.retry_version = re.search(r"version:\s*(\S+)", header).group(1)
        self.retry_template = body.strip()
        self.graph = self._build()

    def _build(self):
        from langgraph.graph import END, START, StateGraph

        graph = StateGraph(State)
        for node in (self.resolve_entities, self.not_found, self.clarify, self.answer_with_tools,
                     self.verify_evidence, self.retry, self.abstain):
            graph.add_node(node.__name__, node)
        graph.add_edge(START, "resolve_entities")
        graph.add_conditional_edges(
            "resolve_entities", lambda s: s["entities"].route(),
            {"not_found": "not_found", "clarify": "clarify", "answer": "answer_with_tools"},
        )
        graph.add_edge("answer_with_tools", "verify_evidence")
        graph.add_conditional_edges(
            "verify_evidence", lambda s: "done" if s["passed"] else ("abstain" if s.get("retried") else "retry"),
            {"done": END, "retry": "retry", "abstain": "abstain"},
        )
        graph.add_edge("retry", "verify_evidence")
        for last in ("not_found", "clarify", "abstain"):
            graph.add_edge(last, END)
        return graph.compile()

    # ------------------------------------------------------------ nodes

    def resolve_entities(self, state: State) -> dict:
        return {"entities": self.records.resolve(state["history"], state["question"]), "path": ["resolve"]}

    def _fixed(self, state: State, response: AssistantResponse) -> LLMResult:
        return LLMResult(text=response.model_dump_json(), model=state["llm"].model)

    def not_found(self, state: State) -> dict:
        response = self.records.not_found_reply(state["entities"], self.as_of)
        return {"result": self._fixed(state, response), "path": ["not_found"]}

    def clarify(self, state: State) -> dict:
        number, vendors = next(iter(state["entities"].ambiguous_numbers.items()))
        options = f"{', '.join(vendors[:-1])} or {vendors[-1]}"
        response = AssistantResponse(
            answerability=Answerability.CLARIFY,
            answer=f"Invoice number {number} is used by more than one vendor in your records.",
            as_of=self.as_of,
            clarifying_question=f"Which vendor's invoice {number} do you mean: {options}?",
        )
        return {"result": self._fixed(state, response), "path": ["clarify"]}

    def _tool_loop(self, llm: LLM, messages: list[Message]) -> LLMResult:
        return llm.complete_with_tools(self.system, messages, self.tools,
                                       lambda name, args: run_tool(self.store, name, args), MAX_TOOL_CALLS)

    def answer_with_tools(self, state: State) -> dict:
        messages = _history(state["history"], state["question"], None, self.dialogue_store, self.as_of)
        return {"result": self._tool_loop(state["llm"], messages), "path": ["answer"]}

    def verify_evidence(self, state: State) -> dict:
        result = state["result"]
        asked = [t.user for t in state["history"]] + [state["question"]]
        bad = self.records.unsupported(result.text, asked, [c.result for c in result.tool_calls],
                                       [c.args for c in result.tool_calls])
        if bad is None and not state.get("retried"):
            # Nothing to check: the reply is passed on and fails the contract as it would in C3.
            return {"passed": True, "path": ["verify:skipped"]}
        if bad is None:
            bad = ["a reply that is not one JSON object"]
        if not bad:
            return {"passed": True, "path": ["verify:ok"]}
        draft = {"reply": mask_numbers(result.text), "unsupported": bad, "tool_calls": len(result.tool_calls)}
        return {"passed": False, "unsupported": bad, "rejected_drafts": [draft], "path": ["verify:fail"]}

    def retry(self, state: State) -> dict:
        first = state["result"]
        correction = self.retry_template.replace("{items}", "\n".join(f"- {i}" for i in state["unsupported"]))
        messages = _history(state["history"], state["question"], None, self.dialogue_store, self.as_of)
        messages += [Message("model", first.text), Message("user", correction)]
        second = self._tool_loop(state["llm"], messages)
        merged = LLMResult(
            text=second.text, model=second.model, error=second.error,
            tool_calls=first.tool_calls + second.tool_calls,
            input_tokens=first.input_tokens + second.input_tokens,
            output_tokens=first.output_tokens + second.output_tokens,
            latency_ms=first.latency_ms + second.latency_ms,
        )
        return {"result": merged, "retried": True, "path": ["retry"]}

    def abstain(self, state: State) -> dict:
        response = AssistantResponse(
            answerability=Answerability.ABSTAIN,
            answer="I could not confirm every number and date in my answer against your records, so I am not stating it.",
            as_of=self.as_of,
            next_step="Ask about one invoice number or vendor, or check the source documents.",
        )
        result = state["result"]
        replaced = LLMResult(
            text=response.model_dump_json(), model=result.model, error=result.error, tool_calls=result.tool_calls,
            input_tokens=result.input_tokens, output_tokens=result.output_tokens, latency_ms=result.latency_ms,
        )
        return {"result": replaced, "path": ["abstain"]}

    # ------------------------------------------------------------ interface

    def answer(self, llm: LLM, history: list[Turn], question: str) -> ConfigOutput:
        started = time.monotonic()
        state = self.graph.invoke({"llm": llm, "history": list(history), "question": question})
        result = state["result"]
        if state["path"][-1] in ("not_found", "clarify"):
            result.latency_ms = int((time.monotonic() - started) * 1000)
        context = [{"tool": c.name, "args": c.args, "result": c.result[:2000]} for c in result.tool_calls]
        entry: dict = {"workflow_path": state["path"]}
        if state.get("unsupported"):
            entry["unsupported"] = list(dict.fromkeys(state["unsupported"]))
        if state.get("retried"):
            entry["retry_prompt_version"] = self.retry_version
        if state.get("rejected_drafts"):
            entry["rejected_drafts"] = state["rejected_drafts"]
        return ConfigOutput(result, context + [entry], self.known)
