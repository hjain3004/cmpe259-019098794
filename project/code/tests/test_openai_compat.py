import json
from types import SimpleNamespace as NS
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
