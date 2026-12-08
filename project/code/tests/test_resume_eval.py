import importlib.util
from pathlib import Path
import pytest

PROJECT = Path(__file__).resolve().parents[2]


def test_resume_preserves_history_and_does_not_duplicate(tmp_path, monkeypatch):
    from cashbooks.llm.scripted import ScriptedLLM
    spec = importlib.util.spec_from_file_location('resume_test_runner', PROJECT / 'evaluation/run_eval.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    first = ScriptedLLM()
    monkeypatch.setattr(runner, 'make_llm', lambda *_: first)
    args = [str(PROJECT / 'data/dev/cafe_01'), '--configs', 'C1', '--queries', 'Q17', '--llm', 'scripted', '--out', str(tmp_path)]
    assert runner.main(args) == 0
    log = tmp_path / 'log.jsonl'
    lines = log.read_text().splitlines(keepends=True)
    assert len(lines) > 1
    log.write_text(''.join(lines[:-1]))
    second = ScriptedLLM()
    monkeypatch.setattr(runner, 'make_llm', lambda *_: second)
    assert runner.main(args) == 0
    assert len(second.calls) == 1 and len(second.calls[0][1]) > 1
    assert log.read_text().splitlines()[:-1] == ''.join(lines).splitlines()[:-1]
    summary = (tmp_path / 'summary.json').read_bytes()
    assert runner.main(args) == 0
    assert len(second.calls) == 1 and (tmp_path / 'summary.json').read_bytes() == summary
    with pytest.raises(SystemExit, match='inputs or configuration differ'):
        runner.main(args + ['--queries', 'Q18'])


def test_wrapped_output_is_logged_and_restored_on_resume(tmp_path, monkeypatch):
    import json
    from cashbooks.llm.base import LLMResult
    from cashbooks.llm.scripted import ScriptedLLM
    spec = importlib.util.spec_from_file_location('resume_wrapped_runner', PROJECT / 'evaluation/run_eval.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)

    class Wrapped(ScriptedLLM):
        def complete(self, system, messages, json_schema=None):
            self.calls.append((system, messages))
            obj = json.dumps({'answerability': 'ABSTAIN', 'answer': 'No record.', 'as_of': '2026-09-24'})
            return LLMResult(text=obj, raw_text='Reply:\n```json\n' + obj + '\n```', model=self.model)

    first = Wrapped()
    monkeypatch.setattr(runner, 'make_llm', lambda *_: first)
    args = [str(PROJECT / 'data/dev/cafe_01'), '--configs', 'C1', '--queries', 'Q17', '--llm', 'scripted', '--out', str(tmp_path)]
    assert runner.main(args) == 0
    log = tmp_path / 'log.jsonl'
    rows = log.read_text().splitlines(keepends=True)
    saved = json.loads(rows[0])
    assert saved['raw_response'].startswith('Reply:') and saved['parsed_ok']
    assert json.loads(saved['scores']['normalized_response'])['answer'] == 'No record.'
    log.write_text(''.join(rows[:-1]))
    second = Wrapped()
    monkeypatch.setattr(runner, 'make_llm', lambda *_: second)
    assert runner.main(args) == 0
    assert len(second.calls) == 1
    assert any(m.text == 'No record.' for m in second.calls[0][1])
