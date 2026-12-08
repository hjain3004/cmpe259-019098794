"""Tests for the owner-first demo UI helpers, attention cards, badges, and boundaries."""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from datetime import date
from pathlib import Path

import pytest

from cashbooks.attention import find_attention_items
from cashbooks.contracts.common import Answerability, PaymentState
from cashbooks.demo.session import ChatTurnResult, ResolvedCitation, ToolTrace
from cashbooks.demo.web import (
    CONFIGS,
    PROJECT,
    QUESTIONS,
    RESPONSE_BADGES,
    bill_status_badge,
    format_date_owner,
    format_header_date,
    format_money_owner,
    make_server,
    present_result,
    DemoService,
)

_LEAK_RE = re.compile(
    r"(?:\b(?:span|vh|msg)_[A-Za-z0-9_-]+\b|\btxn_\d+\b|"
    r"\b(?:list_open_bills|get_bill_status|match_payments|sum_amount_due|"
    r"compare_vendor_payment_details|summarize_purchases|get_source_evidence)\b|\{)"
)
_ALLOWED_STATUSES = {"Paid", "Partly paid?", "Unpaid", "Overdue", "Check before paying"}


def test_status_and_response_badge_mapping():
    assert RESPONSE_BADGES["WARN"] == "Heads up"
    assert RESPONSE_BADGES["CLARIFY"] == "I need one detail"
    assert RESPONSE_BADGES["ABSTAIN"] == "I can't tell from your records"
    assert RESPONSE_BADGES["ANSWER"] == ""

    assert bill_status_badge(PaymentState.PAID) == "Paid"
    assert bill_status_badge(PaymentState.OVERPAID) == "Paid"
    assert bill_status_badge(PaymentState.PARTIAL) == "Partly paid?"
    assert bill_status_badge(PaymentState.UNPAID, overdue=False) == "Unpaid"
    assert bill_status_badge(PaymentState.UNPAID, overdue=True) == "Overdue"
    assert bill_status_badge(PaymentState.UNPAID, needs_check=True) == "Check before paying"

    assert format_money_owner("1073.25", "USD") == "$1,073.25"
    assert format_date_owner("2026-10-01") == "Oct 1"
    assert format_header_date("2026-09-24") == "24 Sep 2026"

    for kind, expected_badge in RESPONSE_BADGES.items():
        if kind == "ERROR":
            res = ChatTurnResult(config_name="C3", response=None, parse_error="err")
        else:
            res = ChatTurnResult(
                config_name="C3",
                response=object(),
                answerability=Answerability(kind),
                answer="Sample text.",
            )
        assert present_result(res, "rehearsal")["badge"] == expected_badge


@pytest.mark.skipif(
    not (PROJECT / "data/dev/cafe_01/extracted.sqlite").is_file(),
    reason="cafe_01 extracted.sqlite required",
)
def test_attention_panel_matches_attention_py_and_hides_ids_in_owner_fields():
    svc = DemoService(mode="rehearsal")
    meta = svc.metadata()
    assert meta["business"] == "Ember & Oat Cafe"
    assert meta["as_of"] == "2026-09-24"
    assert meta["as_of_display"] == "24 Sep 2026"

    groups = meta["attention"]
    assert [g["title"] for g in groups] == ["Overdue", "Due soon", "Check before paying", "Possible money back"]

    by_title = {g["title"]: g["cards"] for g in groups}
    assert {c["invoice"] for c in by_title["Overdue"]} == {"GP-221", "GP-228"}
    assert {c["invoice"] for c in by_title["Due soon"]} == {"NS-1062"}
    assert {c["invoice"] for c in by_title["Check before paying"]} == {"BW-771", "GP-228"}
    assert {c["invoice"] for c in by_title["Possible money back"]} == {"NS-1031"}

    # Confirm attention.py was used as underlying source (all grouped invoices appear in attention_items / open bills)
    ext_store, gold_store, _ = svc._stores_for_session(None)
    raw_items = find_attention_items(ext_store or gold_store, date(2026, 9, 24))
    raw_subjects = {it.subject.split(":")[0] for it in raw_items}
    assert {"GP-221", "GP-228", "BW-771", "NS-1031"} <= raw_subjects

    for grp in groups:
        for card in grp["cards"]:
            assert card["status"] in _ALLOWED_STATUSES
            assert card["amount"].startswith("$")
            for visible_field in (card["vendor"], card["invoice"], card["amount"], card["status"], card["summary"]):
                assert not _LEAK_RE.search(visible_field), f"leaked technical token in owner card: {visible_field}"
            assert card["proof"] and card["proof"]["evidence_id"]


@pytest.mark.skipif(
    not (PROJECT / "data/dev/cafe_01/extracted.sqlite").is_file(),
    reason="cafe_01 extracted.sqlite required",
)
@pytest.mark.parametrize("config", ["C0", "C1", "C3", "C6"])
def test_rehearsal_answers_every_suggested_question(config):
    if config == "C6":
        pytest.importorskip("langgraph")
    svc = DemoService(mode="rehearsal")
    for suggestion in QUESTIONS:
        sid = svc.create(config)
        try:
            for text in filter(None, (suggestion["question"], suggestion.get("followup"))):
                card = svc.ask(sid, text)
                assert card["kind"] in ("ANSWER", "WARN", "CLARIFY"), (text, card["kind"])
                assert "offline rehearsal" not in json.dumps(card), text
        finally:
            svc.discard(sid)


