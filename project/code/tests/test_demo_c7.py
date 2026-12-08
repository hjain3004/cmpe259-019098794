"""Offline C7 web integration and isolated browser fixture."""
from __future__ import annotations
import json
import sys
import threading
import urllib.error
import urllib.request
import pytest
from cashbooks.configs.answer import ConfigOutput
from cashbooks.demo.session import ChatSession
from cashbooks.demo.rehearsal import rehearsal_llm
from cashbooks.demo.web import CONFIGS, PROJECT, DemoService, make_server
from cashbooks.llm.base import LLMResult, ToolCall


class StubC7:
    def __init__(self, **kwargs):
        assert kwargs['mode'] == 'demo'
        self.calls = []

    def start_turn(self, thread_id, question):
        self.calls.append(('start', thread_id, question))
        if question == 'What date was it paid?':
            return self._answer(thread_id)
        return {'type': 'clarify', 'question': 'Which Northside bill do you mean?',
                'options': [{'label': 'NS-1048 — paid in September', 'value': 'NS-1048'},
                            {'label': 'NS-1062 — due October 1', 'value': 'NS-1062'}]}

    def resume(self, thread_id, value):
        self.calls.append(('resume', thread_id, value))
        if value == '__cancel__':
            return {'type': 'cancelled'}
        return self._answer(thread_id)

    def _answer(self, thread_id):
        reply = {'answerability': 'ANSWER', 'answer': 'NS-1048 was paid on September 12, 2026. Its balance is $0.00 USD.',
                 'as_of': '2026-09-24', 'evidence': [{'evidence_id': 'txn_0193', 'supports': 'The matching debit records payment.'}]}
        return {'type': 'answer', 'output': ConfigOutput(
            result=LLMResult(text=json.dumps(reply), latency_ms=12,
                             tool_calls=[ToolCall('get_bill_status', {'invoice_number': 'NS-1048'}, '{"state":"paid"}')]),
            known_evidence={'txn_0193'},
            context=[{'path': ['resolve_entities', 'clarify', 'agent', 'verify'], 'thread_id': thread_id}])}


def stub_session(_):
    session = ChatSession(PROJECT / 'data/dev/cafe_01', 'C3', rehearsal_llm())
    session.config_name = 'C7'
    return session


@pytest.fixture
def c7_app(monkeypatch):
    monkeypatch.setattr('cashbooks.demo.web._load_c7_config', lambda: StubC7)
    monkeypatch.setattr('cashbooks.demo.web._load_c7_cancel_value', lambda: '__cancel__')
    app = DemoService(mode='live', session_factory=stub_session)
    yield app
    for sid in list(app.sessions):
        app.discard(sid)


def test_c7_clarification_resume_and_memory_send_only_new_question(c7_app):
    sid = c7_app.create('C7')
    clarify = c7_app.ask(sid, 'Was the Northside bill paid?')
    assert clarify['type'] == 'clarify' and len(clarify['options']) == 2
    assert c7_app.sessions[sid].session.history == []
    for invalid in ['unknown', {'bad': 'value'}]:
        with pytest.raises(ValueError, match='available options'):
            c7_app.resume(sid, invalid)
    answer = c7_app.resume(sid, 'NS-1048')
    assert answer['type'] == 'answer' and answer['ok']
    assert answer['config'] == 'C7' and answer['kind'] == 'ANSWER'
    assert answer['workflow_path'] == ['resolve_entities', 'clarify', 'agent', 'verify']
    assert answer['tools'][0]['name'] == 'get_bill_status'
    assert answer['sources'][0]['evidence_id'] == 'txn_0193'
    assert c7_app.sessions[sid].cited_supports['txn_0193']
    assert 'thread_id' not in json.dumps(answer)
    c7_app.ask(sid, 'What date was it paid?')
    assert c7_app.sessions[sid].workflow.calls == [
        ('start', sid, 'Was the Northside bill paid?'), ('resume', sid, 'NS-1048'),
        ('start', sid, 'What date was it paid?')]
    with pytest.raises(ValueError, match='no clarification'):
        c7_app.resume(sid, 'NS-1048')


