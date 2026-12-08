"""Offline chat-model bridge for the C7 plumbing check."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from cashbooks.llm.base import Message
from cashbooks.llm.scripted import ScriptedLLM


class ScriptedChatModel(BaseChatModel):
    """Wrap the deterministic scripted implementation as a LangChain chat model."""

    scripted: Any = Field(default_factory=ScriptedLLM, exclude=True)

    @property
    def _llm_type(self) -> str:
        return 'scripted'

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        history = [Message('model' if m.type == 'ai' else 'user', str(m.content)) for m in messages]
        output = self.scripted.complete('', history)
        payload = json.loads(output.text)
        message = AIMessage(content='', tool_calls=[{'name': 'AssistantResponse', 'args': payload,
                                                     'id': 'scripted-' + uuid4().hex, 'type': 'tool_call'}])
        return ChatResult(generations=[ChatGeneration(message=message)])
