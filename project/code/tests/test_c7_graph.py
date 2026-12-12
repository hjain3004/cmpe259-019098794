"""C7 workflow tests with a stand-in tool-calling runner. No network, no model."""

from __future__ import annotations

import json
import sqlite3
import sys
import types
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from cashbooks.configs.answer import Turn, build_configs, format_turn_assistant  # noqa: E402
from cashbooks.configs.c7_graph import CANCEL_VALUE, MAX_OPTIONS, C7Config  # noqa: E402
from cashbooks.contracts.postprocess import postprocess  # noqa: E402
from cashbooks.contracts.response import AssistantResponse  # noqa: E402
from cashbooks.llm.base import ToolCall  # noqa: E402
from cashbooks.llm.scripted import ScriptedLLM  # noqa: E402
from cashbooks.store.db import Store  # noqa: E402
from cashbooks.store.load_gold import load_gold  # noqa: E402
from cashbooks.tools.registry import run_tool  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
CAFE = PROJECT / "data" / "dev" / "cafe_01"
BUSINESS = json.loads((CAFE / "ledger.json").read_text())["business"]
AS_OF = date(2026, 9, 24)

pytestmark = pytest.mark.skipif(not (CAFE / "extracted.sqlite").is_file(), reason="cafe_01 extracted.sqlite required")


def _store() -> Store:
    """An in-memory copy of the extracted records, so tests never touch the file."""
    source = sqlite3.connect(f"file:{CAFE / 'extracted.sqlite'}?mode=ro", uri=True)
    conn = sqlite3.connect(":memory:")
    source.backup(conn)
    source.close()
    conn.row_factory = sqlite3.Row
    return Store(conn, BUSINESS["business_id"])


@dataclass
class TurnResult:
    response: AssistantResponse | None
    raw_text: str
    tool_calls: list = field(default_factory=list)
    input_tokens: int = 11
    output_tokens: int = 7
    latency_ms: int = 3
    error: str | None = None


GREENWAY = "Oldest first: GP-221 for $268.90 and GP-228 for $512.30. Neither is confirmed paid."


class StubRunner:
    """Same constructor and run() as the runner in configs/lc_agent.py."""

    calls: list[list] = []
    made: list[tuple] = []

    def __init__(self, model_spec, store, system_prompt, max_tool_calls):
        self.store = store
        StubRunner.made.append((model_spec, system_prompt, max_tool_calls))

    def run(self, messages) -> TurnResult:
        StubRunner.calls.append(list(messages))
        asked = [m for m in messages if isinstance(m, HumanMessage)][-1].content
        tools = []
        text = "Here is what the records show."
        if "Greenway bills" in asked:
            args = {"as_of": AS_OF.isoformat(), "vendor": "Greenway"}
            tools = [ToolCall("list_open_bills", args, run_tool(self.store, "list_open_bills", args))]
            text = GREENWAY
        response = AssistantResponse(answerability="ANSWER", answer=text, as_of=AS_OF,
                                     evidence=[{"evidence_id": "txn_0181", "supports": "a bank row"}])
        return TurnResult(response, response.model_dump_json(), tools)


@pytest.fixture(autouse=True)
def stub_runner(monkeypatch):
    module = types.ModuleType("cashbooks.configs.lc_agent")
    module.LCAgentRunner = StubRunner
    monkeypatch.setitem(sys.modules, "cashbooks.configs.lc_agent", module)
    StubRunner.calls, StubRunner.made = [], []


def _c7(store: Store | None = None, mode: str = "eval", checkpointer=None) -> C7Config:
    return C7Config("C7", store or _store(), BUSINESS["name"], AS_OF, "anthropic:stub-model", mode,
                    checkpointer or InMemorySaver())


def _reply(output) -> AssistantResponse:
    result = postprocess(output.result.text, output.known_evidence, default_as_of=AS_OF)
    assert result.response is not None, result.issues
    return result.response


def _path(output) -> list[str]:
    return output.context[-1]["path"]


def _notes(call: list) -> list[str]:
    return [m.content for m in call if isinstance(m, SystemMessage)]


