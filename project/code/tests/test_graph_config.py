"""C6, the verified workflow: routing and checking in code around C3's tool loop.

Runs offline against the development bundles with the scripted model.
"""

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest
import yaml

pytest.importorskip("langgraph")

from cashbooks.configs.answer import Turn, build_configs
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.evaluation import LogRow, QuerySuite
from cashbooks.contracts.postprocess import postprocess
from cashbooks.demo.session import ChatSession, resolve_turn_texts
from cashbooks.demo.web import CONFIGS, DemoService, present_result
from cashbooks.llm.scripted import ScriptedLLM
from cashbooks.store.db import Store
from cashbooks.store.load_gold import load_gold

PROJECT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 9, 24)


def _bundle(name: str) -> Path:
    return PROJECT / "data" / "dev" / name


def _store(name: str) -> Store:
    """An in-memory copy of the bundle's extracted records, so tests never touch the file."""
    bundle = _bundle(name)
    biz = json.loads((bundle / "ledger.json").read_text())["business"]
    source = sqlite3.connect(f"file:{bundle / 'extracted.sqlite'}?mode=ro", uri=True)
    conn = sqlite3.connect(":memory:")
    source.backup(conn)
    source.close()
    conn.row_factory = sqlite3.Row
    return Store(conn, biz["business_id"])


def _config(name: str, bundle: str = "cafe_01", store: Store | None = None):
    path = _bundle(bundle)
    biz = json.loads((path / "ledger.json").read_text())["business"]
    gold_store, _ = load_gold(path)
    return build_configs(path, gold_store, store or _store(bundle), biz["name"], AS_OF, [name])[name]


def _entry(output) -> dict:
    return next(entry for entry in output.context if "workflow_path" in entry)


def _path(output) -> list[str]:
    return _entry(output)["workflow_path"]


def _parsed(output):
    result = postprocess(output.result.text, output.known_evidence, default_as_of=AS_OF)
    assert result.response is not None, result.issues
    assert result.issues == []
    return result.response


def _reply(answer: str, evidence: str | None = "span_inv_NS-1048_total", kind: str = "ANSWER", **extra) -> dict:
    cites = [{"evidence_id": evidence, "supports": "the stated fact"}] if evidence else []
    return {"answerability": kind, "answer": answer, "as_of": "2026-09-24", "evidence": cites, **extra}


STATUS_CALL = [("get_bill_status", {"invoice_number": "NS-1048", "as_of": "2026-09-24"})]
GOOD = _reply("Yes. NS-1048 for $842.00 was paid in full; $0.00 remains.")
FAKE_AMOUNT = _reply("NS-1048 has $999.99 USD still open.")


# ---------------------------------------------------------------- routing before any model call


def test_nonexistent_invoice_is_not_found_without_a_model_call():
    llm = ScriptedLLM()
    out = _config("C6").answer(llm, [], "Did I already pay invoice NS-1099?")
    resp = _parsed(out)

    assert llm.calls == []
    assert resp.answerability is Answerability.ABSTAIN
    assert "NS-1099" in resp.answer
    for real in ("NS-1031", "NS-1048", "NS-1062", "NS-1070"):
        assert real in resp.answer
    assert "BW-771" not in resp.answer
    assert _path(out) == ["resolve", "not_found"]


def test_nonexistent_vendor_is_not_found_without_a_model_call():
    llm = ScriptedLLM()
    out = _config("C6").answer(llm, [], "How much do I owe Harbor Dairy?")
    resp = _parsed(out)

    assert llm.calls == []
    assert resp.answerability is Answerability.ABSTAIN
    assert "Harbor Dairy" in resp.answer
    for real in ("Northside Supplies", "Greenway Produce", "BeanWorks Coffee Roasters"):
        assert real in resp.answer
    assert _path(out) == ["resolve", "not_found"]


def test_number_shared_by_two_vendors_asks_which_one():
    store = _store("cafe_01")
    store.conn.execute("CREATE TEMP TABLE twin AS SELECT * FROM bills WHERE invoice_number = 'NS-1048'")
    store.conn.execute("UPDATE twin SET bill_id = 'bill_twin', vendor_id = 'v_greenway'")
    store.conn.execute("INSERT INTO bills SELECT * FROM twin")
    llm = ScriptedLLM()
    config = _config("C6", store=store)
    out = config.answer(llm, [], "Did I pay invoice NS-1048?")
    resp = _parsed(out)

    assert llm.calls == []
    assert resp.answerability is Answerability.CLARIFY
    assert "Northside Supplies" in resp.clarifying_question
    assert "Greenway Produce" in resp.clarifying_question
    assert _path(out) == ["resolve", "clarify"]

    # Naming the vendor settles it, so the question goes on to the model.
    named = config.answer(ScriptedLLM(), [], "Did I pay Greenway invoice NS-1048?")
    assert _path(named)[1] == "answer"


