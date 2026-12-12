"""C7 for LangGraph Studio: the workflow on data/dev/cafe_01 in demo mode.

    cd project
    langgraph dev            # see docs/langsmith.md

langgraph.json points Studio at `graph` below. Studio's local server keeps each thread's state itself,
so `graph` is compiled with no checkpointer of its own. In demo mode a question that fits several
bills stops at an interrupt and waits for a choice, as it does in the web demo; Studio shows the
options and resumes with the one you pick.

The exported graph is a small front step around C7's own graph, so a question can be typed as a
chat message or as {"question": "..."} without filling in C7's internal fields:

    prepare   reads the question and sets the demo's defaults (ask when unsure, which model)
    c7        C7's graph, unchanged: resolve, not_found, clarify, agent, update

The model comes from the same settings as the web demo: LLM_MODEL (default claude-haiku-5-5) and
ANTHROPIC_API_KEY, read from the environment or project/code/.env (langgraph.json's "env" loads it).
With no key the graph still loads and the questions that stop at a clarification still run; a question
that needs the model fails at the agent step with a message that names the missing key.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from cashbooks.configs.c7_graph import C7Config, C7State
from cashbooks.llm.claude import DEFAULT_MODEL
from cashbooks.llm.gemini import load_env
from cashbooks.store.db import Store

PROJECT = Path(__file__).resolve().parents[3]
BUNDLE = PROJECT / "data" / "dev" / "cafe_01"


class StudioInput(TypedDict, total=False):
    """What Studio asks for: a chat message, or a question."""

    messages: list
    question: str


def model_spec() -> str:
    """The same rule as ClaudeLLM: LLM_MODEL if it names a Claude model, else the default."""
    load_env()
    model = os.environ.get("LLM_MODEL") or DEFAULT_MODEL
    return f"anthropic:{model if model.startswith('claude') else DEFAULT_MODEL}"


def _has_key() -> bool:
    load_env()
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_API_KEY"))


def _store(business_id: str) -> Store:
    """The café's extracted records in a private in-memory copy that any worker thread may use."""
    source = sqlite3.connect(f"file:{BUNDLE / 'extracted.sqlite'}?mode=ro", uri=True)
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    source.backup(conn)
    source.close()
    conn.row_factory = sqlite3.Row
    return Store(conn, business_id)


def build_c7() -> C7Config:
    """C7 on the café bundle in demo mode. Its own graph carries an in-memory checkpointer; build_graph drops it."""
    if not (BUNDLE / "extracted.sqlite").is_file():
        raise FileNotFoundError(f"{BUNDLE / 'extracted.sqlite'} is missing. Extract the café records first "
                                "(evaluation/extract_bundle.py) or copy the saved file into place.")
    business = json.loads((BUNDLE / "ledger.json").read_text(encoding="utf-8"))["business"]
    return C7Config("C7", _store(business["business_id"]), business["name"],
                    date.fromisoformat(business["evaluation_clock"]),
                    model_spec=model_spec() if _has_key() else None, mode="demo", checkpointer=InMemorySaver())


def build_graph():
    """Studio's graph: `prepare`, then C7's own graph recompiled without a checkpointer."""
    c7 = build_c7().graph.builder.compile()  # no checkpointer: Studio's server supplies persistence
    spec = model_spec()

    def prepare(state: C7State) -> dict:
        messages = state.get("messages") or []
        if messages and messages[-1].type == "human":  # a chat message
            question = messages[-1].content if isinstance(messages[-1].content, str) else str(messages[-1].content)
            added: list = []
        else:  # {"question": ...}
            question = state.get("question") or ""
            added = [HumanMessage(question)]
        return {"messages": added, "question": question, "model_spec": spec, "ask_human": True,
                "route": "", "note": None, "path": [], "last_result": None}

    builder = StateGraph(C7State, input_schema=StudioInput)
    builder.add_node("prepare", prepare)
    builder.add_node("c7", c7)
    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "c7")
    builder.add_edge("c7", END)
    return builder.compile()


graph = build_graph()


if __name__ == "__main__":
    print("Paste into Studio's input (chat mode needs no input at all; just type the question):")
    print(json.dumps({"question": "Did I pay the Greenway bill?"}, indent=2))