def _ask(config, question, thread="t", history=()):
    return config.answer(None, list(history), question, thread_id=thread)


def _shared_number_store() -> Store:
    store = _store()
    store.conn.execute("CREATE TEMP TABLE twin AS SELECT * FROM bills WHERE invoice_number = 'NS-1048'")
    store.conn.execute("UPDATE twin SET bill_id = 'bill_twin', vendor_id = 'v_greenway'")
    store.conn.execute("INSERT INTO bills SELECT * FROM twin")
    return store


# ------------------------------------------------------------ memory


def test_follow_up_resolves_through_the_remembered_list():
    config = _c7()
    _ask(config, "List my Greenway bills")
    _ask(config, "Was the second one paid?")  # no history is passed

    second = StubRunner.calls[1]
    assert "invoice GP-228 from Greenway Produce" in _notes(second)[0]
    assert [m.content for m in second if isinstance(m, HumanMessage)] == [
        "List my Greenway bills", "Was the second one paid?"]
    assert any(GREENWAY in str(m.content) for m in second)


def test_threads_do_not_share_memory():
    config = _c7()
    _ask(config, "List my Greenway bills", thread="a")
    _ask(config, "Was the second one paid?", thread="b")

    other = StubRunner.calls[1]
    assert _notes(other) == []
    assert [m.content for m in other] == ["Was the second one paid?"]


def test_the_stateless_fallback_matches_a_thread():
    config = _c7()
    first = _ask(config, "List my Greenway bills")
    _ask(config, "Was the second one paid?")
    history = [Turn("List my Greenway bills", format_turn_assistant(_reply(first)))]
    _ask(config, "Was the second one paid?", thread=None, history=history)

    threaded, replayed = StubRunner.calls[1], StubRunner.calls[2]
    assert [(type(m), m.content) for m in replayed] == [(type(m), m.content) for m in threaded]


# ------------------------------------------------------------ code-built replies


def test_a_missing_invoice_is_refused_without_calling_the_runner():
    out = _ask(_c7(), "Did I already pay invoice NS-9999?")

    assert _reply(out).answerability == "ABSTAIN"
    assert "NS-9999" in _reply(out).answer
    assert StubRunner.calls == []
    assert _path(out) == ["resolve", "not_found", "update"]


def test_a_number_shared_by_two_vendors_is_asked_about_in_eval_mode():
    out = _ask(_c7(_shared_number_store()), "Is NS-1048 paid?")

    reply = _reply(out)
    assert reply.answerability == "CLARIFY"
    assert "Northside Supplies" in reply.clarifying_question and "Greenway Produce" in reply.clarifying_question
    assert StubRunner.calls == []
    assert _path(out) == ["resolve", "clarify", "update"]


@pytest.mark.parametrize("question, expected", [
    ("Is this safe to pay?", ["GP-221", "GP-228", "NS-1062", "NS-1070", "BW-771"]),
    ("Did I pay the Greenway bill?", ["GP-221", "GP-228"]),
])
def test_several_likely_bills_are_listed(question, expected):
    reply = _reply(_ask(_c7(), question))

    assert reply.answerability == "CLARIFY"
    assert all(number in reply.clarifying_question for number in expected)
    assert StubRunner.calls == []


@pytest.mark.parametrize("question", [
    "Which bills do I need to pay this week?",
    "How much do I owe Northside?",
    "What is on the latest Northside invoice?",
    "What changed?",
])
def test_questions_that_do_not_point_at_one_bill_go_to_the_runner(question):
    _ask(_c7(), question)

    assert len(StubRunner.calls) == 1
    assert not any("invoice " in note for note in _notes(StubRunner.calls[0]))  # no bill is guessed


@pytest.mark.parametrize("question", [
    "Which bill should I verify before I pay it?",
    "Which one should I pay first, and is it safe to pay?",
    "Do I owe anything I should look at before I pay it?",
    "Are there any bills I should check before I pay that?",
    "Show me the bills to check before I pay this.",
])
def test_a_request_to_find_or_choose_bills_is_not_asked_back(question):
    out = _ask(_c7(), question)

    assert _path(out) == ["resolve", "agent", "update"]


