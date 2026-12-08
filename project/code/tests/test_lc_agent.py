"""C7's LangChain layer: the tool wrappers and the agent runner. Offline, with a scripted chat model."""

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("langchain")
pytest.importorskip("langchain_openai")
pytest.importorskip("langchain_anthropic")

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool

from cashbooks.configs import lc_agent
from cashbooks.configs.answer import ToolConfig, system_prompt
from cashbooks.configs.lc_agent import BUDGET_SPENT, REPLY_TOOL, LCAgentRunner, make_chat_model
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.response import AssistantResponse
from cashbooks.contracts.tools import tool_definitions
from cashbooks.llm import claude
from cashbooks.llm.base import simplify_schema
from cashbooks.store.load_gold import load_gold
from cashbooks.tools.lc_tools import make_langchain_tools
from cashbooks.tools.registry import run_tool

CAFE = Path(__file__).resolve().parents[2] / "data" / "dev" / "cafe_01"
AS_OF = "2026-09-24"
STATUS = ("get_bill_status", {"invoice_number": "NS-1048", "as_of": AS_OF})
MATCH = ("match_payments", {"invoice_number": "NS-1048"})
REPLY = {
    "answerability": "ANSWER", "answer": "Yes. NS-1048 for 842.00 USD is paid.", "as_of": AS_OF,
    "evidence": [{"evidence_id": "txn_0193", "supports": "matching bank debit"}],
}


class FakeChat(BaseChatModel):
    """Returns scripted messages in order, repeating the last one. An exception in the script is raised."""

    script: list
    seen: list = []
    bound: list = []  # the tools and settings of each model call

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools, **kwargs):
        self.bound.append({"tools": [t.name for t in tools], **kwargs})
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        item = self.script[min(len(self.seen), len(self.script) - 1)]
        self.seen.append(list(messages))
        if isinstance(item, Exception):
            raise item
        message = item.model_copy(update={"id": f"ai-{len(self.seen)}"})
        return ChatResult(generations=[ChatGeneration(message=message)])


def _ai(*calls, text=""):
    return AIMessage(
        content=text,
        tool_calls=[{"name": n, "args": a, "id": f"{n}-{i}", "type": "tool_call"} for i, (n, a) in enumerate(calls)],
        usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
    )


def _reply(**changes):
    return _ai((REPLY_TOOL, {**REPLY, **changes}))


@pytest.fixture
def store():
    return load_gold(CAFE)[0]  # an ordinary connection, bound to this thread as in the evaluation harness


@pytest.fixture
def make_runner(store, monkeypatch):
    def build(*script, spec="anthropic:fake", **kwargs):
        chat = FakeChat(script=list(script), seen=[], bound=[])
        monkeypatch.setattr(lc_agent, "make_chat_model", lambda spec: chat)
        prompt = system_prompt("Ember & Oat Cafe", date.fromisoformat(AS_OF), tools=True)
        return LCAgentRunner(spec, store, prompt, **kwargs), chat

    return build


ASK = [HumanMessage("Did I already pay invoice NS-1048?")]

# ---------------------------------------------------------------- tools


def test_tools_show_the_model_the_same_interface_as_c3(store):
    tools = make_langchain_tools(store)
    definitions = tool_definitions()
    assert len(tools) == 7
    assert [t.name for t in tools] == [d["name"] for d in definitions]
    for tool, definition in zip(tools, definitions):
        schema = simplify_schema(definition["input_schema"])
        assert set(tool.args) == set(definition["input_schema"]["properties"])
        sent = convert_to_openai_tool(tool)["function"]
        assert sent["description"] == definition["description"]
        assert sent["parameters"]["properties"] == schema["properties"]
        assert sent["parameters"].get("required", []) == schema.get("required", [])


