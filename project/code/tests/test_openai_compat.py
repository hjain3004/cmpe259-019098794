import json
from types import SimpleNamespace as NS

import pytest

from cashbooks.llm.base import Message
from cashbooks.llm.openai_compat import OpenAICompatLLM


def response(text=None, calls=None):
    return NS(choices=[NS(message=NS(content=text, tool_calls=calls))], usage=NS(prompt_tokens=3, completion_tokens=2))


def call(name, arguments):
    return NS(id='call1', function=NS(name=name, arguments=arguments))


class Fake:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.requests.append(kw)
        return next(self.replies)


TOOLS = [{'name': 'lookup', 'description': 'Look up a record', 'input_schema': {'type': 'object'}}]


def test_plain_answer():
    result = OpenAICompatLLM(client=Fake([response('{"answerability":"ABSTAIN","answer":"ok"}')])).complete('system', [Message('user', 'hello')])
    assert json.loads(result.text)['answer'] == 'ok'
    assert (result.input_tokens, result.output_tokens, result.error) == (3, 2, None)


def test_two_step_tool_call():
    client = Fake([response(calls=[call('lookup', '{"id":"A"}')]), response('{"answerability":"ABSTAIN","answer":"ok"}')])
    result = OpenAICompatLLM(client=client).complete_with_tools('system', [Message('user', 'hello')], TOOLS, lambda name, args: 'found ' + args['id'])
    assert result.error is None and result.tool_calls[0].result == 'found A'
    assert result.tool_calls[0].args == {'id': 'A'}
    assert (result.input_tokens, result.output_tokens) == (6, 4)
    assert client.requests[1]['messages'][-1]['tool_call_id'] == 'call1'


def test_malformed_tool_call_is_error():
    client = Fake([response(calls=[call('lookup', '{bad')])])
    result = OpenAICompatLLM(client=client).complete_with_tools('s', [], TOOLS, lambda *_: '')
    assert result.error and not result.tool_calls


def test_invalid_json_is_error():
    result = OpenAICompatLLM(client=Fake([response('not json')])).complete('s', [])
    assert result.error and result.text == 'not json' and result.raw_text == 'not json'


def test_extracts_wrapped_reply_and_keeps_original():
    original = 'Here is the reply:\n```json\n{"answerability":"ABSTAIN","answer":"Unknown"}\n```\nDone.'
    client = Fake([response(original)])
    result = OpenAICompatLLM(client=client).complete('s', [])
    assert result.error is None and json.loads(result.text)['answer'] == 'Unknown'
    assert result.raw_text == original
    assert client.requests[0]['response_format'] == {'type': 'json_object'}


def test_does_not_accept_incidental_calculation():
    text = 'The calculation is {"steps":["10-2"],"result":8}.'
    result = OpenAICompatLLM(client=Fake([response(text)])).complete('s', [])
    assert result.error and result.raw_text == text and result.text == text


def test_multiple_reply_objects_remain_an_error():
    text = '{"answerability":"ABSTAIN","answer":"one"} {"answerability":"ABSTAIN","answer":"two"}'
    result = OpenAICompatLLM(client=Fake([response(text)])).complete('s', [])
    assert result.error and result.raw_text == text


def test_bad_tool_call_retains_payload_and_usage():
    client = Fake([response(calls=[call('lookup', '{bad')])])
    result = OpenAICompatLLM(client=client).complete_with_tools('s', [], TOOLS, lambda *_: '')
    assert result.error and '{bad' in result.raw_text
    assert (result.input_tokens, result.output_tokens) == (3, 2)


def test_failure_after_a_tool_preserves_trace_and_last_text():
    client = Fake([response(calls=[call('lookup', '{"id":"A"}')]), response('incomplete {')])
    result = OpenAICompatLLM(client=client).complete_with_tools('s', [], TOOLS, lambda *_: 'found')
    assert result.error and result.raw_text == 'incomplete {'
    assert result.tool_calls[0].result == 'found' and result.input_tokens == 6


def test_bad_tool_call_retains_content_and_arguments():
    client = Fake([response('I will look it up', [call('lookup', '{bad')])])
    result = OpenAICompatLLM(client=client).complete_with_tools('s', [], TOOLS, lambda *_: '')
    assert result.error
    raw = json.loads(result.raw_text)
    assert raw['content'] == 'I will look it up'
    assert raw['tool_calls'][0]['arguments'] == '{bad'


ANSWER = '{"answerability":"ABSTAIN","answer":"ok"}'
BUDGET = 'Tool budget reached. Answer now from the tool results above, in the required JSON format.'


def lookups(n):
    return response(calls=[call('lookup', '{}') for _ in range(n)])


def run_tools(*replies):
    client, ran = Fake(replies), []
    result = OpenAICompatLLM(client=client).complete_with_tools(
        's', [Message('user', 'hello')], TOOLS, lambda name, args: ran.append(name) or 'found')
    assert len(ran) == len(result.tool_calls)
    return result, client.requests


@pytest.mark.parametrize('batches, executed', [
    ([7], 0),                 # too many in the first message
    ([4, 3], 4),              # a later message crosses the limit
    ([1, 1, 1, 1, 1, 1, 1], 6),  # the server ignores tool_choice once the budget is used up
])
def test_over_budget_calls_are_not_run_and_a_final_answer_is_asked_for(batches, executed):
    result, requests = run_tools(*map(lookups, batches), response(ANSWER))
    assert result.error is None and json.loads(result.text)['answer'] == 'ok'
    assert len(result.tool_calls) == executed and len(requests) == len(batches) + 1
    assert (result.input_tokens, result.output_tokens) == (3 * len(requests), 2 * len(requests))
    assert requests[-1]['tool_choice'] == 'none' and requests[-1]['tools'] == requests[0]['tools']
    messages = requests[-1]['messages']
    # The refused assistant message is not kept, so every tool call left has its result.
    assert sum(len(m.get('tool_calls', [])) for m in messages) == executed
    assert sum(m['role'] == 'tool' for m in messages) == executed
    if executed:
        assert messages[-1] == {'role': 'user', 'content': BUDGET}
    else:  # merged, so that roles still alternate
        assert messages == [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'hello\n\n' + BUDGET}]


def test_tool_calls_on_the_final_request_are_an_error():
    result, requests = run_tools(lookups(7), lookups(1))
    assert 'budget exceeded' in result.error and len(requests) == 2 and not result.tool_calls


def test_using_exactly_the_budget_adds_no_message():
    result, requests = run_tools(lookups(6), response(ANSWER))
    assert result.error is None and len(result.tool_calls) == 6
    assert 'tool_choice' not in requests[0] and requests[1]['tool_choice'] == 'none'
    assert requests[1]['messages'][-1]['role'] == 'tool'


def test_tool_call_when_no_tools_were_offered_is_an_error():
    client = Fake([lookups(1)])
    result = OpenAICompatLLM(client=client).complete('s', [Message('user', 'hello')])
    assert 'not requested' in result.error and len(client.requests) == 1