def test_c7_threads_are_isolated_and_reset_removes_pending(c7_app):
    a, b = c7_app.create('C7'), c7_app.create('C7')
    c7_app.ask(a, 'Was it paid?')
    assert c7_app.sessions[b].workflow is None
    c7_app.sessions[a].lock.acquire()
    try:
        with pytest.raises(ValueError, match='already running'):
            c7_app.resume(a, 'NS-1048')
    finally:
        c7_app.sessions[a].lock.release()
    c7_app.discard(a)
    with pytest.raises(ValueError, match='expired'):
        c7_app.resume(a, 'NS-1048')
    assert c7_app.sessions[b].pending_choices is None


def test_c7_rehearsal_does_not_import_or_call_workflow(monkeypatch):
    def forbidden():
        raise AssertionError('rehearsal must not load the workflow')
    monkeypatch.setattr('cashbooks.demo.web._load_c7_config', forbidden)
    app = DemoService(mode='rehearsal')
    sid = app.create('C7')
    try:
        for question in ('Did I already pay invoice NS-1048?', 'What date was it paid?', 'Pay it now.'):
            result = app.ask(sid, question)
            assert result['type'] == 'answer' and result['config'] == 'C7'
            assert result['mode'] == 'rehearsal' and result['latency_ms'] is None
            assert result['workflow_path'] == []
        assert app.sessions[sid].workflow is None
        with pytest.raises(ValueError, match='no clarification'):
            app.resume(sid, 'NS-1048')
    finally:
        app.discard(sid)


def test_c7_missing_dependencies_leave_previous_session_usable(monkeypatch):
    app = DemoService(mode='live')
    sid = app.create('C3')
    def missing():
        raise ValueError('C7 is unavailable. Install its LangChain and LangGraph dependencies and restart the server.')
    monkeypatch.setattr('cashbooks.demo.web._load_c7_config', missing)
    try:
        with pytest.raises(ValueError, match='dependencies'):
            app.create('C7')
        assert sid in app.sessions
    finally:
        app.discard(sid)


def request(url, body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['X-CashBooks-Token'] = token
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    return urllib.request.urlopen(req)


def test_c7_http_clarify_resume_and_token_protection(c7_app):
    server = make_server(0, service=c7_app)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    url = f'http://127.0.0.1:{server.server_port}'
    try:
        meta = json.load(request(url + '/api/meta'))
        assert next(c for c in meta['configs'] if c['id'] == 'C7')['name'] == CONFIGS['C7'][0]
        token = meta['token']
        sid = json.load(request(url + '/api/session', {'config': 'C7'}, token))['session']
        payload = json.load(request(url + '/api/ask', {'session': sid, 'question': 'Was it paid?'}, token))
        assert payload['type'] == 'clarify'
        with pytest.raises(urllib.error.HTTPError) as error:
            request(url + '/api/resume', {'session': sid, 'value': 'NS-1048'})
        assert error.value.code == 403
        payload = json.load(request(url + '/api/resume', {'session': sid, 'value': 'NS-1048'}, token))
        assert payload['type'] == 'answer' and payload['ok']
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


class BrowserRehearsalService(DemoService):
    """Test-only deterministic clarification fixture for browser inspection."""
    def __init__(self):
        super().__init__(mode='rehearsal')

    def create(self, config):
        sid = super().create(config)
        if config == 'C7':
            self.sessions[sid].workflow_class = StubC7
        return sid

    def _uses_c7(self, conversation):
        return conversation.session.config_name == 'C7'


if __name__ == '__main__' and '--browser-server' in sys.argv:
    import cashbooks.demo.web as web
    web._load_c7_cancel_value = lambda: '__cancel__'
    server = make_server(0, service=BrowserRehearsalService())
    print(f'C7 test rehearsal: http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


def test_cancel_and_new_question_keep_same_thread_and_one_shared_workflow(c7_app):
    sid = c7_app.create('C7')
    c7_app.ask(sid, 'Was it paid?')
    shared = c7_app.sessions[sid].workflow
    assert c7_app.resume(sid, '__cancel__')['type'] == 'cancelled'
    assert c7_app.sessions[sid].pending_choices is None
    assert c7_app.ask(sid, 'What date was it paid?')['ok']
    c7_app.ask(sid, 'Which Northside bill?')
    assert c7_app.ask(sid, 'What date was it paid?')['ok']
    assert c7_app.sessions[sid].pending_choices is None
    second = c7_app.create('C7')
    c7_app.discard(sid)
    assert c7_app.ask(second, 'What date was it paid?')['ok']
    assert c7_app.sessions[second].workflow is shared
    assert shared.calls[-1] == ('start', second, 'What date was it paid?')
    assert c7_app._c7_runtime.extracted_store.bills()