@pytest.mark.parametrize("question, calls", [
    ("Did I already pay invoice NS-1048?", [STATUS, MATCH]),
    ("Did the payment details on BW-771 change?", [
        ("compare_vendor_payment_details", {"invoice_number": "BW-771"}),
        ("get_source_evidence", {"evidence_ids": ["vh_v_beanworks"]})]),
    ("How much do I owe Northside Supplies as of September 30?", [
        ("sum_amount_due", {"as_of": "2026-09-30", "vendor": "Northside Supplies"}),
        ("list_open_bills", {"as_of": "2026-09-30", "vendor": "Northside Supplies"})]),
])
def test_results_are_byte_identical_to_run_tool(store, question, calls):
    tools = {t.name: t for t in make_langchain_tools(store)}
    for name, args in calls:
        direct = run_tool(store, name, args)
        assert "error" not in json.loads(direct)
        assert tools[name].invoke(args).encode() == direct.encode()


def test_invalid_arguments_give_the_same_error_as_c3_and_are_recorded(store):
    calls = []
    tool = next(t for t in make_langchain_tools(store, calls) if t.name == "get_bill_status")
    bad = {"as_of": AS_OF}
    assert tool.invoke(bad) == run_tool(store, "get_bill_status", bad)
    assert "invalid arguments" in calls[0].result and calls[0].args == bad


# ---------------------------------------------------------------- runner


def test_two_tool_calls_then_a_valid_reply(make_runner, store):
    runner, chat = make_runner(_ai(STATUS), _ai(MATCH), _reply())
    result = runner.run(ASK)
    assert result.error is None
    assert result.response.answerability is Answerability.ANSWER
    assert json.loads(result.raw_text)["answer"] == REPLY["answer"]
    assert [(c.name, c.args) for c in result.tool_calls] == [STATUS, MATCH]
    assert [c.result for c in result.tool_calls] == [run_tool(store, *STATUS), run_tool(store, *MATCH)]
    assert (result.input_tokens, result.output_tokens) == (300, 30)
    assert result.latency_ms >= 0
    assert chat.seen[0][0].type == "system" and "NS-1048" in chat.seen[0][1].text
    assert chat.seen[2][-1].content == result.tool_calls[1].result


def test_parallel_calls_are_recorded_in_the_order_asked(make_runner):
    runner, _ = make_runner(_ai(STATUS, MATCH, ("sum_amount_due", {"as_of": AS_OF})), _reply())
    assert [c.name for c in runner.run(ASK).tool_calls] == ["get_bill_status", "match_payments", "sum_amount_due"]


def test_turns_do_not_share_counts_and_history_is_not_billed_again(make_runner):
    runner, chat = make_runner(_ai(STATUS), _reply(), _ai(MATCH), _reply(), max_tool_calls=1)
    first = runner.run(ASK)
    earlier = AIMessage("Yes.", usage_metadata={"input_tokens": 999, "output_tokens": 999, "total_tokens": 1998})
    second = runner.run([*ASK, earlier, HumanMessage("Show me the payment.")])
    assert first.error is None and second.error is None
    assert [c.name for c in first.tool_calls] == ["get_bill_status"]
    assert [c.name for c in second.tool_calls] == ["match_payments"]
    assert second.input_tokens == 200


def test_spent_budget_gives_a_final_reply_not_an_error(make_runner):
    runner, chat = make_runner(_ai(STATUS), _ai(MATCH), _ai(STATUS), _reply(), max_tool_calls=2)
    result = runner.run(ASK)
    assert result.error is None and result.response.answer == REPLY["answer"]
    assert [c.name for c in result.tool_calls] == ["get_bill_status", "match_payments"]
    assert [b["tool_choice"] for b in chat.bound] == [None, None, None, REPLY_TOOL]
    assert chat.seen[3][-1].content == BUDGET_SPENT
    assert (result.input_tokens, result.output_tokens) == (400, 40)


def test_parallel_calls_that_cross_the_limit_are_all_refused(make_runner):
    runner, chat = make_runner(_ai(STATUS), _ai(MATCH, STATUS), _reply(), max_tool_calls=2)
    result = runner.run(ASK)
    assert result.error is None and [c.name for c in result.tool_calls] == ["get_bill_status"]
    refused = chat.seen[2][-2:]
    assert [m.content for m in refused] == [BUDGET_SPENT] * 2
    assert [m.tool_call_id for m in refused] == ["match_payments-0", "get_bill_status-1"]


