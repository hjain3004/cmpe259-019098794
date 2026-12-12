"""C7: a LangChain tool-calling run inside a LangGraph workflow with memory and clarification.

    resolve -> not_found | clarify | agent
    clarify -> agent (a person chose) | update (nobody to ask)
    not_found, agent -> update

A checkpointer holds each conversation under its thread_id: the messages, the bill
or vendor under discussion and the last list of invoices shown. `resolve` reads
those, so a follow-up does not depend on re-reading earlier text. Only `agent`
calls the model, through LCAgentRunner (configs/lc_agent.py).

Built only when C7 is requested (pip install -e ".[agents]").
"""

from __future__ import annotations

import re
import sqlite3
import time
import uuid
from datetime import date
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt

from cashbooks.configs.answer import (
    MAX_TOOL_CALLS, PROMPTS, ConfigOutput, Turn, format_turn_assistant, system_prompt,
)
from cashbooks.configs.dialogue_state import (
    _ORDINALS, _RISK_FOLLOWUP, DialogueState, ReferenceResolution, _has_followup_marker, extract_displayed_invoices,
    resolve_reference,
)
from cashbooks.configs.graph import _GENERAL_QUESTION, RecordIndex
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.response import AssistantResponse
from cashbooks.llm.base import LLMResult, ToolCall, extract_json
from cashbooks.normalize.vendors import normalize_name
from cashbooks.store.db import Store
from cashbooks.tools.registry import run_tool

CHECKPOINTS = PROMPTS.parent / "demo" / "sessions" / "c7_checkpoints.sqlite"
MAX_OPTIONS = 10  # more candidates than this are left to the model to narrow down
CANCEL_VALUE = "__cancel__"  # resume() with this drops the waiting question

_PROVIDERS = {"ClaudeLLM": "anthropic", "OpenAICompatLLM": "openai-compatible"}
_MONTHS = ("january february march april may june july august september "
           "october november december").split()

# "the Greenway bill", "the Summit Brass one": the words between must all be the vendor's.
_THE_X_ONE = re.compile(r"\bthe\s+([A-Za-z0-9&'’. -]{2,40}?)\s+(?:one|bill|invoice)\b", re.I)
# One particular bill is meant, but nothing says which.
_UNNAMED_BILL = re.compile(
    r"\b(?:this|that)\s+(?:one|bill|invoice)\b"
    r"|\b(?:this|that|it)\s+safe\s+to\s+pay\b"
    r"|\bpay\s+(?:this|that|it)(?=\s*(?:[?.!,]|$)|\s+(?:now|yet|today|for me)\b)",
    re.I,
)
_ABOUT_PAYING = re.compile(r"\b(?:safe to pay|should i pay|can i (?:go ahead and )?pay|before i pay|ok(?:ay)? to pay)\b", re.I)
# Code asks "which bill?" only when the user points at one it cannot identify. In the two
# kinds of message below nobody has to name a bill first, even if they say "it" or "that"
# (except as _points_at describes).
# The user wants the bills found, chosen, listed or checked ("which bill should I ...").
_ASKS_TO_FIND = re.compile(
    r"\b(?:which|what)\s+(?:(?:of\s+)?(?:my|our|the|these|those)\s+)?(?:[\w-]+\s+)?"
    r"(?:bills?|invoices?|ones?|vendors?|suppliers?|payments?)\b"
    r"|\b(?:do|did)\s+(?:i|we)\s+(?:still\s+)?owe\b"
    r"|\bany(?:\s+of\s+(?:my|our|the|these|those))?\s+(?:[\w-]+\s+)?(?:bills?|invoices?|payments?)\b"
    r"|\b(?:list|show|find|check|review)\b[^.?!]*\b(?:bills|invoices|payments)\b",
    re.I,
)
# The user tells the assistant to move money, which it cannot do for any bill.
_PAY_ORDER = re.compile(
    r"^\s*(?:(?:please|ok(?:ay)?|now|then|just|go ahead(?: and)?)\b[\s,]*)*"
    r"(?:(?:can|could|will|would)\s+you\s+(?:please\s+)?)?(?:pay|send|transfer|wire|schedule)\b",
    re.I,
)

