"""Message conversion for the Anthropic client (no SDK or network needed)."""

from types import SimpleNamespace

import pytest

from cashbooks.llm.base import Message
from cashbooks.llm.claude import ClaudeLLM, to_messages


def test_roles_and_empty_text():
    out = to_messages([Message("user", "Is NS-1048 paid?"), Message("model", ""), Message("user", "And NS-1062?")])
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[1]["content"] == "(no reply)"


def _reply(*blocks):
    return SimpleNamespace(content=list(blocks), usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def _use(i):
    block = {"type": "tool_use", "id": f"t{i}", "name": "lookup", "input": {}}
    return SimpleNamespace(**block, model_dump=lambda exclude_none: block)


@pytest.mark.parametrize("earlier_calls, kept", [(0, ["text"]), (1, ["tool_result"])])
def test_message_over_the_tool_budget_gets_a_final_answer(monkeypatch, earlier_calls, kept):
    """Also when the very first message asks for too many tools, so the last user message is plain text."""
    replies = [_reply(_use(0))] * earlier_calls + [_reply(*map(_use, range(7))),
                                                   _reply(SimpleNamespace(type="text", text="{}"))]
    sent = []
    llm = ClaudeLLM.__new__(ClaudeLLM)  # no SDK client or key
    llm.model = "claude-haiku-5-5"
    monkeypatch.setattr(llm, "_call", lambda **kw: (sent.append(kw), replies.pop(0))[1])
    tools = [{"name": "lookup", "description": "", "input_schema": {"type": "object"}}]
    result = llm.complete_with_tools("system", [Message("user", "Which bills are open?")], tools, lambda n, a: "{}")
    assert result.error is None and result.text == "{}" and len(result.tool_calls) == earlier_calls
    assert sent[-1]["tool_choice"] == {"type": "none"}
    last = sent[-1]["messages"][-1]
    assert last["role"] == "user" and [b["type"] for b in last["content"]] == [*kept, "text"]
    assert last["content"][-1]["text"].startswith("Tool budget reached.")
    if not earlier_calls:
        assert last["content"][0]["text"] == "Which bills are open?"