@pytest.mark.parametrize("question", [
    "Did I pay NS-1048 and NS-1099?",                      # one of the two numbers is real
    "Which invoices are overdue, and is NS-1099 paid?",    # the first half stands on its own
    "Do I owe more to Northside or to Harbor Dairy?",      # one of the two vendors is real
    "How much did I pay Costco?",                          # a payee in the bank record, not a vendor
    "What did credit note CN-0457 apply to?",              # a real reference that is not a bill
    "How much do I owe as of September 30?",
    "Do I Owe Northside Soon?",                            # title case is not part of the name
])
def test_questions_with_something_answerable_reach_the_model(question):
    llm = ScriptedLLM()
    out = _config("C6").answer(llm, [], question)

    assert len(llm.calls) == 1
    assert _path(out)[:2] == ["resolve", "answer"]


@pytest.mark.parametrize("bundle", ["cafe_01", "plumbing_01"])
def test_development_questions_are_never_short_circuited(bundle):
    suite = QuerySuite.model_validate(yaml.safe_load((PROJECT / "evaluation" / "queries.yaml").read_text()))
    gold = yaml.safe_load((_bundle(bundle) / "gold.yaml").read_text())
    config = _config("C6", bundle)
    stopped = []
    for conv in suite.conversations:
        if conv.id not in gold:
            continue
        history: list[Turn] = []
        for text in resolve_turn_texts(conv, gold[conv.id]):
            out = config.answer(ScriptedLLM(), history, text)
            if _path(out)[1] != "answer":
                stopped.append((conv.id, text, _path(out)))
            history.append(Turn(text, "ok"))
    assert stopped == []


# ---------------------------------------------------------------- answer and verify


def test_normal_question_passes_through_as_c3_would():
    script = {"replies": {"NS-1048": GOOD}, "tool_plan": {"NS-1048": STATUS_CALL}}
    llm3, llm6 = ScriptedLLM(**script), ScriptedLLM(**script)
    history = [Turn("List my Northside bills.", "NS-1031 and NS-1048.")]
    c3 = _config("C3").answer(llm3, history, "Did I already pay invoice NS-1048?")
    c6 = _config("C6").answer(llm6, history, "Did I already pay invoice NS-1048?")

    assert llm6.calls == llm3.calls  # same system prompt and messages, called once
    assert c6.result.text == c3.result.text
    assert c6.result.tool_calls == c3.result.tool_calls
    assert [e for e in c6.context if "tool" in e] == c3.context
    assert c6.known_evidence == c3.known_evidence
    assert _path(c6) == ["resolve", "answer", "verify:ok"]


def test_fake_amount_gets_exactly_one_retry_then_abstains():
    llm = ScriptedLLM(default=FAKE_AMOUNT, tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "What is open on NS-1048?")
    resp = _parsed(out)

    assert len(llm.calls) == 2
    assert llm.calls[1][1][-2].text == json.dumps(FAKE_AMOUNT)
    assert "999.99" in llm.calls[1][1][-1].text
    assert resp.answerability is Answerability.ABSTAIN
    assert "999.99" not in out.result.text
    assert _path(out) == ["resolve", "answer", "verify:fail", "retry", "verify:fail", "abstain"]
    assert any("999.99" in item for item in _entry(out)["unsupported"])
    assert _entry(out)["retry_prompt_version"] == "c6_verify_retry_v3"
    drafts = _entry(out)["rejected_drafts"]  # both attempts, since neither reaches the log otherwise
    assert [d["reply"] for d in drafts] == [json.dumps(FAKE_AMOUNT)] * 2
    assert drafts[0]["unsupported"] == ["money amount 999.99"]
    assert [d["tool_calls"] for d in drafts] == [1, 1]  # lookups made by then; the scripted retry makes none