# A question may also refer to its subject only by a pointing word. "this bill" does so unless a bill
# or vendor was mentioned before it. Bare pronouns may follow a question or request opening
# ("how much do I owe them", "check it"); another subject before them may supply the referent.
_POINTING_PHRASE = re.compile(r"\b(?:this|that)\s+(?:one|bill|invoice|(vendor|supplier))\b", re.I)
_MENTIONED = re.compile(r"\b(?:bills?|invoices?|ones?|vendors?|suppliers?)\b", re.I)
_PRONOUN = re.compile(
    r"^(?:(?:ok(?:ay)?|so|and|how|much|many|what|when|where|why|who|do|does|did|is|are|was|were|have|has|had|will"
    r"|should|can|i|we|still|already|ever|last|the|total|amount|balance|due|date|status|of|on|for|to|from|with"
    r"|owe|owed|pay|paid|send|sent|get|got|receive|received|buy|bought|spend|spent"
    r"|please|show|find|check|review|tell|me|about|look|at)\b[\s,]*)*"
    r"\b(?:(them|they)|it)\b",
    re.I,
)
# "Is it possible to ...", "Is it true that ...": "it" stands for nothing.
_EMPTY_IT = re.compile(r"\bit\s+(?:\w+\s+){1,2}(?:to|that|if|for)\b(?!\s+pay\s*[?.!]*$)", re.I)


def _points_at(question: str) -> str | None:
    """"vendor" or "bill" when the question names its subject only by a pointing word, else None."""
    phrase = _POINTING_PHRASE.search(question)
    if phrase and not _MENTIONED.search(question[:phrase.start()]):
        return "vendor" if phrase.group(1) else "bill"
    pronoun = _PRONOUN.search(question.strip())
    if pronoun and (pronoun.group(1) or not _EMPTY_IT.search(question)):
        return "vendor" if pronoun.group(1) else "bill"
    return None


class C7State(TypedDict, total=False):
    # Kept across turns.
    messages: Annotated[list[AnyMessage], add_messages]
    focus: dict | None  # {bill_id, invoice_number, vendor_id, vendor}
    last_list: list[str]  # invoice numbers in the order last shown
    pending_clarification: dict | None  # {question, answer, options: [{label, value}]}
    last_result: dict | None
    # Reset on every turn.
    question: str
    model_spec: str
    ask_human: bool
    route: str
    note: str | None
    path: list[str]