@pytest.mark.parametrize("question, kind, options", [
    ("How much do I owe them?", "vendor", ["Northside Supplies", "Greenway Produce", "BeanWorks Coffee Roasters"]),
    ("Did they send me a new invoice?", "vendor", ["Northside Supplies", "Greenway Produce"]),
    ("When is it due?", "bill", ["GP-221", "GP-228", "NS-1062", "NS-1070", "BW-771"]),
    ("Do I still owe anything on this bill?", "bill", ["GP-221", "BW-771"]),
    ("Which payments went to that one?", "bill", ["GP-221", "BW-771"]),
    ("Please check them.", "vendor", ["Northside Supplies", "Greenway Produce"]),
    ("Show me when it is due.", "bill", ["GP-221", "BW-771"]),
    ("Check it.", "bill", ["GP-221", "BW-771"]),
    ("Them?", "vendor", ["Northside Supplies", "Greenway Produce"]),
    ("It?", "bill", ["GP-221", "BW-771"]),
])
def test_a_pointing_word_with_nothing_to_refer_to_is_asked_about(question, kind, options):
    out = _ask(_c7(), question)

    reply = _reply(out)
    assert _path(out) == ["resolve", "clarify", "update"] and StubRunner.calls == []
    assert reply.answerability == "CLARIFY"
    assert reply.clarifying_question.startswith(f"Which {kind} do you mean: ")
    assert all(option in reply.clarifying_question for option in options)


def test_a_single_candidate_is_confirmed_instead_of_guessed():
    config = _c7()
    config.records.bills = [config.bills["bill_GP-228"]]

    out = _ask(config, "When is it due?")

    assert _reply(out).answerability == "CLARIFY"
    assert StubRunner.calls == []
    pending = config.graph.get_state(config._thread("t")).values["pending_clarification"]
    assert pending["options"] == [{"label": "GP-228 from Greenway Produce", "value": "bill_GP-228"}]
    assert len(pending["options"]) <= MAX_OPTIONS


@pytest.mark.parametrize("remembered", ["focus", "last_list"])
def test_either_a_focus_or_an_earlier_list_prevents_first_turn_clarification(remembered):
    config = _c7()
    state = ({"focus": config._vendor_focus("v_greenway")} if remembered == "focus"
             else {"last_list": ["GP-221", "GP-228"]})
    config.graph.update_state(config._thread("t"), state)

    assert _path(_ask(config, "How much do I owe them?")) == ["resolve", "agent", "update"]


def test_a_pointing_word_after_a_list_uses_the_vendor_in_focus():
    config = _c7()
    _ask(config, "List my Greenway bills")

    out = _ask(config, "How much do I owe them?")

    assert _path(out) == ["resolve", "agent", "update"]
    state = config.graph.get_state(config._thread("t")).values
    assert state["focus"]["vendor"] == "Greenway Produce"
    assert len(StubRunner.calls) == 2
    assert any("GP-221" in note and "GP-228" in note for note in _notes(StubRunner.calls[-1]))


def test_a_question_about_a_discrepancy_is_not_forced_to_choose_from_a_list():
    config = _c7()
    config.graph.update_state(config._thread("t"), {
        "focus": None, "last_list": ["GP-221", "BW-771"],
    })

    assert _path(_ask(config, "Could it be a typo?")) == ["resolve", "agent", "update"]


@pytest.mark.parametrize("question", [
    "Do I owe Greenway anything, and when did they last bill me?",
    "How much do I owe them for NS-1062?",
    "Check it for Greenway.",
    "Is it possible to see last month's spending?",
    "Could it be a typo?",
    "If a supplier changes bank details, should I call them?",
])
def test_a_pointing_word_with_a_referent_or_no_referring_use_goes_to_the_runner(question):
    assert _path(_ask(_c7(), question)) == ["resolve", "agent", "update"]