def test_questions_and_static_assets_contract():
    q_texts = [q["question"] for q in QUESTIONS]
    assert q_texts == [
        "Is this bill safe to pay?",
        "How much do I still owe Northside Supplies?",
        "Which bills do I need to pay this week?",
        "Did I accidentally pay any bill twice?",
        "BeanWorks says they changed their bank account. Should I be worried?",
    ]
    assert [q["title"] for q in QUESTIONS] == [
        "Should I pay this?", "What I owe", "Due soon", "Paid twice?", "Bank details changed",
    ]
    assert [q.get("followup") for q in QUESTIONS] == ["The one from BeanWorks.", None, None, None, None]
    assert list(CONFIGS.keys()) == ["C3", "C0", "C1", "C2", "C4", "C5", "C6", "C7"]

    index_html = (PROJECT / "demo/web/index.html").read_text(encoding="utf-8")
    app_js = (PROJECT / "demo/web/app.js").read_text(encoding="utf-8")

    assert "Rehearsal: scripted, offline" in index_html
    assert "I only read your records. I can't pay, email or change anything." in index_html
    assert '<details id="behind-the-scenes" class="behind-scenes">' in index_html
    assert '<details id="behind-the-scenes" class="behind-scenes" open' not in index_html
    assert 'id="config-select"' in index_html
    assert "How CashBooks got this answer" in index_html
    assert "Behind the scenes" not in index_html
    assert "Today's date in this demo" in index_html
    assert "Answer method (for comparison)" in index_html
    assert "renderBehindTheScenesTrace" in app_js
    assert "See proof" in app_js


def test_first_time_visitor_help_is_on_the_page():
    page = " ".join((PROJECT / "demo/web/index.html").read_text(encoding="utf-8").split())
    app_js = (PROJECT / "demo/web/app.js").read_text(encoding="utf-8")
    for text in (
        "Welcome to CashBooks",
        "You are the owner of Ember &amp; Oat, a small café. Today is September 24, 2026.",
        "How this works",
        "It only reads and explains.",
        "Your records: supplier bills, emails and texts, bank statement.",
        "e.g. Have I already paid Northside this month?",
        "Ask a question, then tap 'Supporting proof' under the answer to see the original document here.",
        "Different methods answer the same question in different ways; switching starts a new conversation.",
    ):
        assert text in page, text
    for text in (
        "Here's what your records show.",
        "Your question could mean more than one bill, so it asks which one.",
        "The records don't contain the answer, so it won't guess.",
        "Something looks risky, like changed bank details, so check before paying.",
        "means only the last 4 digits are shown, for privacy.",
        "Checking your bills, emails and bank statement… this usually takes 5–10 seconds.",
        "Something went wrong. Try asking again, or start a new conversation.",
        "Show technical details",
    ):
        assert text in app_js, text


@pytest.mark.skipif(
    not (PROJECT / "data/dev/cafe_01/extracted.sqlite").is_file(),
    reason="cafe_01 extracted.sqlite required",
)
def test_rehearsal_suggestions_give_the_expected_reply_and_openable_proof():
    expected = {
        "Is this bill safe to pay?": "CLARIFY",
        "The one from BeanWorks.": "WARN",
        "How much do I still owe Northside Supplies?": "ANSWER",
        "Which bills do I need to pay this week?": "ANSWER",
        "Did I accidentally pay any bill twice?": "WARN",
        "BeanWorks says they changed their bank account. Should I be worried?": "WARN",
    }
    svc = DemoService(mode="rehearsal")
    sid = svc.create("C3")
    try:
        for text, kind in expected.items():
            card = svc.ask(sid, text)
            assert card["kind"] == kind, text
            assert card["tools"] and not any(t["failed"] for t in card["tools"]), text
            assert kind == "CLARIFY" or card["sources"], text
            for source in card["sources"]:
                assert svc.get_evidence(source["evidence_id"], sid)["kind"]
    finally:
        svc.discard(sid)


@pytest.mark.skipif(
    not (PROJECT / "data/dev/cafe_01/extracted.sqlite").is_file(),
    reason="cafe_01 extracted.sqlite required",
)
def test_http_rehearsal_answer_and_proof_viewer():
    svc = DemoService(mode="rehearsal")
    server = make_server(0, service=svc)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        meta = json.load(urllib.request.urlopen(url + "/api/meta"))
        assert meta["mode"] == "rehearsal"
        assert len(meta["attention"]) == 4

        headers = {"Content-Type": "application/json", "X-CashBooks-Token": meta["token"]}
        req_sess = urllib.request.Request(url + "/api/session", data=json.dumps({"config": "C3"}).encode(), headers=headers)
        sid = json.load(urllib.request.urlopen(req_sess))["session"]

        req_ask = urllib.request.Request(
            url + "/api/ask",
            data=json.dumps({"session": sid, "question": QUESTIONS[4]["question"]}).encode(),
            headers=headers,
        )
        ans = json.load(urllib.request.urlopen(req_ask))
        assert ans["kind"] == "WARN"
        assert ans["badge"] == "Heads up"
        assert ans["tools"][0]["name"] == "compare_vendor_payment_details"
        assert any(s["evidence_id"] == "span_inv_BW-771_remit_account" for s in ans["sources"])

        # Proof endpoint renders highlighted evidence
        ev_req = urllib.request.urlopen(
            f"{url}/api/evidence?id=span_inv_BW-771_remit_account&session={sid}"
        )
        ev_payload = json.load(ev_req)
        assert ev_payload["kind"] == "pdf_page"
        assert ev_payload["highlight"] is not None
    finally:
        server.shutdown()
        server.server_close()
        for s_id in list(svc.sessions):
            svc.discard(s_id)
