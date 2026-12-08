from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import get_args

import pytest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'evaluation'))
from c7_support import build_with_model, model_spec_for, recorded_context, stable_run_id
from cashbooks.contracts.evaluation import Configuration, LogRow
from cashbooks.configs.answer import ConfigOutput
from cashbooks.llm.base import LLMResult
from cashbooks.llm.scripted import ScriptedLLM

CAFE = PROJECT / 'data/dev/cafe_01'
C7_READY = 'C7' in get_args(Configuration)


def test_provider_model_specs_and_factory():
    assert model_spec_for('openai', 'qwen2.5:14b-instruct-32k') == 'openai-compatible:qwen2.5:14b-instruct-32k'
    assert model_spec_for('claude', 'test-model') == 'anthropic:test-model'
    assert model_spec_for('scripted', 'scripted') == 'scripted'
    def build(*args, model_spec):
        return model_spec
    assert build_with_model(build, (), 'openai-compatible:example') == 'openai-compatible:example'
    with pytest.raises(SystemExit, match='model_spec'):
        build_with_model(lambda x: x, (1,), 'scripted')


def test_stable_thread_identity_and_workflow_path(tmp_path):
    first = stable_run_id(tmp_path, 'first-run', 'scripted')
    assert stable_run_id(tmp_path, 'later-run', 'scripted') == first
    with pytest.raises(SystemExit, match='model'):
        stable_run_id(tmp_path, 'later-run', 'different')
    context = recorded_context([{'workflow_path': ['resolve', 'answer']}], first + ':Q17')
    assert context[-1] == {'thread_id': 'first-run:Q17', 'workflow_path': ['resolve', 'answer']}