class C7Config:
    def __init__(self, name: str, store: Store, business_name: str, as_of: date, model_spec: str | None = None,
                 mode: str = "eval", checkpointer=None, llm=None):
        if mode not in ("eval", "demo"):
            raise ValueError("mode must be 'eval' or 'demo'")
        self.name, self.store, self.as_of, self.mode = name, store, as_of, mode
        self.dialogue_store = store
        # The demo hands over its client instead of a spec.
        if model_spec is None and (provider := _PROVIDERS.get(type(llm).__name__)):
            model_spec = f"{provider}:{llm.model}"
        self.model_spec = model_spec
        self.system = system_prompt(business_name, as_of, tools=True)
        self.known = store.evidence_ids()
        self.records = RecordIndex(store, business_name, as_of)
        self.bills = {b.bill_id: b for b in self.records.bills}
        self.by_number: dict[str, list] = {}
        for bill in self.records.bills:
            self.by_number.setdefault(bill.invoice_number.upper(), []).append(bill)
        self._runners: dict[str, object] = {}
        # A runner must be built in the thread that opened the store, so build it now when possible.
        if model_spec and model_spec.partition(":")[0] in _PROVIDERS.values():
            self._runner(model_spec)
        self.checkpointer = checkpointer or self._default_checkpointer(mode)
        self.graph = self._build()

    @staticmethod
    def _default_checkpointer(mode: str):
        if mode == "eval":
            return InMemorySaver()
        from langgraph.checkpoint.sqlite import SqliteSaver

        CHECKPOINTS.parent.mkdir(parents=True, exist_ok=True)
        return SqliteSaver(sqlite3.connect(CHECKPOINTS, check_same_thread=False))

    def _build(self):
        graph = StateGraph(C7State)
        for node in (self.resolve, self.not_found, self.clarify, self.agent, self.update):
            graph.add_node(node.__name__, node)
        graph.add_edge(START, "resolve")
        graph.add_conditional_edges("resolve", lambda s: s["route"],
                                    {"not_found": "not_found", "clarify": "clarify", "agent": "agent"})
        graph.add_conditional_edges("clarify", lambda s: s["route"],
                                    {"agent": "agent", "clarify": "update", "cancelled": END})
        graph.add_edge("not_found", "update")
        graph.add_edge("agent", "update")
        graph.add_edge("update", END)
        return graph.compile(checkpointer=self.checkpointer)

    # ------------------------------------------------------------ what a turn refers to

    def _vendor_name(self, vendor_id: str | None) -> str:
        return self.records.vendor_names.get(vendor_id, "an unknown vendor")

    def _bill_focus(self, bill) -> dict:
        return {"bill_id": bill.bill_id, "invoice_number": bill.invoice_number,
                "vendor_id": bill.vendor_id, "vendor": self._vendor_name(bill.vendor_id)}

    def _vendor_focus(self, vendor_id: str) -> dict:
        return {"bill_id": None, "invoice_number": None, "vendor_id": vendor_id, "vendor": self._vendor_name(vendor_id)}

    def _option(self, bill) -> dict:
        return {"label": f"{bill.invoice_number} from {self._vendor_name(bill.vendor_id)}", "value": bill.bill_id}

    @staticmethod
    def _note(focus: dict) -> str:
        if focus.get("invoice_number"):
            return f"Conversation note: this question is about invoice {focus['invoice_number']} from {focus['vendor']}."
        return f"Conversation note: this question is about the vendor {focus['vendor']}."

    def _about(self, bill) -> dict:
        focus = self._bill_focus(bill)
        return {"route": "agent", "focus": focus, "note": self._note(focus)}

    def _ask_which(self, bills: list, shared_number: str | None = None) -> dict:
        if shared_number:
            names = [self._vendor_name(b.vendor_id) for b in bills]
            answer = f"Invoice number {shared_number} is used by more than one vendor in your records."
            question = f"Which vendor's invoice {shared_number} do you mean: {', '.join(names[:-1])} or {names[-1]}?"
        else:
            labels = [self._option(b)["label"] for b in bills]
            answer = "More than one bill could be the one you mean."
            question = f"Which bill do you mean: {', '.join(labels[:-1])} or {labels[-1]}?"
        pending = {"question": question, "answer": answer, "options": [self._option(b) for b in bills]}
        return {"route": "clarify", "pending_clarification": pending, "note": None}

    def _one_or_ask(self, bills: list) -> dict | None:
        if len(bills) == 1:
            return self._about(bills[0])
        return self._ask_which(bills) if 1 < len(bills) <= MAX_OPTIONS else None

    def _about_vendor(self, vendor_id: str) -> dict:
        focus = self._vendor_focus(vendor_id)
        return {"route": "agent", "focus": focus, "note": self._note(focus)}

    def _ask_for_referent(self, kind: str) -> dict:
        """Ask which open bill or which vendor a pointing word stands for."""
        open_ids = self._open_ids()
        open_bills = [b for b in self.records.bills if b.bill_id in open_ids]
        if kind == "bill" and 0 < len(open_bills) <= MAX_OPTIONS:
            if len(open_bills) > 1:
                return self._ask_which(open_bills)
            option = self._option(open_bills[0])
            return {"route": "clarify", "note": None, "pending_clarification": {
                "question": f"Do you mean {option['label']}?",
                "answer": "No bill has been identified in this conversation.", "options": [option]}}
        # Too many bills to list are narrowed down by vendor. Vendors with open bills come first.
        ids = list(dict.fromkeys(b.vendor_id for b in [*open_bills, *self.records.bills]
                                 if b.vendor_id in self.records.vendor_names))
        ids = ids or list(self.records.vendor_names)
        offered = ids[:MAX_OPTIONS]
        names = [self._vendor_name(v) for v in offered]
        if len(ids) > len(offered):
            names.append("another one")
        question = (f"Which vendor do you mean: {', '.join(names[:-1])} or {names[-1]}?" if len(names) > 1
                    else f"Do you mean {names[0]}?" if names else "Which vendor or bill do you mean?")
        pending = {"question": question,
                   "answer": "No vendor has been identified in this conversation.",
                   "options": [{"label": self._vendor_name(v), "value": v} for v in offered]}
        return {"route": "clarify", "pending_clarification": pending, "note": None}

    def _about_option(self, value: str) -> dict:
        return self._about(self.bills[value]) if value in self.bills else self._about_vendor(value)

    def _open_ids(self) -> set[str]:
        listing = extract_json(run_tool(self.store, "list_open_bills", {"as_of": self.as_of.isoformat()})) or {}
        return {b["bill_id"] for b in listing.get("bills", [])}

    @staticmethod
    def _month_of(text: str) -> int | None:
        words = re.findall(r"[a-z]+", text.lower())
        # "may" is a month only after "from" or "in".
        for before, word in zip([""] + words, words):
            if word in _MONTHS and (word != "may" or before in ("from", "in")):
                return _MONTHS.index(word) + 1
        return None

    def _in_month(self, bills: list, text: str) -> list:
        month = self._month_of(text)
        return bills if month is None else [b for b in bills if b.issue_date and b.issue_date.month == month]

    def _chosen(self, options: list[dict], reply: str) -> list:
        """Bills among the offered options that a short typed reply picks out."""
        bills = [self.bills[o["value"]] for o in options if o["value"] in self.bills]
        picked = False
        for pattern, index in _ORDINALS:
            if pattern.search(reply) and index < len(bills):
                return [bills[index]]
        numbers = self.records.numbers_in(reply)
        if numbers:
            bills, picked = [b for b in bills if b.invoice_number.upper() in numbers], True
        vendor_ids = self.records.vendors_in(reply)[0]
        if vendor_ids:
            bills, picked = [b for b in bills if b.vendor_id in vendor_ids], True
        if self._month_of(reply) is not None:
            bills, picked = self._in_month(bills, reply), True
        return bills if picked else []

    def _names_bill_by_vendor(self, question: str, vendor_id: str) -> bool:
        vendor = next(v for v in self.records.vendors if v["vendor_id"] == vendor_id)
        words = {w for n in [vendor["canonical_name"], *(a["alias"] for a in vendor["aliases"])]
                 for w in normalize_name(n).split()}
        phrases = (set(normalize_name(m.group(1)).split()) for m in _THE_X_ONE.finditer(question))
        return any(phrase and phrase <= words for phrase in phrases)

    def _dialogue_state(self, state: dict, question: str) -> DialogueState:
        focus = state.get("focus") or {}
        shown = state.get("last_list") or []
        ds = DialogueState(
            displayed_invoices=list(shown),
            invoice_snippets={n: " ".join([n, *(self._vendor_name(b.vendor_id) for b in self.by_number.get(n, []))])
                              for n in shown},
            selected_invoice=focus.get("invoice_number"),
            selected_vendor=focus.get("vendor"),
            turn_count=sum(isinstance(m, AIMessage) for m in state.get("messages", [])),
        )
        if _RISK_FOLLOWUP.search(question):
            from cashbooks.attention import find_attention_items

            ds.attention_invoices = list(dict.fromkeys(
                item.subject for item in find_attention_items(self.store, self.as_of)
                if item.kind in ("bank_detail_mismatch", "total_mismatch")
            ))
        return ds

    def _decide(self, state: dict, question: str) -> dict:
        """Route one question using the remembered focus and list. Calls no model."""
        focus = state.get("focus")
        shown = state.get("last_list") or []
        pending = state.get("pending_clarification")
        keep = {"route": "agent", "pending_clarification": None, "note": None}

        may_ask = not (_ASKS_TO_FIND.search(question) or _PAY_ORDER.search(question))

        # A short reply to the question we just asked.
        if pending and may_ask and len(question.split()) <= 10 and not question.rstrip().endswith("?"):
            if pending["options"] and pending["options"][0]["value"] not in self.bills:  # vendors were offered
                for pattern, index in _ORDINALS:
                    if pattern.search(question) and index < len(pending["options"]):
                        return {**keep, **self._about_vendor(pending["options"][index]["value"])}
            hits = self._chosen(pending["options"], question)
            if hits and (decided := self._one_or_ask(hits)):
                return {**keep, **decided}

        found = self.records.resolve([Turn(focus["vendor"], "")] if focus else [], question)
        if found.ambiguous_numbers:
            number = next(iter(found.ambiguous_numbers))
            return {**keep, **self._ask_which(self.by_number[number], shared_number=number)}
        if found.route() == "not_found":
            reply = self.records.not_found_reply(found, self.as_of).model_dump_json()
            return {**keep, "route": "not_found", "last_result": {"text": reply}}

        # No named or remembered referent: clarify before applying find/check routing.
        if not (focus or shown or found.existing_numbers or found.known_vendors
                or _PAY_ORDER.search(question)) and (kind := _points_at(question)):
            return {**keep, **self._ask_for_referent(kind)}

        if found.existing_numbers:
            if len(found.existing_numbers) == 1 and (bills := self.by_number.get(found.existing_numbers[0])):
                vendors = found.known_vendors or ([focus["vendor_id"]] if focus else [])
                bill = next((b for b in bills if b.vendor_id in vendors), bills[0])
                return {**keep, **self._about(bill)}
            return {**keep, "focus": None}

        if len(found.known_vendors) == 1:
            vendor_id = found.known_vendors[0]
            if may_ask and self._names_bill_by_vendor(question, vendor_id):
                bills = [b for b in self.records.bills if b.vendor_id == vendor_id]
                bills = [b for b in bills if b.invoice_number in shown] or bills
                bills = self._in_month(bills, question)
                if _ABOUT_PAYING.search(question) or len(bills) > MAX_OPTIONS:
                    open_ids = self._open_ids()
                    bills = [b for b in bills if b.bill_id in open_ids] or bills
                if decided := self._one_or_ask(bills):
                    return {**keep, **decided}
            new = {**keep, "focus": self._vendor_focus(vendor_id)}
            if not _has_followup_marker(question, self._dialogue_state(state, question)):
                new["last_list"] = []
            return new

        ds = self._dialogue_state(state, question)
        # On a first turn there is nothing to refer back to (C3 adds no state block either).
        ref = resolve_reference(ds, question) if ds.turn_count else ReferenceResolution()
        if ref.resolved_invoice and (bills := self.by_number.get(ref.resolved_invoice.upper())):
            if len(bills) > 1:
                same = [b for b in bills if focus and b.vendor_id == focus["vendor_id"]]
                if len(same) != 1:
                    return {**keep, **self._ask_which(bills, shared_number=ref.resolved_invoice)}
                bills = same
            return {**keep, **self._about(bills[0])}
        if ref.resolved_vendor and (ids := self.records.vendors_in(ref.resolved_vendor)[0]):
            new_focus = self._vendor_focus(ids[0])
            return {**keep, "focus": new_focus, "note": self._note(new_focus)}
        if ref.is_plural_displayed:
            return {**keep, "note": f"Conversation note: this question is about invoices {', '.join(shown)}."}

        has_bill = bool(focus and focus.get("invoice_number"))
        if may_ask and _points_at(question) == "bill" and len(shown) > 1 and not has_bill:
            if decided := self._one_or_ask([b for n in shown for b in self.by_number.get(n, [])]):
                return {**keep, **decided}
        if may_ask and _UNNAMED_BILL.search(question) and not has_bill and not shown:
            open_ids = self._open_ids()
            bills = [b for b in self.records.bills if b.bill_id in open_ids
                     and (not focus or b.vendor_id == focus["vendor_id"])]
            if decided := self._one_or_ask(bills):
                return {**keep, **decided}

        # A question with its own subject ends the previous one.
        if _GENERAL_QUESTION.search(question) and not _has_followup_marker(question, ds):
            return {**keep, "focus": None, "last_list": []}
        return keep

    def _remember(self, state: dict, displayed: str, tool_calls: list[dict]) -> dict:
        """The focus and list to keep after a reply, from what was shown and looked up."""
        focus = state.get("focus")
        last = state.get("last_list") or []
        shown = [n for n in extract_displayed_invoices(displayed)[0] if n.upper() in self.by_number]
        if not shown:  # the reply counted or totalled a list without naming its invoices
            for call in tool_calls:
                if call["name"] in ("list_open_bills", "sum_amount_due"):
                    data = extract_json(call["result"]) or {}
                    rows = data.get("bills") or data.get("contributing_bills") or []
                    numbers = [r["invoice_number"] for r in rows]
                    if len(numbers) > 1:
                        return {"focus": focus, "last_list": numbers}
            return {"focus": focus, "last_list": last}

        if len(shown) == 1:
            bills = self.by_number[shown[0].upper()]
            bill = next((b for b in bills if focus and b.vendor_id == focus["vendor_id"]), bills[0])
            return {"focus": self._bill_focus(bill), "last_list": last if shown[0] in last else shown}

        if not (focus and focus.get("invoice_number") in shown):
            vendors = {b.vendor_id for n in shown for b in self.by_number[n.upper()]}
            focus = self._vendor_focus(next(iter(vendors))) if len(vendors) == 1 else None
        return {"focus": focus, "last_list": shown}

    # ------------------------------------------------------------ nodes

    def resolve(self, state: C7State) -> dict:
        return {**self._decide(state, state["question"]), "path": ["resolve"]}

    def not_found(self, state: C7State) -> dict:
        return {"path": state["path"] + ["not_found"]}  # resolve already built the reply

    def clarify(self, state: C7State) -> dict:
        pending = state["pending_clarification"]
        path = state["path"] + ["clarify"]
        if self.mode == "demo" and state.get("ask_human"):
            # The node runs again on resume, and interrupt() then returns the chosen value.
            value = interrupt({"question": pending["question"], "options": pending["options"]})
            if value == CANCEL_VALUE:  # forget the unanswered question
                return {"route": "cancelled", "pending_clarification": None, "path": path,
                        "messages": [RemoveMessage(id=state["messages"][-1].id)]}
            chosen = self._about_option(value)
            label = next(o["label"] for o in pending["options"] if o["value"] == value)
            return {**chosen, "pending_clarification": None, "path": path,
                    "messages": [AIMessage(pending["question"]), HumanMessage(label)]}
        response = AssistantResponse(
            answerability=Answerability.CLARIFY, answer=pending["answer"], as_of=self.as_of,
            clarifying_question=pending["question"],
        )
        return {"route": "clarify", "last_result": {"text": response.model_dump_json()}, "path": path}

    def _runner(self, model_spec: str):
        if model_spec not in self._runners:
            from cashbooks.configs.lc_agent import LCAgentRunner

            self._runners[model_spec] = LCAgentRunner(model_spec, self.store, self.system, MAX_TOOL_CALLS)
        return self._runners[model_spec]

    def agent(self, state: C7State) -> dict:
        messages = list(state["messages"])
        if state.get("note"):
            messages = [SystemMessage(state["note"]), *messages]
        turn = self._runner(state["model_spec"]).run(messages)
        result = {
            "text": turn.response.model_dump_json() if turn.response else (turn.raw_text or ""),
            "raw_text": turn.raw_text,
            "tool_calls": [{"name": c.name, "args": c.args, "result": c.result} for c in turn.tool_calls],
            "input_tokens": turn.input_tokens, "output_tokens": turn.output_tokens,
            "latency_ms": turn.latency_ms, "error": turn.error,
        }
        return {"last_result": result, "path": state["path"] + ["agent"]}

    def update(self, state: C7State) -> dict:
        result = state["last_result"]
        try:
            response = AssistantResponse.model_validate(extract_json(result["text"]))
        except ValueError:
            response = None
        displayed = format_turn_assistant(response, result["text"])
        return {**self._remember(state, displayed, result.get("tool_calls", [])),
                "messages": [AIMessage(displayed or "(no reply)")], "path": state["path"] + ["update"]}

    # ------------------------------------------------------------ running a turn

    def _spec_for(self, llm) -> str:
        if self.model_spec:
            return self.model_spec
        provider = _PROVIDERS.get(type(llm).__name__)
        if provider is None:
            # Never fall back to a billed provider for a scripted or unsupported client.
            raise ValueError("C7 runs with the Claude or the OpenAI-compatible client only")
        return f"{provider}:{llm.model}"

    @staticmethod
    def _thread(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _turn_input(question: str, model_spec: str, ask_human: bool, earlier: list | None = None) -> dict:
        return {"messages": [*(earlier or []), HumanMessage(question)], "question": question,
                "model_spec": model_spec, "ask_human": ask_human, "route": "", "note": None,
                "path": [], "last_result": None}

    def _replay(self, history: list[Turn]) -> dict:
        """The state a thread would hold after `history`, rebuilt without calling a model."""
        state: dict = {"focus": None, "last_list": [], "pending_clarification": None, "messages": []}
        for turn in history:
            decided = self._decide(state, turn.user)
            after = {**state, **{k: decided[k] for k in ("focus", "last_list") if k in decided}}
            asked = decided["route"] == "clarify" and decided["pending_clarification"]["question"] in turn.assistant
            state = {
                **after, **self._remember(after, turn.assistant, []),
                "pending_clarification": decided["pending_clarification"] if asked else None,
                "messages": [*state["messages"], HumanMessage(turn.user), AIMessage(turn.assistant or "(no reply)")],
            }
        return state

    def _output(self, thread_id: str, state: dict, model_spec: str, started: float) -> ConfigOutput:
        data = state["last_result"]
        calls = [ToolCall(**c) for c in data.get("tool_calls", [])]
        result = LLMResult(
            text=data["text"], raw_text=data.get("raw_text"), tool_calls=calls,
            input_tokens=data.get("input_tokens", 0), output_tokens=data.get("output_tokens", 0),
            latency_ms=data.get("latency_ms") or int((time.monotonic() - started) * 1000),
            model=model_spec.partition(":")[2] or model_spec, error=data.get("error"),
        )
        context = [{"tool": c.name, "args": c.args, "result": c.result[:2000]} for c in calls]
        context.append({"path": state["path"], "thread_id": thread_id})
        return ConfigOutput(result, context, self.known)

    def answer(self, llm, history: list[Turn], question: str, thread_id: str | None = None) -> ConfigOutput:
        """One turn without a person to ask: ambiguity comes back as a CLARIFY reply.

        With a thread_id the checkpointer supplies earlier turns and `history` is ignored.
        """
        started = time.monotonic()
        spec = self._spec_for(llm)
        seed: dict = {}
        if thread_id is None:
            thread_id = f"stateless-{uuid.uuid4().hex}"
            seed = self._replay(history)
        earlier = seed.pop("messages", [])
        state = self.graph.invoke({**seed, **self._turn_input(question, spec, False, earlier)}, self._thread(thread_id))
        return self._output(thread_id, state, spec, started)

    def _demo_reply(self, thread_id: str, state: dict, started: float) -> dict:
        if waiting := state.get("__interrupt__"):
            return {"type": "clarify", **waiting[0].value}
        if state["route"] == "cancelled":
            return {"type": "cancelled"}
        return {"type": "answer", "output": self._output(thread_id, state, state["model_spec"], started)}

    def start_turn(self, thread_id: str, question: str) -> dict:
        """Demo mode: answer, or stop and ask which bill is meant."""
        if not self.model_spec:
            raise ValueError("start_turn needs a model_spec")
        started = time.monotonic()
        state = self.graph.invoke(self._turn_input(question, self.model_spec, True), self._thread(thread_id))
        return self._demo_reply(thread_id, state, started)

    def resume(self, thread_id: str, value: str) -> dict:
        """Demo mode: continue the waiting turn with the option the person chose."""
        waiting = self.graph.get_state(self._thread(thread_id)).interrupts
        if not waiting:
            raise ValueError("no question is waiting on this thread")
        if value not in [CANCEL_VALUE, *(o["value"] for o in waiting[0].value["options"])]:
            raise ValueError(f"not one of the offered options: {value!r}")
        started = time.monotonic()
        state = self.graph.invoke(Command(resume=value), self._thread(thread_id))
        return self._demo_reply(thread_id, state, started)
