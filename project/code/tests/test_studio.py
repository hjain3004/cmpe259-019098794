"""The LangGraph Studio module and langgraph.json. Offline: no model is called, no server is started."""

from __future__ import annotations

import importlib
import json
import sys
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langchain")

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
CAFE = PROJECT / "data" / "dev" / "cafe_01"

needs_records = pytest.mark.skipif(not (CAFE / "extracted.sqlite").is_file(), reason="cafe_01 extracted.sqlite required")


@pytest.fixture
def studio(monkeypatch):
    """A fresh import of cashbooks.studio that reads no .env file and sees no key."""
    monkeypatch.setattr("cashbooks.llm.gemini.load_env", lambda *a, **k: None)
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delitem(sys.modules, "cashbooks.studio", raising=False)
    module = importlib.import_module("cashbooks.studio")
    yield module
    sys.modules.pop("cashbooks.studio", None)


@needs_records
def test_the_exported_graph_builds_and_has_no_checkpointer_of_its_own(studio):
    graph = studio.graph
    assert graph.checkpointer is None  # Studio's server supplies persistence
    assert list(graph.get_graph().nodes) == ["__start__", "prepare", "c7", "__end__"]
    inner = [n for n in graph.get_graph(xray=True).nodes if n.startswith("c7:")]
    assert inner == ["c7:resolve", "c7:not_found", "c7:clarify", "c7:agent", "c7:update", "c7:__end__"]


@needs_records
def test_the_model_comes_from_the_demo_settings(studio, monkeypatch):
    assert studio.model_spec() == "anthropic:claude-haiku-5-5"
    monkeypatch.setenv("LLM_MODEL", "claude-sonnet-5-5")
    assert studio.model_spec() == "anthropic:claude-sonnet-5-5"
    monkeypatch.setenv("LLM_MODEL", "gemini-something")  # an old setting, as ClaudeLLM treats it
    assert studio.model_spec() == "anthropic:claude-haiku-5-5"


@needs_records
def test_a_question_that_fits_two_bills_stops_at_an_interrupt_and_resumes(studio):
    """The thread's memory is supplied from outside, as Studio's server does."""
    graph = studio.graph.builder.compile(checkpointer=InMemorySaver())
    thread = {"configurable": {"thread_id": "t1"}}

    first = graph.invoke({"question": "Did I pay the Greenway bill?"}, thread)
    (waiting,) = first["__interrupt__"]
    assert [o["label"] for o in waiting.value["options"]] == ["GP-221 from Greenway Produce",
                                                              "GP-228 from Greenway Produce"]
    assert graph.get_state(thread).next == ("c7",)  # paused inside C7's graph

    done = graph.invoke(Command(resume="__cancel__"), thread)  # a person dismissed the question: no model needed
    assert done["route"] == "cancelled" and done["pending_clarification"] is None


@needs_records
def test_a_chat_message_works_like_a_question(studio):
    graph = studio.graph.builder.compile(checkpointer=InMemorySaver())
    out = graph.invoke({"messages": [{"type": "human", "content": "Did I pay the Greenway bill?"}]},
                       {"configurable": {"thread_id": "chat"}})
    assert out["__interrupt__"][0].value["question"].startswith("Which bill do you mean")


@needs_records
def test_a_missing_invoice_is_answered_by_code_and_remembered(studio):
    graph = studio.graph.builder.compile(checkpointer=InMemorySaver())
    thread = {"configurable": {"thread_id": "missing"}}
    out = graph.invoke({"question": "Did I pay invoice NS-9999?"}, thread)
    assert out["path"] == ["resolve", "not_found", "update"]
    assert json.loads(out["last_result"]["text"])["answerability"] == "ABSTAIN"
    assert [m.type for m in graph.get_state(thread).values["messages"]] == ["human", "ai"]


def test_langgraph_json_points_at_the_graph_and_the_env_file():
    config = json.loads((PROJECT / "langgraph.json").read_text())
    path, _, variable = config["graphs"]["c7"].partition(":")
    source = PROJECT / path
    assert source.is_file() and variable == "graph" and f"\n{variable} = " in source.read_text()
    assert (PROJECT / config["dependencies"][0] / "pyproject.toml").is_file()
    assert config["env"] == "./code/.env"  # the file is read by the CLI; it is never opened here


def test_agents_extra_lists_the_cli():
    extras = tomllib.loads((PROJECT / "code" / "pyproject.toml").read_text())["project"]["optional-dependencies"]
    assert any(spec.startswith("langgraph-cli[inmem]") for spec in extras["agents"])
