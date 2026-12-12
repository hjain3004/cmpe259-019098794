"""Optional LangSmith tracing for every configuration.

Tracing is off unless the environment turns it on (LANGSMITH_TRACING=true plus
LANGSMITH_API_KEY; LANGSMITH_AGENT_ID and LANGSMITH_AGENT_ENVIRONMENT choose
where the traces go). With it off, every helper here is a no-op that yields an
inert stand-in, so answers, logs and scores are exactly what they were. The
langsmith package is imported only when tracing is on.

Run shape for one answered turn:

    "<config> turn"            chain    (evaluation/run_eval.py, the demo)
      "<config> tool loop"     chain    (C3, C4: llm/claude.py)
        llm                    llm      one per model call, with token usage
        <tool name>            tool     one per tool call
      BM25 search              retriever (C1, C2)
      llm                      llm      (C0)

C5 and C7 are traced by LangChain itself and nest under the same turn run.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
from typing import Any, Iterator

_LOG = logging.getLogger(__name__)
_CONFIGURATION: contextvars.ContextVar[str | None] = contextvars.ContextVar("cashbooks_configuration", default=None)


def tracing_on() -> bool:
    """True when the environment (or an enclosing tracing_context) asks for traces to be sent."""
    try:
        from langsmith import utils
    except ImportError:
        return False
    try:
        return utils.tracing_is_enabled() is True
    except Exception:  # a broken setup must never stop an answer
        return False


def current_configuration() -> str | None:
    """The configuration of the turn being answered, when a turn run is open."""
    return _CONFIGURATION.get()


class Run:
    """Stands in for an open run when tracing is off. Every call does nothing."""

    active = False

    def end(self, outputs: dict | None = None, *, usage: dict | None = None, metadata: dict | None = None) -> None:
        pass

    def documents(self, chunks) -> None:
        pass


class _Live(Run):
    active = True

    def __init__(self, tree):
        self.tree = tree
        self._ended = False

    def end(self, outputs: dict | None = None, *, usage: dict | None = None, metadata: dict | None = None) -> None:
        if usage:
            outputs = {**(outputs or {}), "usage_metadata": usage}
        if metadata:
            self.tree.metadata.update(metadata)
        self.tree.end(outputs=outputs)
        self._ended = True

    def documents(self, chunks) -> None:
        """The reply of a retriever run: passages with their ids, as LangSmith shows documents."""
        self.end({"documents": [{"page_content": c.text, "type": "Document",
                                 "metadata": {"chunk_id": c.chunk_id, "source": c.source}} for c in chunks]})


_OFF = Run()


@contextlib.contextmanager
def _span(name: str, run_type: str, inputs: dict, *, metadata: dict | None = None,
          tags: list[str] | None = None) -> Iterator[Run]:
    if not tracing_on():
        yield _OFF
        return
    try:
        from langsmith import trace

        manager = trace(name, run_type, inputs=inputs, metadata=metadata, tags=tags)
        tree = manager.__enter__()
    except Exception as exc:
        _LOG.debug("tracing unavailable: %s", exc)
        yield _OFF
        return
    run = _Live(tree)
    try:
        yield run
    except BaseException as exc:
        try:
            manager.__exit__(type(exc), exc, exc.__traceback__)
        except Exception as inner:
            _LOG.debug("could not close run: %s", inner)
        raise
    try:
        if not run._ended:
            tree.end()
        manager.__exit__(None, None, None)
    except Exception as exc:
        _LOG.debug("could not close run: %s", exc)


class Turn:
    """The per-turn root run. record() fills in its outputs from a configuration's reply."""

    def __init__(self, run: Run):
        self._run = run

    def end(self, outputs: dict | None = None) -> None:
        self._run.end(outputs)

    def record(self, output) -> None:
        """output is a ConfigOutput: its result carries the text, tool calls, tokens and error."""
        if not self._run.active:
            return
        result = output.result
        self._run.end({"answer": result.text, "tool_calls": [c.name for c in result.tool_calls],
                       "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                       "error": result.error})


@contextlib.contextmanager
def turn_trace(configuration: str, *, question: str | None = None, bundle: str | None = None,
               run_id: str | None = None, query_id: str | None = None, turn_index: int | None = None,
               prompt_version: str | None = None, thread_id: str | None = None) -> Iterator[Turn]:
    """One root run around one answered turn, named "<configuration> turn"."""
    info = {"configuration": configuration, "run_id": run_id, "query_id": query_id, "turn_index": turn_index,
            "prompt_version": prompt_version, "thread_id": thread_id, "bundle": bundle}
    metadata = {k: v for k, v in info.items() if v is not None}
    tags = [t for t in (configuration, bundle) if t]
    token = _CONFIGURATION.set(configuration)
    try:
        with _span(f"{configuration} turn", "chain", {"question": question}, metadata=metadata, tags=tags) as run:
            yield Turn(run)
    finally:
        _CONFIGURATION.reset(token)


def tool_loop_run(messages: list[dict], tool_names: list[str]) -> contextlib.AbstractContextManager[Run]:
    """The chain run around one complete_with_tools call, named after the configuration when a turn is open."""
    name = f"{current_configuration()} tool loop" if current_configuration() else "tool loop"
    return _span(name, "chain", {"messages": messages, "tools": tool_names})


def llm_run(model: str, messages: list[dict], **settings: Any) -> contextlib.AbstractContextManager[Run]:
    metadata = {"ls_provider": "anthropic", "ls_model_name": model, "ls_model_type": "chat"}
    return _span(model, "llm", {"messages": messages, **{k: v for k, v in settings.items() if v is not None}},
                 metadata=metadata)


def tool_run(name: str, args: dict) -> contextlib.AbstractContextManager[Run]:
    return _span(name, "tool", dict(args))


def retriever_run(query: str, k: int | None) -> contextlib.AbstractContextManager[Run]:
    name = f"{current_configuration()} BM25 search" if current_configuration() else "BM25 search"
    return _span(name, "retriever", {"query": query, "k": k})


def usage_metadata(input_tokens: int, output_tokens: int, *, cache_read: int = 0, cache_creation: int = 0) -> dict:
    """LangSmith's usage_metadata. input_tokens already includes the cached tokens, as in ClaudeLLM._usage."""
    usage: dict[str, Any] = {"input_tokens": input_tokens, "output_tokens": output_tokens,
                             "total_tokens": input_tokens + output_tokens}
    details = {k: v for k, v in (("cache_read", cache_read), ("cache_creation", cache_creation)) if v}
    if details:
        usage["input_token_details"] = details
    return usage