@pytest.mark.parametrize("asked", [
    [[STATUS]] * 7,                         # one at a time, one too many
    [[STATUS] * 6],                         # exactly the limit at once
    [[STATUS] * 4, [MATCH] * 3],            # a batch that crosses it
    [[STATUS], [("pay_bill", {})], [MATCH] * 5],  # an unknown tool counts too
])
def test_budget_is_counted_as_in_c3(make_runner, store, monkeypatch, asked):
    """The same model messages give the same executed calls, results and number of model calls."""
    def message(batch):
        return [{"type": "tool_use", "id": f"toolu_{i}", "name": n, "input": a} for i, (n, a) in enumerate(batch)]

    bodies = _wire(monkeypatch, [*map(message, asked), [{"type": "text", "text": json.dumps(REPLY)}]])
    c3 = ToolConfig("C3", store, "Ember & Oat Cafe", date.fromisoformat(AS_OF)).answer(
        claude.ClaudeLLM("claude-haiku-5-5"), [], "Did I already pay invoice NS-1048?").result
    runner, chat = make_runner(*[_ai(*batch) for batch in asked], _reply())
    c7 = runner.run(ASK)
    assert c3.error is None and c7.error is None
    assert c7.tool_calls == c3.tool_calls
    assert len(chat.seen) == len(bodies)


def test_first_message_over_the_limit_runs_no_tools(make_runner):
    runner, chat = make_runner(_ai(*[STATUS] * 7), _reply())
    result = runner.run(ASK)
    assert result.error is None and result.tool_calls == [] and len(chat.seen) == 2


@pytest.mark.parametrize("last, problem", [
    (_ai(STATUS), "no reply"),
    (_reply(answerability="MAYBE"), "contract_violation"),
])
def test_error_when_the_final_reply_is_missing_or_invalid(make_runner, last, problem):
    runner, chat = make_runner(_ai(STATUS), _ai(STATUS), last, max_tool_calls=1)
    result = runner.run(ASK)
    assert result.response is None and problem in result.error and "budget" in result.error
    assert len(result.tool_calls) == 1 and len(chat.seen) == 3


def test_reply_sent_together_with_tool_calls_waits_for_the_results(make_runner):
    """As in C3, where text next to tool calls is not taken as the answer."""
    runner, chat = make_runner(_ai((REPLY_TOOL, {**REPLY, "answer": "Too early."}), STATUS), _reply())
    result = runner.run(ASK)
    assert result.error is None and result.response.answer == REPLY["answer"]
    assert len(result.tool_calls) == 1
    assert {m.tool_call_id for m in chat.seen[1] if m.type == "tool"} == {f"{REPLY_TOOL}-0", "get_bill_status-1"}


def test_malformed_reply_sets_error_without_a_retry(make_runner):
    runner, chat = make_runner(_ai(STATUS), _reply(answerability="MAYBE"), _reply())
    result = runner.run(ASK)
    assert result.response is None
    assert "contract_violation" in result.error
    assert json.loads(result.raw_text)["answerability"] == "MAYBE"
    assert len(result.tool_calls) == 1 and len(chat.seen) == 2


def test_missing_as_of_is_filled_as_in_c3(make_runner):
    reply = {k: v for k, v in REPLY.items() if k != "as_of"}
    runner, _ = make_runner(_ai((REPLY_TOOL, reply)))
    result = runner.run(ASK)
    assert result.error is None and result.response.as_of.isoformat() == AS_OF


@pytest.mark.parametrize("spec", ["anthropic:fake", "openai-compatible:fake"])
def test_model_chooses_freely_between_the_tools_and_the_reply_tool(make_runner, spec):
    runner, chat = make_runner(_ai(STATUS), _reply(), spec=spec)
    assert runner.run(ASK).error is None
    names = [d["name"] for d in tool_definitions()] + [REPLY_TOOL]
    assert chat.bound == [{"tools": names, "tool_choice": None}] * 2


def test_small_slips_are_repaired_by_post_processing_without_a_retry(make_runner):
    runner, chat = make_runner(_reply(confidence="high", risk_indicators=None))
    result = runner.run(ASK)
    assert result.error is None and result.response.risk_indicators == []
    assert len(chat.seen) == 1


