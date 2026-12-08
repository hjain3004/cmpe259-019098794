"""OpenAI-compatible chat endpoint, including bounded tool calls."""
from __future__ import annotations

import json
import os
import time
from typing import Callable

from cashbooks.llm.base import LLMResult, Message, ToolCall

DEFAULT_MODEL = 'qwen2.5:7b-instruct-32k'
# The wording the Claude client uses.
BUDGET_REACHED = 'Tool budget reached. Answer now from the tool results above, in the required JSON format.'


def _json_reply(text: str, *, extraction: bool = False) -> str | None:
    """Extract a unique complete reply object while rejecting incidental objects."""
    decoder = json.JSONDecoder()
    candidates = []
    i = 0
    while i < len(text):
        start = text.find('{', i)
        if start < 0:
            break
        try:
            obj, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            i = start + 1
            continue
        if isinstance(obj, dict) and (extraction or ('answerability' in obj and 'answer' in obj)):
            candidates.append(text[start:end])
        i = end
    return candidates[0] if len(candidates) == 1 else None


def _tool_call_text(calls, content: str = "") -> str:
    """Retain provider tool-call payloads when no content string is available."""
    out = []
    for call in calls:
        function = getattr(call, 'function', None)
        out.append({'id': getattr(call, 'id', None), 'name': getattr(function, 'name', None),
                    'arguments': getattr(function, 'arguments', None)})
    return json.dumps({'content': content, 'tool_calls': out}, ensure_ascii=False, default=str)


class OpenAICompatLLM:
    def __init__(self, model: str | None = None, *, client=None):
        self.model = model or os.environ.get('LLM_MODEL') or DEFAULT_MODEL
        if client is None:
            from openai import OpenAI
            client = OpenAI(base_url=os.environ.get('OPENAI_BASE_URL', 'http://localhost:11434/v1'),
                            api_key=os.environ.get('OPENAI_API_KEY', 'ollama'), timeout=180.0)
        self._client = client

    @staticmethod
    def _messages(system: str, messages: list[Message]) -> list[dict]:
        return [{'role': 'system', 'content': system}] + [
            {'role': 'assistant' if m.role in ('model', 'assistant') else 'user',
             'content': m.text or '(no reply)'} for m in messages]

    def _run(self, system, messages, tools=None, call_tool=None, max_calls=6, json_schema=None):
        start = time.monotonic()
        trace = []
        tin = tout = 0
        last_text = ''
        final = False  # the over-budget request for an answer has been made
        msgs = self._messages(system, messages)
        api_tools = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'],
                      'parameters': t['input_schema']}} for t in (tools or [])]
        try:
            while True:
                kw = {'model': self.model, 'messages': msgs}
                if api_tools:
                    kw['tools'] = api_tools
                    if final or len(trace) >= max_calls:
                        kw['tool_choice'] = 'none'
                elif json_schema is not None:
                    kw['response_format'] = {'type': 'json_schema', 'json_schema':
                                             {'name': 'record_extraction', 'schema': json_schema}}
                else:
                    kw['response_format'] = {'type': 'json_object'}
                response = self._client.chat.completions.create(**kw)
                usage = getattr(response, 'usage', None)
                tin += (getattr(usage, 'prompt_tokens', 0) or 0)
                tout += (getattr(usage, 'completion_tokens', 0) or 0)
                msg = response.choices[0].message
                calls = getattr(msg, 'tool_calls', None) or []
                content = getattr(msg, 'content', None) or ''
                last_text = _tool_call_text(calls, content) if calls else content
                if not calls:
                    normalized = _json_reply(content, extraction=json_schema is not None)
                    if normalized is None:
                        raise ValueError('response did not contain exactly one valid reply JSON object')
                    return LLMResult(text=normalized, raw_text=content, model=self.model, input_tokens=tin, output_tokens=tout,
                                     latency_ms=int((time.monotonic() - start) * 1000), tool_calls=trace)
                if not api_tools or final:
                    raise ValueError('tool call budget exceeded or tool call not requested')
                if len(trace) + len(calls) > max_calls:
                    # As in the Claude client: run none of these calls, drop the message, ask for the answer.
                    final = True
                    if msgs[-1]['role'] == 'user':  # keep roles alternating
                        msgs[-1] = {'role': 'user', 'content': msgs[-1]['content'] + '\n\n' + BUDGET_REACHED}
                    else:
                        msgs.append({'role': 'user', 'content': BUDGET_REACHED})
                    continue
                serialized = []
                parsed = []
                names = {t['function']['name'] for t in api_tools}
                for call in calls:
                    name, call_id = call.function.name, call.id
                    args = json.loads(call.function.arguments)
                    if not call_id or name not in names or not isinstance(args, dict):
                        raise ValueError('malformed tool call')
                    serialized.append({'id': call_id, 'type': 'function', 'function':
                                       {'name': name, 'arguments': call.function.arguments}})
                    parsed.append((call_id, name, args))
                msgs.append({'role': 'assistant', 'content': getattr(msg, 'content', None), 'tool_calls': serialized})
                for call_id, name, args in parsed:
                    result = call_tool(name, args)
                    trace.append(ToolCall(name=name, args=args, result=result))
                    msgs.append({'role': 'tool', 'tool_call_id': call_id, 'content': result})
        except Exception as exc:
            return LLMResult(text=last_text, raw_text=last_text, model=self.model, error=f'{type(exc).__name__}: {exc}',
                             input_tokens=tin, output_tokens=tout, tool_calls=trace,
                             latency_ms=int((time.monotonic() - start) * 1000))

    def complete(self, system: str, messages: list[Message], json_schema: dict | None = None) -> LLMResult:
        return self._run(system, messages, json_schema=json_schema)

    def complete_with_tools(self, system: str, messages: list[Message], tools: list[dict],
                            call_tool: Callable[[str, dict], str], max_calls: int = 6) -> LLMResult:
        return self._run(system, messages, tools=tools, call_tool=call_tool, max_calls=max_calls)