@pytest.mark.skipif(not C7_READY, reason='C7 log contract is not registered yet')
def test_runner_passes_thread_id_only_for_c7_and_logs_and_resumes(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('c7_eval_runner', PROJECT / 'evaluation/run_eval.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    calls = []
    class Config:
        known = set()
        def __init__(self, name):
            self.name = name
            self.state = {}
            self.graph = self
        def _thread(self, thread_id):
            return thread_id
        def _replay(self, history):
            return {'history': list(history)}
        def get_state(self, key):
            from types import SimpleNamespace
            return SimpleNamespace(values=self.state.get(key, {}))
        def update_state(self, key, state, as_node=None):
            self.state[key] = state
        def answer(self, llm, history, question, **kwargs):
            calls.append((self.name, list(history), kwargs))
            if self.name == 'C7':
                self.state[kwargs['thread_id']] = {'visited': True}
            raw = json.dumps({'answerability': 'ABSTAIN', 'answer': "Can't tell.", 'as_of': '2026-09-24'})
            return ConfigOutput(LLMResult(text=raw, model='scripted'),
                                [{'workflow_path': ['resolve', 'answer']}] if self.name == 'C7' else [], self.known)
    model_specs = []
    def factory(bundle, gold, extracted, name, as_of, names, *, model_spec):
        model_specs.append(model_spec)
        return {n: Config(n) for n in names}
    monkeypatch.setattr(runner, 'build_configs', factory)
    monkeypatch.setattr(runner, 'make_llm', lambda *_: ScriptedLLM())
    args = [str(CAFE), '--configs', 'C3', 'C7', '--llm', 'scripted', '--queries', 'Q17', '--out', str(tmp_path)]
    assert runner.main(args) == 0
    rows = [LogRow.model_validate_json(x) for x in (tmp_path / 'log.jsonl').read_text().splitlines()]
    assert model_specs == ['scripted']
    assert all(not kw for name, _, kw in calls if name == 'C3')
    ids = {kw['thread_id'] for name, _, kw in calls if name == 'C7'}
    assert len(ids) == 1 and ids.pop().endswith(':Q17')
    assert all(any(c.get('workflow_path') == ['resolve', 'answer'] for c in r.context) for r in rows if r.configuration == 'C7')
    lines = (tmp_path / 'log.jsonl').read_text().splitlines(keepends=True)
    (tmp_path / 'log.jsonl').write_text(''.join(lines[:-1]))
    before = len(calls)
    assert runner.main(args) == 0
    assert len(calls) == before + 1 and calls[-1][2]['thread_id'].endswith(':Q17')
    assert len(calls[-1][1]) == 2


@pytest.mark.skipif(not C7_READY, reason='C7 log contract is not registered yet')
def test_c7_rows_are_supported_in_summary():
    from cashbooks.scoring import summarize
    obj = dict(query_id='Q01', turn_index=0, turn_text='Example', scenario='cafe_01', business_type='cafe',
               split='dev', configuration='C7', model_version='scripted', prompt_version='test', code_commit='test',
               context=[], raw_response='', parsed_ok=False, expected='ANSWER', success=False,
               scores={'parsed': False}, notes='', latency_ms=0, input_tokens=0, output_tokens=0)
    row = LogRow.model_validate(obj)
    assert summarize([row])['C7']['turns'] == 1


def test_real_graph_checkpoint_restores_history_without_model_calls():
    pytest.importorskip('langgraph')
    if not (PROJECT / 'code/src/cashbooks/configs/c7_graph.py').exists():
        pytest.skip('C7 graph not yet available')
    import sqlite3
    from cashbooks.configs.answer import Turn
    from cashbooks.configs.c7_graph import C7Config
    from cashbooks.store.db import Store
    from c7_support import restore_thread
    from datetime import date
    conn = sqlite3.connect(str(CAFE / 'extracted.sqlite'))
    conn.row_factory = sqlite3.Row
    cfg = C7Config('C7', Store(conn, 'cafe_01'), 'Cafe', date(2026, 9, 24), model_spec='scripted')
    history = [Turn('What about invoice NS-1048?', 'NS-1048 is paid.')]
    key = cfg._thread('resume-test:Q17')
    assert not cfg.graph.get_state(key).values
    restore_thread(cfg, history, 'resume-test:Q17', {'last_list': ['NS-1031', 'NS-1048']})
    state = cfg.graph.get_state(key).values
    assert state['focus']['invoice_number'] == 'NS-1048'
    assert state['last_list'] == ['NS-1031', 'NS-1048']
    assert len(state['messages']) == 2
    restore_thread(cfg, history, 'resume-test:Q17')
    assert len(cfg.graph.get_state(key).values['messages']) == 2


@pytest.mark.skipif(not C7_READY, reason='C7 log contract is not registered yet')
def test_openai_model_spec_reaches_c7_factory(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('c7_openai_runner', PROJECT / 'evaluation/run_eval.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    captured = []
    class Config:
        known = set()
        def __init__(self):
            self.graph = self
        def _thread(self, thread_id):
            return thread_id
        def get_state(self, key):
            from types import SimpleNamespace
            return SimpleNamespace(values={})
        def answer(self, llm, history, question, *, thread_id):
            assert thread_id.endswith(':Q01')
            obj = {'answerability': 'ABSTAIN', 'answer': 'No answer.', 'as_of': '2026-09-24'}
            return ConfigOutput(LLMResult(text=json.dumps(obj), model=llm.model), [{'path': ['resolve', 'update']}], set())
    def factory(bundle, gold, extracted, name, as_of, names, *, model_spec):
        captured.append(model_spec)
        return {'C7': Config()}
    fake = ScriptedLLM()
    fake.model = 'qwen2.5:14b-instruct-32k'
    monkeypatch.setattr(runner, 'make_llm', lambda *_: fake)
    monkeypatch.setattr(runner, 'build_configs', factory)
    assert runner.main([str(CAFE), '--configs', 'C7', '--llm', 'openai', '--model', fake.model,
                        '--queries', 'Q01', '--out', str(tmp_path)]) == 0
    assert captured == ['openai-compatible:qwen2.5:14b-instruct-32k']


@pytest.mark.skipif(not C7_READY, reason='C7 log contract is not registered yet')
def test_scripted_parity_cli(tmp_path):
    import subprocess
    if not (PROJECT / 'code/src/cashbooks/configs/c7_graph.py').exists():
        pytest.skip('C7 graph not yet available')
    pytest.importorskip('langchain')
    proc = subprocess.run([sys.executable, str(PROJECT / 'evaluation/c7_parity_check.py'), '--out', str(tmp_path / 'parity')],
                          cwd=PROJECT, text=True, capture_output=True, check=True)
    assert 'Parity passed' in proc.stdout


@pytest.mark.skipif(not C7_READY, reason='C7 log contract is not registered yet')
def test_real_factory_selects_qwen_model_without_a_call():
    pytest.importorskip('langgraph')
    import sqlite3
    from datetime import date
    from cashbooks.configs.answer import build_configs
    from cashbooks.store.db import Store
    from cashbooks.store.load_gold import load_gold
    gold, _ = load_gold(CAFE)
    conn = sqlite3.connect(str(CAFE / 'extracted.sqlite'))
    conn.row_factory = sqlite3.Row
    extracted = Store(conn, 'cafe_01')
    configs = build_with_model(build_configs, (CAFE, gold, extracted, 'Cafe', date(2026, 9, 24), ['C7']),
                               'openai-compatible:qwen2.5:14b-instruct-32k')
    assert configs['C7'].model_spec == 'openai-compatible:qwen2.5:14b-instruct-32k'
    assert not configs['C7']._runners