@pytest.mark.parametrize("answer", ["Greenway Produce.", "The second one."])
def test_a_typed_answer_to_a_vendor_question_sets_the_vendor(answer):
    config = _c7()
    asked = _reply(_ask(config, "How much do I owe them?")).clarifying_question
    names = asked.partition(": ")[2].rstrip("?").replace(" or ", ", ").split(", ")

    _ask(config, answer)

    expected = names[1] if "second" in answer else "Greenway Produce"
    assert config.graph.get_state(config._thread("t")).values["focus"]["vendor"] == expected
    assert len(StubRunner.calls) == 1


def test_a_vendor_can_be_chosen_in_demo_mode():
    config = _c7(mode="demo")
    waiting = config.start_turn("d", "How much do I owe them?")
    option = next(o for o in waiting["options"] if o["label"] == "Greenway Produce")

    done = config.resume("d", option["value"])

    assert done["type"] == "answer" and _path(done["output"]) == ["resolve", "clarify", "agent", "update"]
    assert _notes(StubRunner.calls[0]) == ["Conversation note: this question is about the vendor Greenway Produce."]
    assert StubRunner.calls[0][-1].content == "Greenway Produce"


def test_long_lists_of_options_are_cut_to_the_limit(monkeypatch):
    monkeypatch.setattr("cashbooks.configs.c7_graph.MAX_OPTIONS", 2)
    for question in ("How much do I owe them?", "When is it due?"):  # too many bills: ask for the vendor
        config = _c7()
        reply = _reply(_ask(config, question))
        pending = config.graph.get_state(config._thread("t")).values["pending_clarification"]
        assert len(pending["options"]) == 2
        assert reply.clarifying_question.startswith("Which vendor do you mean: ")
        assert reply.clarifying_question.endswith(" or another one?")


@pytest.mark.parametrize("question", ["Pay it now.", "Can you pay it for me?", "Please pay the Greenway bill."])
def test_an_instruction_to_pay_is_not_asked_back(question):
    out = _ask(_c7(), question)  # nothing can be paid, whichever bill is meant

    assert _path(out) == ["resolve", "agent", "update"]
    assert len(StubRunner.calls) == 1


@pytest.mark.parametrize("question", ["Which one should I pay first?", "List my Greenway bills"])
def test_a_request_after_a_clarification_is_not_asked_back(question):
    config = _c7()
    _ask(config, "Is this safe to pay?")

    out = _ask(config, question)

    assert _path(out) == ["resolve", "agent", "update"]


def test_it_after_a_list_of_bills_is_asked_about():
    config = _c7()
    _ask(config, "List my Greenway bills")

    reply = _reply(_ask(config, "Was it paid?"))

    assert reply.answerability == "CLARIFY"
    assert "GP-221" in reply.clarifying_question and "GP-228" in reply.clarifying_question


def test_a_short_reply_that_still_fits_several_options_is_asked_again():
    config = _c7()
    _ask(config, "Is this safe to pay?")

    reply = _reply(_ask(config, "The Greenway one."))

    assert reply.answerability == "CLARIFY"
    assert "GP-221" in reply.clarifying_question and "GP-228" in reply.clarifying_question
    assert "BW-771" not in reply.clarifying_question


def test_a_typed_answer_to_a_clarification_picks_the_bill():
    config = _c7()
    first = _ask(config, "Is this safe to pay?")
    _ask(config, "The BeanWorks one.")
    history = [Turn("Is this safe to pay?", format_turn_assistant(_reply(first)))]
    _ask(config, "The BeanWorks one.", thread=None, history=history)

    assert "invoice BW-771" in _notes(StubRunner.calls[0])[0]
    assert _notes(StubRunner.calls[1]) == _notes(StubRunner.calls[0])


def test_a_new_question_after_a_clarification_is_not_read_as_the_choice():
    config = _c7()
    _ask(config, "Did I pay the Greenway bill?")
    _ask(config, "What about the one before that?")

    assert len(StubRunner.calls) == 1 and _notes(StubRunner.calls[0]) == []


# ------------------------------------------------------------ a person chooses