def test_reply_gets_the_same_post_processing_as_c3(make_runner):
    cites = REPLY["evidence"] + [{"evidence_id": "txn_9999", "supports": "made up"}]
    runner, _ = make_runner(_reply(answer="Paid from account 123456789.", evidence=cites))
    response = runner.run(ASK).response
    assert response.answer == "Paid from account ****6789."
    assert [c.evidence_id for c in response.evidence] == ["txn_0193"]


def test_plain_text_reply(make_runner):
    runner, _ = make_runner(AIMessage(json.dumps(REPLY)))
    assert runner.run(ASK).response.answer == REPLY["answer"]
    runner, _ = make_runner(AIMessage("It is paid."))
    result = runner.run(ASK)
    assert result.response is None and result.raw_text == "It is paid." and "invalid_json" in result.error


def test_local_models_may_wrap_the_json_in_prose_as_in_c3(make_runner):
    wrapped = AIMessage("Here it is: " + json.dumps(REPLY))
    assert make_runner(wrapped, spec="openai-compatible:fake")[0].run(ASK).error is None
    assert "invalid_json" in make_runner(wrapped)[0].run(ASK).error


def test_model_failure_keeps_the_work_done_so_far(make_runner):
    runner, _ = make_runner(_ai(STATUS), RuntimeError("service unavailable"))
    result = runner.run(ASK)
    assert result.error == "RuntimeError: service unavailable"
    assert result.response is None and len(result.tool_calls) == 1 and result.input_tokens == 100


def test_runs_inside_a_checkpointed_graph_and_each_turn_starts_clean(make_runner):
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, MessagesState, StateGraph

    runner, chat = make_runner(_ai(STATUS), _reply(), _ai(MATCH), _reply())
    results = []

    def answer(state):
        results.append(runner.run(state["messages"]))
        return {"messages": [AIMessage(results[-1].response.answer)]}

    graph = StateGraph(MessagesState)
    graph.add_node("answer", answer)
    graph.add_edge(START, "answer")
    graph.add_edge("answer", END)
    app = graph.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t1"}}
    app.invoke({"messages": ASK}, config)
    app.invoke({"messages": [HumanMessage("Show me the payment.")]}, config)
    assert [r.error for r in results] == [None, None]
    assert [[c.name for c in r.tool_calls] for r in results] == [["get_bill_status"], ["match_payments"]]
    assert [m.type for m in chat.seen[2]] == ["system", "human", "ai", "human"]


# ---------------------------------------------------------------- requests on the wire


def _wire(monkeypatch, script, usage=None):
    """Answer the Anthropic SDK's HTTP requests from `script`; returns the list of request bodies."""
    httpx = pytest.importorskip("httpx2")
    for module in (claude, lc_agent):
        monkeypatch.setattr(module, "load_env", lambda: None)  # never read the real key
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    bodies, script = [], list(script)

    def send(self, request, **kwargs):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, request=request, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": script.pop(0), "stop_reason": "end_turn", "stop_sequence": None,
            "usage": usage or {"input_tokens": 10, "output_tokens": 5}})

    monkeypatch.setattr(httpx.Client, "send", send)
    return bodies


def _both(monkeypatch, store, usage=None):
    """The requests C3 and C7 send for one question when the model does the same thing in both."""
    question = "Did I already pay invoice NS-1048?"
    script = [[{"type": "tool_use", "id": "toolu_1", "name": STATUS[0], "input": STATUS[1]}],
              [{"type": "text", "text": json.dumps(REPLY)}]]
    as_of = date.fromisoformat(AS_OF)
    c3_bodies = _wire(monkeypatch, script, usage)
    c3 = ToolConfig("C3", store, "Ember & Oat Cafe", as_of).answer(
        claude.ClaudeLLM("claude-haiku-5-5"), [], question).result
    c7_bodies = _wire(monkeypatch, script, usage)
    c7 = LCAgentRunner("anthropic:claude-haiku-5-5", store,
                       system_prompt("Ember & Oat Cafe", as_of, tools=True)).run([HumanMessage(question)])
    assert c3.error is None and c7.error is None and len(c3_bodies) == len(c7_bodies) == 2
    return c3, c7, c3_bodies, c7_bodies


