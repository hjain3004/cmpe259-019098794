"""C7's answering loop: C3's tools and system prompt on LangChain's create_agent.

The rules are C3's (llm/claude.py): the same requests, tool budget, post-processing
and prompt caching, and no second try for a malformed reply. The one addition is a
reply tool whose arguments are the AssistantResponse contract. The model may call it
or write the JSON as text, as the prompt asks; only the final call after the tool
budget is spent forces it. LangChain is imported when a runner is built
(pip install -e ".[agents]").
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date

from cashbooks.configs.answer import MAX_TOOL_CALLS
from cashbooks.contracts.postprocess import postprocess
from cashbooks.contracts.response import AssistantResponse
from cashbooks.llm.base import ToolCall
from cashbooks.llm.claude import MAX_TOKENS
from cashbooks.llm.gemini import load_env
from cashbooks.llm.openai_compat import _json_reply
from cashbooks.store.db import Store
from cashbooks.tools.lc_tools import make_langchain_tools
from cashbooks.tools.registry import run_tool

REPLY_TOOL = AssistantResponse.__name__
BUDGET_SPENT = "Tool budget reached. Answer now from the tool results above, in the required JSON format."  # as in C3
REPLY_TOO_EARLY = "Not taken as the reply, because other tools were called with it. Reply after reading their results."
CACHE = {"cache_control": {"type": "ephemeral"}}


@dataclass
class LCTurnResult:
    response: AssistantResponse | None
    raw_text: str = ""  # the reply as JSON before post-processing, or the model's final text
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    error: str | None = None


def make_chat_model(model_spec: str):
    """"anthropic:<model id>" or "openai-compatible:<model name>" -> a LangChain chat model."""
    provider, _, name = model_spec.partition(":")
    if provider == "anthropic" and name:
        from langchain_anthropic import ChatAnthropic

        load_env()
        key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_API_KEY")
        if not key:
            raise RuntimeError("Set ANTHROPIC_API_KEY in project/code/.env")
        return ChatAnthropic(model=name, api_key=key, max_tokens=MAX_TOKENS, max_retries=6, timeout=180.0)
    if provider == "openai-compatible" and name:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=name, base_url=os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"),
                          api_key=os.environ.get("OPENAI_API_KEY", "ollama"), timeout=180.0, use_responses_api=False)
    raise ValueError(f"unknown model spec {model_spec!r}: use anthropic:<model id> or openai-compatible:<model name>")


class LCAgentRunner:
    """Answers one turn at a time. Build it in the thread that opened the store; run() works from any thread."""

    def __init__(self, model_spec: str, store: Store, system_prompt: str, max_tool_calls: int = MAX_TOOL_CALLS):
        from langchain.agents import create_agent
        from langchain.agents.middleware import after_model, wrap_model_call, wrap_tool_call
        from langchain.agents.structured_output import OutputToolBinding, ToolStrategy
        from langchain_core.messages import SystemMessage

        self.model_spec, self.max_tool_calls = model_spec, max_tool_calls
        self.known = store.evidence_ids()
        today = re.search(r'"as_of": "(\d{4}-\d\d-\d\d)"', system_prompt)
        self.as_of = date.fromisoformat(today.group(1)) if today else None  # fills a missing as_of, as in C3
        self._lock = threading.Lock()  # the per-turn fields below belong to one run() at a time
        self._calls: list[ToolCall] = []
        self._reset()

        self.tools = make_langchain_tools(store, self._calls)
        system = system_prompt
        if model_spec.startswith("anthropic:"):
            # Cache the shared prefix at the two places C3 marks: the system prompt and the last data tool.
            system = SystemMessage([{"type": "text", "text": system_prompt, **CACHE}])
            self.tools[-1] = self.tools[-1].model_copy(update={"extras": CACHE})
        strategy = ToolStrategy(AssistantResponse)
        self._reply_tool = OutputToolBinding.from_schema_spec(strategy.schema_specs[0]).tool
        self.agent = create_agent(
            model=make_chat_model(model_spec),
            tools=self.tools,
            system_prompt=system,
            response_format=strategy,
            middleware=[
                wrap_model_call(self._call_model),
                wrap_tool_call(self._call_tool),
                after_model(can_jump_to=["model", "end"])(self._after_model),
            ],
        )

    def _reset(self) -> None:
        self._calls.clear()
        self._requested = 0
        self._budget_spent = False

    def _call_model(self, request, handler):
        """Offer the reply tool without forcing it. With a response_format on the request, the framework
        sends tool_choice "any", which makes the model call a tool every time; C3 leaves it free."""
        return handler(request.override(
            response_format=None,
            tools=[*request.tools, self._reply_tool],
            tool_choice=REPLY_TOOL if self._budget_spent else None,
        ))

    def _call_tool(self, request, handler):
        """A call to a tool that does not exist gets C3's error text and is recorded like any other."""
        if request.tool is not None:
            return handler(request)
        from langchain_core.messages import ToolMessage

        call = request.tool_call
        result = run_tool(None, call["name"], call["args"])  # an unknown name never reaches the store
        self._calls.append(ToolCall(name=call["name"], args=call["args"], result=result))
        return ToolMessage(result, tool_call_id=call["id"], name=call["name"])

    def _after_model(self, state, runtime) -> dict | None:
        """Run the requested tools, refuse them and ask for the final reply, or stop."""
        from langchain_core.messages import ToolMessage

        message = _last_ai(state["messages"])
        requested = [c for c in message.tool_calls if c["name"] != REPLY_TOOL]
        if self._budget_spent or not requested:
            return {"jump_to": "end"}
        if self._requested + len(requested) > self.max_tool_calls:
            self._budget_spent = True
            refusals = [ToolMessage(BUDGET_SPENT, tool_call_id=c["id"], name=c["name"]) for c in message.tool_calls]
            return {"messages": refusals, "jump_to": "model"}
        self._requested += len(requested)
        early = [ToolMessage(REPLY_TOO_EARLY, tool_call_id=c["id"], name=c["name"], status="error")
                 for c in message.tool_calls if c["name"] == REPLY_TOOL]
        return {"messages": early} if early else None

    def run(self, messages: list) -> LCTurnResult:
        """messages: LangChain messages, earlier turns first and the new user message last."""
        from langchain_core.messages import AIMessage

        with self._lock:
            self._reset()
            started = time.monotonic()
            state: dict = {"messages": []}
            earlier: int | None = None
            error: str | None = None
            # Each round takes at most three graph steps; the hooks above normally stop the run first.
            # One worker keeps parallel tool calls in the order the model asked for them.
            config = {"recursion_limit": 3 * (self.max_tool_calls + 3), "max_concurrency": 1}
            try:
                # Streaming keeps the latest state when a later step fails.
                for state in self.agent.stream({"messages": list(messages)}, config, stream_mode="values"):
                    if earlier is None:
                        earlier = len(state["messages"])
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
            latency_ms = int((time.monotonic() - started) * 1000)
            calls, budget_spent = list(self._calls), self._budget_spent

        new = [m for m in state["messages"][earlier or 0:] if isinstance(m, AIMessage)]
        raw, response = "", None
        if error is None:
            raw = _reply_json(new[-1]) if new else ""
            text = raw
            if self.model_spec.startswith("openai-compatible:"):
                text = _json_reply(raw) or raw  # C3 also finds the JSON inside a local model's prose
            if raw:
                checked = postprocess(text, self.known, default_as_of=self.as_of)
                response = checked.response
                error = None if response else "; ".join(checked.issues)
            else:
                error = "the model returned no reply"
            if error and budget_spent:
                error = f"after the tool budget was spent: {error}"
        usage = [m.usage_metadata for m in new if m.usage_metadata]
        return LCTurnResult(
            response=response, raw_text=raw, tool_calls=calls, latency_ms=latency_ms, error=error,
            input_tokens=sum(u["input_tokens"] for u in usage), output_tokens=sum(u["output_tokens"] for u in usage),
        )


def _last_ai(messages: list):
    return next(m for m in reversed(messages) if m.type == "ai")


def _reply_json(message) -> str:
    """The reply a model message carries: the contract tool's arguments, else its text."""
    for call in message.tool_calls:
        if call["name"] == REPLY_TOOL:
            return json.dumps(call["args"])
    for call in message.invalid_tool_calls:
        if call["name"] == REPLY_TOOL:
            return call["args"] or ""
    return str(message.text)