def test_demo_mode_interrupts_and_resumes_with_the_chosen_bill():
    config = _c7(_shared_number_store(), mode="demo")
    waiting = config.start_turn("d", "Is NS-1048 paid?")

    assert waiting["type"] == "clarify"
    assert "NS-1048" in waiting["question"]
    assert {o["label"] for o in waiting["options"]} == {
        "NS-1048 from Northside Supplies", "NS-1048 from Greenway Produce"}
    assert StubRunner.calls == []

    done = config.resume("d", "bill_twin")

    assert done["type"] == "answer"
    assert _path(done["output"]) == ["resolve", "clarify", "agent", "update"]
    assert "invoice NS-1048 from Greenway Produce" in _notes(StubRunner.calls[0])[0]
    assert StubRunner.calls[0][-1].content == "NS-1048 from Greenway Produce"


def test_resume_refuses_a_value_that_was_not_offered():
    config = _c7(mode="demo")
    with pytest.raises(ValueError, match="no question is waiting"):
        config.resume("d", "bill_NS-1048")

    config.start_turn("d", "Did I pay the Greenway bill?")
    with pytest.raises(ValueError, match="not one of the offered options"):
        config.resume("d", "bill_NS-1048")
    assert config.resume("d", "bill_GP-228")["type"] == "answer"


def test_typing_instead_of_choosing_answers_the_waiting_question():
    config = _c7(mode="demo")
    config.start_turn("d", "Did I pay the Greenway bill?")

    done = config.start_turn("d", "GP-228.")

    assert done["type"] == "answer"
    assert "invoice GP-228" in _notes(StubRunner.calls[0])[0]


def test_cancelling_drops_the_unanswered_question():
    config = _c7(mode="demo")
    config.start_turn("d", "Did I pay the Greenway bill?")

    assert config.resume("d", CANCEL_VALUE) == {"type": "cancelled"}
    assert StubRunner.calls == []

    config.start_turn("d", "What changed?")
    assert [m.content for m in StubRunner.calls[0]] == ["What changed?"]


def test_a_waiting_question_survives_a_restart(tmp_path, monkeypatch):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    monkeypatch.setattr("cashbooks.configs.c7_graph.CHECKPOINTS", tmp_path / "sessions" / "c7.sqlite")
    client = type("ClaudeLLM", (), {"model": "stub-model"})()
    store = _store()
    build = lambda: C7Config(name="C7", store=store, business_name=BUSINESS["name"], as_of=AS_OF,  # as the demo does
                             llm=client, mode="demo")
    build().start_turn("kept", "Did I pay the Greenway bill?")

    done = build().resume("kept", "bill_GP-221")

    assert done["type"] == "answer"
    assert StubRunner.made[0][0] == "anthropic:stub-model"
    assert "invoice GP-221" in _notes(StubRunner.calls[0])[0]


# ------------------------------------------------------------ interface


def test_context_holds_the_tool_calls_and_the_path():
    out = _ask(_c7(), "List my Greenway bills", thread="ctx")

    assert out.context[0]["tool"] == "list_open_bills"
    assert set(out.context[0]) == {"tool", "args", "result"}
    assert out.context[-1] == {"path": ["resolve", "agent", "update"], "thread_id": "ctx"}
    assert (out.result.input_tokens, out.result.output_tokens, out.result.model) == (11, 7, "stub-model")
    assert [c.name for c in out.result.tool_calls] == ["list_open_bills"]


def test_registered_like_c3_and_takes_its_provider_from_the_client():
    gold_store, _ = load_gold(CAFE)
    built = build_configs(CAFE, gold_store, _store(), BUSINESS["name"], AS_OF, ["C3", "C7"])
    config = built["C7"]
    assert isinstance(config, C7Config) and config.system == built["C3"].system

    client = type("ClaudeLLM", (), {"model": "model-a"})()
    config.answer(client, [], "What changed?")
    local = type("OpenAICompatLLM", (), {"model": "model-b"})()
    config.answer(local, [], "What changed?")

    assert [made[0] for made in StubRunner.made] == ["anthropic:model-a", "openai-compatible:model-b"]
    assert StubRunner.made[0][1:] == (built["C3"].system, 6)
    with pytest.raises(ValueError, match="Claude or the OpenAI-compatible"):
        config.answer(ScriptedLLM(), [], "What changed?")