def test_requests_equal_c3_apart_from_the_reply_tool(store, monkeypatch):
    _, _, c3, c7 = _both(monkeypatch, store)
    for ours, theirs in zip(c7, c3):
        *data_tools, reply_tool = ours.pop("tools")
        assert data_tools == theirs.pop("tools")  # names, descriptions, schemas and cache mark
        assert len(data_tools) == 7 and reply_tool["name"] == REPLY_TOOL
        for block in ours["messages"][-1]["content"]:
            if isinstance(block, dict):
                assert block.pop("is_error") is False  # always written by the framework; the API's default
        assert ours == theirs  # system prompt and cache mark, messages, tool results; no tool_choice


def test_reply_tool_schema_is_the_contract(store, monkeypatch):
    from langchain_core.utils.json_schema import dereference_refs

    schema = _both(monkeypatch, store)[3][0]["tools"][-1]["input_schema"]
    contract = dereference_refs(AssistantResponse.model_json_schema())
    assert list(schema["properties"]) == list(AssistantResponse.model_fields)
    assert schema["required"] == contract["required"] and schema["additionalProperties"] is False
    assert schema["properties"]["answerability"]["enum"] == [a.value for a in Answerability]
    prompt = system_prompt("Ember & Oat Cafe", date.fromisoformat(AS_OF), tools=True)
    assert re.findall(r'^  "(\w+)":', prompt, re.M) == list(schema["properties"])  # the fields the prompt shows


def test_final_call_can_only_use_the_reply_tool(store, monkeypatch):
    use = {"type": "tool_use", "id": "toolu_1", "name": STATUS[0], "input": STATUS[1]}
    bodies = _wire(monkeypatch, [[use], [{"type": "tool_use", "id": "toolu_2", "name": REPLY_TOOL, "input": REPLY}]])
    result = LCAgentRunner("anthropic:claude-haiku-5-5", store, "Reply in JSON.", max_tool_calls=0).run(ASK)
    assert result.error is None and result.tool_calls == []
    assert "tool_choice" not in bodies[0]
    assert bodies[1]["tool_choice"] == {"type": "tool", "name": REPLY_TOOL}
    assert bodies[1]["tools"] == bodies[0]["tools"]  # the cached prefix stays valid


@pytest.mark.parametrize("split", [None, {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 0}])
def test_cached_tokens_are_counted_as_in_c3(store, monkeypatch, split):
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 200, "cache_read_input_tokens": 3000,
             "output_tokens": 5, "cache_creation": split}
    c3, c7, _, _ = _both(monkeypatch, store, usage)
    assert (c7.input_tokens, c7.output_tokens) == (c3.input_tokens, c3.output_tokens) == (2 * 3210, 10)


def test_caching_is_attached_only_for_anthropic_models(make_runner):
    for spec, cached in (("anthropic:fake", True), ("openai-compatible:fake", False)):
        runner, chat = make_runner(_reply(), spec=spec)
        runner.run(ASK)
        assert ("cache_control" in str(chat.seen[0][0].content)) is cached
        assert [bool(t.extras) for t in runner.tools] == [False] * 6 + [cached]


# ---------------------------------------------------------------- models and imports


def test_model_specs(monkeypatch):
    monkeypatch.setattr(lc_agent, "load_env", lambda: None)  # never read the real key
    for name in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    local = make_chat_model("openai-compatible:qwen2.5:7b-instruct-32k")
    assert local.model_name == "qwen2.5:7b-instruct-32k"
    assert local.openai_api_base == "http://localhost:11434/v1"
    assert local.openai_api_key.get_secret_value() == "ollama"
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        make_chat_model("anthropic:claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    hosted = make_chat_model("anthropic:claude-haiku-5-5")
    assert hosted.model == "claude-haiku-5-5" and "test-key" not in repr(hosted)
    with pytest.raises(ValueError, match="unknown model spec"):
        make_chat_model("claude-haiku-5-5")


def test_langchain_is_not_imported_with_the_modules():
    code = ("import sys, cashbooks.configs.lc_agent, cashbooks.tools.lc_tools; "
            "print([m for m in sys.modules if m.split('.')[0].startswith(('langchain', 'langgraph'))])")
    src = Path(__file__).resolve().parents[1] / "src"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={"PYTHONPATH": str(src)})
    assert out.stdout.strip() == "[]"
