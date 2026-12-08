"""The seven read-only tools as LangChain tools (C7).

Names, descriptions and argument schemas are the ones C3 sends to the model.
LangChain does not validate the arguments: they go to run_tool as the model wrote
them, so a bad call gets the same error text as in C3. LangChain is imported when
the tools are built (pip install -e ".[agents]").
"""

from __future__ import annotations

import sqlite3
import threading

from cashbooks.contracts.tools import tool_definitions
from cashbooks.llm.base import ToolCall, simplify_schema
from cashbooks.store.db import Store
from cashbooks.tools.registry import run_tool


def _any_thread_copy(store: Store) -> Store:
    """An in-memory copy of the records. LangGraph runs tools in worker threads, and a
    default SQLite connection refuses to be used outside the thread that opened it."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    store.conn.backup(conn)
    conn.row_factory = sqlite3.Row
    return Store(conn, store.business_id)


def make_langchain_tools(store: Store, calls: list[ToolCall] | None = None) -> list:
    """One LangChain tool per entry in tool_definitions(), in the same order.

    Every call is appended to `calls` when a list is given. The records are copied
    here, so call this from the thread that opened the store.
    """
    from langchain_core.tools import StructuredTool

    records = _any_thread_copy(store)
    lock = threading.Lock()  # one shared connection

    def build(definition: dict):
        name = definition["name"]

        def call(**args) -> str:
            with lock:
                result = run_tool(records, name, args)
                if calls is not None:
                    calls.append(ToolCall(name=name, args=args, result=result))
            return result

        return StructuredTool.from_function(
            func=call, name=name, description=definition["description"],
            args_schema=simplify_schema(definition["input_schema"]),
        )

    return [build(d) for d in tool_definitions()]