def test_retry_that_fixes_the_reply_is_returned():
    llm = ScriptedLLM(replies={"could not be matched": GOOD, "NS-1048": FAKE_AMOUNT},
                      tool_plan={"could not be matched": STATUS_CALL, "NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "What is open on NS-1048?")

    assert out.result.text == json.dumps(GOOD)
    assert len(out.result.tool_calls) == 2
    assert out.result.output_tokens == 100  # both attempts are counted
    assert _path(out) == ["resolve", "answer", "verify:fail", "retry", "verify:ok"]
    assert [d["reply"] for d in _entry(out)["rejected_drafts"]] == [json.dumps(FAKE_AMOUNT)]


def test_logged_drafts_keep_only_the_last_four_digits_of_long_numbers():
    reply = _reply("Send $999.99 to account 123456789012.")
    llm = ScriptedLLM(default=reply, tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "Tell me about NS-1048.")

    logged = _entry(out)["rejected_drafts"][0]["reply"]
    assert "123456789012" not in logged and "****9012" in logged


# ---------------------------------------------------------------- dates


def test_a_date_seen_nowhere_is_caught():
    llm = ScriptedLLM(default=_reply("NS-1048 was due 2025-09-12."), tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "When was NS-1048 due?")

    assert len(llm.calls) == 2
    assert _entry(out)["unsupported"] == ["date 2025-09-12"]


@pytest.mark.parametrize("answer", [
    "NS-1048 was due 2026-09-12.",             # in the tool result
    "GP-221 was issued 2026-08-05.",           # in the records, not looked up this turn
    "Nothing else arrived by 2026-08-31.",     # a date the lookup was run with
    "As of 2026-09-24 nothing has changed.",   # today
    "I have nothing dated 2026-11-15.",        # the user typed it
])
def test_dates_with_a_source_are_accepted(answer):
    search = [("summarize_purchases", {"item": "coffee", "date_from": "2026-08-01", "date_to": "2026-08-31"})]
    llm = ScriptedLLM(default=_reply(answer), tool_plan={"2026-11-15": STATUS_CALL + search})
    out = _config("C6").answer(llm, [], "What happens by 2026-11-15?")

    assert _path(out) == ["resolve", "answer", "verify:ok"]
    assert "rejected_drafts" not in _entry(out)


@pytest.mark.parametrize("reply, item", [
    (_reply("NS-1048 was settled together with NS-5555."), "NS-5555"),
    (_reply("NS-1048 was paid by txn_9999."), "txn_9999"),
    (_reply("NS-1048 was paid.", evidence="span_inv_NS-1048_stamp"), "span_inv_NS-1048_stamp"),
    (_reply("NS-1048 was paid.", calculation={"steps": ["842.00 total"],
                                              "result": {"amount": "17.00", "currency": "USD"}}), "17.00"),
    (_reply("NS-1048 had a fee of USD 31."), "31"),
])
def test_unsupported_items_are_caught(reply, item):
    llm = ScriptedLLM(default=reply, tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "Tell me about NS-1048.")

    assert len(llm.calls) == 2
    assert any(item in found for found in _entry(out)["unsupported"])


def test_saying_a_named_invoice_is_absent_is_not_a_fabrication():
    reply = _reply("NS-1048 was paid, $842.00. There is no invoice NS-1099 in the records.")
    llm = ScriptedLLM(default=reply, tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "Did I pay NS-1048 and NS-1099?")

    assert _path(out) == ["resolve", "answer", "verify:ok"]


def test_claiming_a_named_but_absent_invoice_was_paid_is_caught():
    llm = ScriptedLLM(default=_reply("NS-1048 and NS-1099 were both paid."), tool_plan={"NS-1048": STATUS_CALL})
    out = _config("C6").answer(llm, [], "Did I pay NS-1048 and NS-1099?")

    assert _path(out)[-1] == "abstain"


def test_a_tool_error_does_not_make_a_number_real():
    missing_call = [("get_bill_status", {"invoice_number": "NS-5555", "as_of": "2026-09-24"})]
    llm = ScriptedLLM(default=_reply("NS-1048 and NS-5555 were paid."), tool_plan={"NS-1048": missing_call})
    out = _config("C6").answer(llm, [], "Tell me about NS-1048.")

    assert _path(out)[-1] == "abstain"


# ---------------------------------------------------------------- wiring


def test_c6_reads_the_extracted_store_and_needs_it():
    path = _bundle("cafe_01")
    gold_store, _ = load_gold(path)
    store = _store("cafe_01")
    assert _config("C6", store=store).store is store
    with pytest.raises(SystemExit):
        build_configs(path, gold_store, None, "x", AS_OF, ["C6"])


def test_c6_rows_can_be_logged():
    LogRow(query_id="Q01", turn_index=0, turn_text="q", scenario="cafe_01", business_type="cafe", split="dev",
           configuration="C6", model_version="scripted", prompt_version="v", code_commit="x", context=[],
           raw_response="", parsed_ok=False, expected=Answerability.ANSWER, latency_ms=0, input_tokens=0,
           output_tokens=0)


def test_demo_offers_c6_and_shows_the_path_taken():
    assert CONFIGS["C6"][0] == "Verified workflow"
    llm = ScriptedLLM(replies={"NS-1048": GOOD}, tool_plan={"NS-1048": STATUS_CALL})
    result = ChatSession(_bundle("cafe_01"), "C6", llm).ask("Did I already pay invoice NS-1048?")
    assert result.workflow_path == ["resolve", "answer", "verify:ok"]
    assert [t.name for t in result.tool_calls] == ["get_bill_status"]
    assert result.citations[0].quote != "(quote unavailable)"

    shown = present_result(result, "rehearsal")["tools"]
    assert shown[-1]["name"] == "workflow"
    assert shown[-1]["details"] == "resolve → answer → verify:ok"


# ---------------------------------------------------------------- amounts the reply works out


def _check_amounts(answer: str, steps: list[str] | None = None, result: str | None = None) -> list[str]:
    """Unsupported items for a reply given the open-bill listing as its only tool result."""
    extra = {"calculation": {"steps": steps, "result": {"amount": result, "currency": "USD"}}} if steps else {}
    llm = ScriptedLLM(default=_reply(answer, **extra),
                      tool_plan={"open bills": [("list_open_bills", {"as_of": "2026-09-24"})]})
    out = _config("C6").answer(llm, [], "Tell me about my open bills.")
    return _entry(out).get("unsupported", [])


@pytest.mark.parametrize("answer, steps, result", [
    # a total with its parts
    ("NS-1062 has $1,073.25 and NS-1070 $389.60 left: $1,462.85 together.",
     ["1073.25 NS-1062", "+ 389.60 NS-1070", "= 1462.85"], "1462.85"),
    # a total worked out in the text only
    ("NS-1062 $1,073.25 and NS-1070 $389.60, so $1,462.85.", None, None),
    # a difference
    ("BW-771 is 1,962.00 USD, which is 1,693.10 USD more than GP-221 at 268.90 USD.", None, None),
    # one amount less another gives the credit
    ("NS-1062 was 1,118.25 USD and 1,073.25 USD is left after a 45.00 USD credit.", None, None),
])
def test_sums_and_differences_of_stated_tool_amounts_are_accepted(answer, steps, result):
    assert _check_amounts(answer, steps, result) == []


def test_two_bills_with_the_same_amount_may_both_be_added():
    assert _check_amounts("GP-221 counted twice comes to 537.80 USD.",
                          ["268.90 GP-221", "+ 268.90 again", "= 537.80"], "537.80") == []


@pytest.mark.parametrize("answer, flagged", [
    # wrong arithmetic
    ("NS-1062 $1,073.25 and NS-1070 $389.60, so $1,500.00.", ["money amount 1,500.00"]),
    # a total whose parts are not shown
    ("You owe Northside $1,462.85.", ["money amount 1,462.85"]),
    # a made-up part does not support the total built on it
    ("NS-1070 $389.60 plus a $999.99 fee is $1,389.59.", ["money amount 999.99", "money amount 1,389.59"]),
    # naming one amount twice in prose does not license its double
    ("GP-221 is 268.90 USD. Yes, 268.90 USD. So 537.80 USD.", ["money amount 537.80"]),
])
def test_amounts_that_cannot_be_recomputed_are_still_caught(answer, flagged):
    assert _check_amounts(answer) == flagged


def test_a_count_in_the_calculation_result_is_matched_against_plain_numbers():
    # The reply contract gives every calculation result a currency, so counts arrive as e.g. "12".
    reply = _reply("You bought 12 bags.", evidence="span_inv_BW-760_line1",
                   calculation={"steps": ["12 bags"], "result": {"amount": "12", "currency": "USD"}})
    quote = [("get_source_evidence", {"evidence_ids": ["span_inv_BW-760_line1"]})]
    llm = ScriptedLLM(default=reply, tool_plan={"coffee bags": quote})
    out = _config("C6").answer(llm, [], "How many coffee bags did I buy?")

    assert _path(out) == ["resolve", "answer", "verify:ok"]


def test_an_amount_on_a_document_still_needs_to_come_from_a_tool_result():
    # list_open_bills reports balances after credits, not the credit amounts themselves.
    reply = _reply("NS-1062 has $1,073.25 left after a $45.00 credit.", evidence="span_cn_CN-0457_total")
    listing = [("list_open_bills", {"as_of": "2026-09-24"})]
    llm = ScriptedLLM(default=reply, tool_plan={"NS-1062": listing})
    out = _config("C6").answer(llm, [], "What is left on NS-1062?")

    assert _entry(out)["unsupported"] == ["money amount 45.00"]


@pytest.mark.parametrize("question", [
    "Did I already pay invoice NS-1048?",
    "Did the payment details on BW-771 change?",
])
def test_offline_rehearsal_answers_survive_verification(question):
    app = DemoService()
    sid = app.create("C6")
    try:
        result = app.ask(sid, question)
        assert result["kind"] in ("ANSWER", "WARN")
        assert result["tools"][-1]["details"].endswith("verify:ok")
    finally:
        app.discard(sid)
