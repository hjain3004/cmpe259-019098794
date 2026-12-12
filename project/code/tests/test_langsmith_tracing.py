"""LangSmith tracing, offline. A recording client stands in for the service; nothing is sent anywhere."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ls = pytest.importorskip("langsmith")

from cashbooks import tracing  # noqa: E402
from cashbooks.configs.answer import RetrievalConfig, ToolConfig  # noqa: E402
from cashbooks.configs.retrieval import BM25Retriever, Chunk  # noqa: E402
from cashbooks.llm.claude import ClaudeLLM  # noqa: E402
from cashbooks.store.load_gold import load_gold  # noqa: E402

CAFE = Path(__file__).resolve().parents[2] / "data" / "dev" / "cafe_01"
AS_OF = date(2026, 9, 24)
NAME = "Ember & Oat Cafe"
ANSWER = '{"answerability": "ANSWER", "answer": "Yes.", "as_of": "2026-09-24", "evidence": []}'
CHUNKS = [Chunk("span_inv_NS-1048_total", "invoice NS-1048, page 1", "Northside Supplies invoice NS-1048 total 842.00"),
          Chunk("txn_0193", "bank statement row 2026-08-20", "2026-08-20 | NORTHSIDE SUPPLIES | 842.00 USD | txn_0193"),
          Chunk("vh_v_greenway", "owner's trusted vendor record", "Trusted vendor record: Greenway Produce.")]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Tracing is off unless a test turns it on, whatever the developer's shell exports."""
    import os

    for name in list(os.environ):
        if name.startswith(("LANGSMITH_", "LANGCHAIN_")):
            monkeypatch.delenv(name)
    cache_clear = getattr(ls.utils.get_env_var, "cache_clear", None)
    if cache_clear:
        cache_clear()
    yield
    if cache_clear:
        cache_clear()


class Recorder(ls.Client):
    """A LangSmith client that keeps every run it is given and sends nothing."""

    def __init__(self):
        super().__init__(api_key="test-key", api_url="http://localhost:9", auto_batch_tracing=False)
        self.seen: dict[str, dict] = {}

    def create_run(self, name, inputs, run_type, **kw):
        parent = kw.get("parent_run_id")
        self.seen[str(kw["id"])] = {
            "id": str(kw["id"]), "name": name, "type": run_type, "inputs": inputs, "outputs": None, "error": None,
            "parent": str(parent) if parent else None,
            "metadata": (kw.get("extra") or {}).get("metadata", {}), "tags": list(kw.get("tags") or []),
        }

    def update_run(self, run_id, **kw):
        run = self.seen.get(str(run_id))
        if run is not None:
            run["outputs"] = kw.get("outputs") or run["outputs"]
            run["error"] = kw.get("error") or run["error"]

    def children(self, run):
        return [r for r in self.seen.values() if r["parent"] == run["id"]]

    def roots(self):
        return [r for r in self.seen.values() if r["parent"] is None]

    def descendants(self, run):
        found = []
        for child in self.children(run):
            found += [child, *self.descendants(child)]
        return found


def traced(client):
    return ls.tracing_context(enabled=True, client=client, project_name="cashbooks-test")


# ---------------------------------------------------------------- a Claude client with no network


def _reply(*blocks, cached=0):
    usage = SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=cached, cache_creation_input_tokens=0)
    return SimpleNamespace(content=list(blocks), usage=usage, stop_reason="end_turn")


def _text(text):
    return SimpleNamespace(type="text", text=text)


def _tool_use(name, **args):
    block = {"type": "tool_use", "id": "toolu_1", "name": name, "input": args}
    return SimpleNamespace(**block, model_dump=lambda exclude_none=False: block)


def fake_claude(*replies):
    queue = list(replies)
    llm = ClaudeLLM.__new__(ClaudeLLM)  # no SDK client and no key
    llm.model = "claude-haiku-5-5"
    llm._client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: queue.pop(0)))
    llm._anthropic = SimpleNamespace(APIStatusError=type("APIStatusError", (Exception,), {}))
    return llm


def c3_setup():
    store = load_gold(CAFE)[0]
    config = ToolConfig("C3", store, NAME, AS_OF)
    llm = fake_claude(_reply(_tool_use("get_bill_status", invoice_number="NS-1048", as_of="2026-09-24")),
                      _reply(_text(ANSWER), cached=4))
    return config, llm, "Did I already pay invoice NS-1048?"


def retrieval_setup(name):
    config = RetrievalConfig(name, BM25Retriever(CHUNKS), NAME, AS_OF, k=None if name == "C0" else 2)
    return config, fake_claude(_reply(_text(ANSWER))), "What is the total on NS-1048?"


def snapshot(output):
    r = output.result
    return (r.text, [(c.name, c.args, c.result) for c in r.tool_calls], r.input_tokens, r.output_tokens, r.error,
            output.context, sorted(output.known_evidence))


def turn(client, config_name, answer, **info):
    with traced(client), tracing.turn_trace(config_name, bundle="cafe_01", run_id="run-1", query_id="Q01",
                                            turn_index=0, prompt_version="answer_system_v3", **info) as t:
        out = answer()
        t.record(out)
    return out


# ---------------------------------------------------------------- off by default


def test_nothing_is_traced_without_the_environment(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a run was sent although tracing is off")

    monkeypatch.setattr(ls.Client, "create_run", refuse)
    monkeypatch.setattr(ls.Client, "update_run", refuse)
    assert tracing.tracing_on() is False
    config, llm, question = c3_setup()
    with tracing.turn_trace("C3", query_id="Q01") as t:
        out = config.answer(llm, [], question)
        t.record(out)
    assert out.result.text == ANSWER and [c.name for c in out.result.tool_calls] == ["get_bill_status"]


@pytest.mark.parametrize("name", ["C0", "C1", "C3"])
def test_replies_are_the_same_with_tracing_on_and_off(name):
    def run(client):
        config, llm, question = c3_setup() if name == "C3" else retrieval_setup(name)
        if client is None:
            return snapshot(config.answer(llm, [], question))
        return snapshot(turn(client, name, lambda: config.answer(llm, [], question)))

    client = Recorder()
    assert run(None) == run(client)
    assert client.seen  # tracing really was on the second time


# ---------------------------------------------------------------- the run trees


def test_c3_turn_is_a_chain_with_llm_and_tool_children():
    client = Recorder()
    config, llm, question = c3_setup()
    turn(client, "C3", lambda: config.answer(llm, [], question))

    (root,) = client.roots()
    assert (root["name"], root["type"]) == ("C3 turn", "chain")
    assert root["metadata"] == {"configuration": "C3", "run_id": "run-1", "query_id": "Q01", "turn_index": 0,
                                "prompt_version": "answer_system_v3", "bundle": "cafe_01", "ls_method": "trace"}
    assert root["tags"] == ["C3", "cafe_01"]
    assert root["outputs"]["tool_calls"] == ["get_bill_status"]

    (loop,) = client.children(root)
    assert (loop["name"], loop["type"]) == ("C3 tool loop", "chain")
    assert loop["inputs"]["tools"] and loop["inputs"]["messages"][0]["role"] == "system"
    kinds = [(r["type"], r["name"]) for r in client.children(loop)]
    assert kinds == [("llm", "claude-haiku-5-5"), ("tool", "get_bill_status"), ("llm", "claude-haiku-5-5")]

    first, tool, second = client.children(loop)
    assert tool["inputs"] == {"invoice_number": "NS-1048", "as_of": "2026-09-24"}
    assert "NS-1048" in tool["outputs"]["output"]
    assert first["metadata"]["ls_provider"] == "anthropic" and first["metadata"]["ls_model_name"] == "claude-haiku-5-5"
    assert first["outputs"]["usage_metadata"] == {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    assert second["outputs"]["usage_metadata"]["input_token_details"] == {"cache_read": 4}
    assert second["outputs"]["content"] == [{"type": "text", "text": ANSWER}]


def test_c4_loop_is_named_after_its_configuration():
    client = Recorder()
    config, llm, question = c3_setup()
    config.name = "C4"
    turn(client, "C4", lambda: config.answer(llm, [], question))
    (root,) = client.roots()
    assert (root["name"], [r["name"] for r in client.children(root)]) == ("C4 turn", ["C4 tool loop"])


def test_c1_turn_has_a_retriever_run_that_returns_the_passages():
    client = Recorder()
    config, llm, question = retrieval_setup("C1")
    out = turn(client, "C1", lambda: config.answer(llm, [], question))
    (root,) = client.roots()
    (search,) = [r for r in client.children(root) if r["type"] == "retriever"]
    assert search["name"] == "C1 BM25 search" and search["inputs"]["k"] == 2
    ids = [d["metadata"]["chunk_id"] for d in search["outputs"]["documents"]]
    assert ids == [c["chunk_id"] for c in out.context]
    assert ids[0] == "span_inv_NS-1048_total" and search["outputs"]["documents"][0]["page_content"].startswith("Northside")
    assert [r["type"] for r in client.children(root)].count("llm") == 1


def test_c0_turn_is_one_llm_run():
    client = Recorder()
    config, llm, question = retrieval_setup("C0")
    turn(client, "C0", lambda: config.answer(llm, [], question))
    (root,) = client.roots()
    (call,) = client.children(root)
    assert (call["type"], call["name"]) == ("llm", "claude-haiku-5-5")
    assert call["outputs"]["usage_metadata"]["total_tokens"] == 15
    assert all(r["type"] != "retriever" for r in client.seen.values())


def test_extraction_calls_are_not_traced():
    client = Recorder()
    llm = fake_claude(_reply(_tool_use("record_extraction", total="842.00")))
    with traced(client):
        result = llm.complete("extract", [], json_schema={"type": "object"})
    assert result.text == '{"total": "842.00"}' and client.seen == {}


def test_an_error_in_a_turn_is_recorded_and_raised():
    client = Recorder()
    with pytest.raises(RuntimeError, match="boom"), traced(client), tracing.turn_trace("C3"):
        raise RuntimeError("boom")
    (root,) = client.roots()
    assert "boom" in root["error"]


def test_c5_turn_shows_its_sparse_search_and_the_model_call():
    """C5's dense lookup and reranker are plain calls, not LangChain runs, so only these two appear under the turn."""
    from cashbooks.configs import hybrid
    from cashbooks.configs.hybrid import HybridRetrievalConfig, HybridRetriever

    class Dense:
        def search(self, query, k):
            return [c.chunk_id for c in reversed(CHUNKS)][:k]

    class Reranker:
        def score(self, pairs):
            return [1.0 / (i + 1) for i in range(len(pairs))]

    client = Recorder()
    config = HybridRetrievalConfig("C5", HybridRetriever(CHUNKS, Dense(), Reranker()), NAME, AS_OF)
    turn(client, "C5", lambda: config.answer(fake_claude(_reply(_text(ANSWER))), [], "What is the total on NS-1048?"))
    (root,) = client.roots()
    assert root["name"] == "C5 turn" and root["tags"] == ["C5", "cafe_01"]
    assert [(r["type"], r["name"]) for r in client.children(root)] == [("retriever", "C5 BM25 search"),
                                                                       ("llm", "claude-haiku-5-5")]
    (search,) = [r for r in client.children(root) if r["type"] == "retriever"]
    assert search["inputs"]["k"] == hybrid.CANDIDATES  # the sparse candidates, before fusion and reranking


# ---------------------------------------------------------------- C7 through LangChain


def test_c7_runs_nest_under_the_turn_run(monkeypatch):
    pytest.importorskip("langgraph")
    pytest.importorskip("langchain")
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from cashbooks.configs import lc_agent
    from cashbooks.configs.c7_graph import C7Config

    reply = {"answerability": "ANSWER", "answer": "Northside Supplies is owed 389.60 USD.", "as_of": "2026-09-24",
             "evidence": [{"evidence_id": "txn_0193", "supports": "a bank row"}]}

    class Chat(BaseChatModel):
        @property
        def _llm_type(self) -> str:
            return "fake"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            call = {"name": lc_agent.REPLY_TOOL, "args": reply, "id": "reply-1", "type": "tool_call"}
            message = AIMessage("", tool_calls=[call],
                                usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})
            return ChatResult(generations=[ChatGeneration(message=message)])

    monkeypatch.setattr(lc_agent, "make_chat_model", lambda spec: Chat())
    store = load_gold(CAFE)[0]
    config = C7Config("C7", store, NAME, AS_OF, model_spec="anthropic:fake")
    question = "How much do I owe Northside Supplies?"

    def answer(thread):
        return config.answer(None, [], question, thread_id=thread)

    plain = snapshot(answer("off"))
    client = Recorder()
    on = snapshot(turn(client, "C7", lambda: answer("on"), thread_id="on"))
    assert plain[:5] == on[:5]  # same reply, calls, tokens and error

    (root,) = client.roots()
    assert root["name"] == "C7 turn" and root["metadata"]["thread_id"] == "on" and root["tags"] == ["C7", "cafe_01"]
    assert [r for r in client.descendants(root) if r["type"] == "llm"], "the chat model call is not under the turn run"
    assert len(client.roots()) == 1  # nothing from LangChain started a trace of its own


def test_a_missing_client_library_leaves_tracing_off(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_langsmith(name, *args, **kwargs):
        if name == "langsmith" or name.startswith("langsmith."):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_langsmith)
    assert tracing.tracing_on() is False
    with tracing.turn_trace("C3") as t:
        t.end({"x": 1})
