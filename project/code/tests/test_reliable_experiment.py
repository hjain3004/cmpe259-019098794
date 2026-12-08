import json
from datetime import date
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from cashbooks.configs.answer import Turn
from cashbooks.experiments.reliable_tools import ReliableToolConfig, date_interval
from cashbooks.llm.base import LLMResult, ToolCall
from cashbooks.store.db import Store

PROJECT = Path(__file__).resolve().parents[2]
CAFE = PROJECT / 'data/dev/cafe_01'


def make_config():
    conn = sqlite3.connect(CAFE / 'extracted.sqlite')
    conn.row_factory = sqlite3.Row
    return ReliableToolConfig('C3', Store(conn, 'cafe_01'), 'Cafe', date(2026, 9, 24))


def reply(answerability='ANSWER', evidence=None):
    return json.dumps({'answerability': answerability, 'answer': 'From the records.', 'as_of': '2026-09-24',
                       'evidence': evidence or [], 'risk_indicators': [], 'clarifying_question': None})


class Fake:
    model = 'scripted'
    def __init__(self, initial, repair=None, tool_args=None):
        self.initial, self.repair, self.tool_args = initial, repair, tool_args
        self.repairs = 0

    def complete_with_tools(self, system, messages, tools, call_tool, max_calls=6):
        self.messages = messages
        trace = []
        if self.tool_args is not None:
            result = call_tool('list_open_bills', dict(self.tool_args))
            trace.append(ToolCall('list_open_bills', self.tool_args, result))
        return LLMResult(text=self.initial, raw_text=self.initial, model=self.model, tool_calls=trace,
                         input_tokens=10, output_tokens=2, latency_ms=3)

    def complete(self, system, messages, json_schema=None):
        self.repairs += 1
        return LLMResult(text=self.repair or '', model=self.model, input_tokens=4, output_tokens=1, latency_ms=2)


def test_interval_is_conservative_and_crosses_month():
    now = date(2026, 9, 24)
    assert date_interval('What bills are due in the next seven days?', now) == (now, date(2026, 10, 1))
    assert date_interval('What bills are due in the next seven days from October 5?', now) is None
    assert date_interval('Show overdue bills and bills due in the next seven days', now) is None
    assert date_interval('What bills are due in the next seven days?', date(2028, 2, 25))[1] == date(2028, 3, 3)


def test_tool_dates_are_corrected_and_overdue_excluded():
    cfg = make_config()
    fake = Fake(reply('ABSTAIN'), tool_args={'as_of': '2026-09-24', 'due_before': '2026-09-30'})
    result = cfg.answer(fake, [], 'What bills are due in the next seven days?')
    event = result.context[0]['tool_events'][0]
    assert event['requested_args']['due_before'] == '2026-09-30'
    assert event['executed_args']['due_before'] == '2026-10-01'
    payload = json.loads(event['result'])
    assert [b['invoice_number'] for b in payload['bills']] == ['NS-1062']
    assert fake.repairs == 0


def test_invalid_first_reply_repaired_with_exposed_evidence():
    cfg = make_config()
    citation = {'evidence_id': 'span_inv_NS-1062_invoice_number', 'supports': 'invoice'}
    fake = Fake('not json', repair=reply(evidence=[citation]), tool_args={'as_of': '2026-09-24'})
    result = cfg.answer(fake, [], 'What bills are open?')
    attempts = result.context[0]['attempts']
    assert attempts[0]['raw'] == 'not json' and attempts[1]['validation'] == []
    assert fake.repairs == 1 and result.result.error is None
    assert (result.result.input_tokens, result.result.output_tokens) == (14, 3)


def test_unknown_evidence_after_repair_abstains():
    cfg = make_config()
    bad = reply(evidence=[{'evidence_id': 'span_inv_NS-1048_total', 'supports': 'claim'}])
    fake = Fake(bad, repair=bad, tool_args={'as_of': '2026-09-24', 'due_before': '2026-10-01'})
    result = cfg.answer(fake, [], 'What bills are due in the next seven days?')
    assert json.loads(result.result.text)['answerability'] == 'ABSTAIN'
    assert result.result.error and len(result.context[0]['attempts']) == 2
    assert result.result.input_tokens == 14


def test_experiment_runner_writes_distinct_run_and_resumes(tmp_path):
    import subprocess
    import sys
    out = tmp_path / 'experiment'
    cmd = [sys.executable, str(PROJECT / 'evaluation/run_reliable_c3.py'), str(CAFE),
           '--configs', 'C3', '--llm', 'scripted', '--queries', 'Q01', '--out', str(out)]
    first = subprocess.run(cmd, cwd=PROJECT, text=True, capture_output=True, check=True)
    assert (out / 'reliability_experiment.json').exists()
    log = (out / 'log.jsonl').read_text()
    assert 'reliable_c3' in log and 'wrote' in first.stdout
    second = subprocess.run(cmd, cwd=PROJECT, text=True, capture_output=True, check=True)
    assert 'already complete' in second.stdout and (out / 'log.jsonl').read_text() == log


def test_unsupported_amount_is_not_accepted():
    cfg = make_config()
    citation = {'evidence_id': 'span_inv_NS-1062_invoice_number', 'supports': 'invoice'}
    payload = json.loads(reply(evidence=[citation]))
    payload['answer'] = 'Invoice NS-1062 is $99999.99.'
    invalid = json.dumps(payload)
    fake = Fake(invalid, repair=invalid, tool_args={'as_of': '2026-09-24'})
    result = cfg.answer(fake, [], 'What bills are open?')
    assert json.loads(result.result.text)['answerability'] == 'ABSTAIN'
    assert any('unsupported' in item for item in result.context[0]['attempts'][0]['validation'])


def test_due_list_requires_bill_number_in_answer():
    cfg = make_config()
    citation = {'evidence_id': 'span_inv_NS-1062_invoice_number', 'supports': 'invoice'}
    first = json.loads(reply(evidence=[citation]))
    first['answer'] = 'One bill is due on 2026-10-01.'
    fixed = dict(first, answer='NS-1062 is due on 2026-10-01.')
    fake = Fake(json.dumps(first), repair=json.dumps(fixed), tool_args={'as_of': '2026-09-24'})
    result = cfg.answer(fake, [], 'What bills are due in the next seven days?')
    assert fake.repairs == 1
    assert 'NS-1062' in json.loads(result.result.text)['answer']
    assert any('invoice numbers' in issue for issue in result.context[0]['attempts'][0]['validation'])


def test_invoice_total_question_prefetches_full_status():
    cfg = make_config()
    fake = Fake(reply('ABSTAIN'))
    result = cfg.answer(fake, [], 'Show me where the total for NS-1048 came from.')
    event = result.context[0]['tool_events'][0]
    assert event['tool'] == 'get_bill_status'
    value = json.loads(event['result'])
    assert value['subtotal']['amount'] == '777.85' and value['tax']['amount'] == '64.15'
    assert 'PRELOADED READ-ONLY TOOL RESULTS' in fake.messages[-1].text


def test_duplicate_scan_includes_confirmed_and_unconfirmed_payment():
    cfg = make_config()
    initial = json.loads(reply(evidence=[{'evidence_id': 'txn_0102', 'supports': 'payment'}]))
    initial['answer'] = 'No invoices were paid twice.'
    repaired = json.loads(reply(evidence=[{'evidence_id': 'txn_0102', 'supports': 'confirmed payment'},
                                          {'evidence_id': 'txn_0109', 'supports': 'candidate payment'}]))
    repaired['answer'] = 'NS-1031 has a possible duplicate payment; the second payment is unconfirmed.'
    fake = Fake(json.dumps(initial), repair=json.dumps(repaired))
    result = cfg.answer(fake, [], 'Did I pay any invoice twice?')
    assert fake.repairs == 1 and 'NS-1031' in json.loads(result.result.text)['answer']
    assert 'candidate payments are not confirmed' in fake.messages[-1].text.lower()
    assert any('possible duplicate' in x for x in result.context[0]['attempts'][0]['validation'])


def test_total_source_requires_available_subtotal_and_tax():
    cfg = make_config()
    citation = {'evidence_id': 'span_inv_NS-1048_total', 'supports': 'total'}
    first = json.loads(reply(evidence=[citation]))
    first['answer'] = 'NS-1048 totals $842.00.'
    corrected = dict(first, answer='NS-1048 has a subtotal of $777.85 plus $64.15 tax, totaling $842.00.')
    fake = Fake(json.dumps(first), repair=json.dumps(corrected))
    result = cfg.answer(fake, [], 'Show me where the total for NS-1048 came from.')
    assert fake.repairs == 1 and result.result.error is None
    assert any('subtotal and tax' in x for x in result.context[0]['attempts'][0]['validation'])


def test_duplicate_scan_skips_time_qualified_question():
    cfg = make_config()
    fake = Fake(reply('ABSTAIN'))
    result = cfg.answer(fake, [], 'Did I pay any invoice twice last August?')
    assert not any(event['tool'] == 'attention_scan' for event in result.context[0]['tool_events'])


def test_duplicate_query_blocks_guessed_payment_lookup():
    cfg = make_config()
    class Guesser(Fake):
        def complete_with_tools(self, system, messages, tools, call_tool, max_calls=6):
            self.messages = messages
            args = {'amount': '321.50', 'posted_on': '2026-09-19'}
            result = call_tool('match_payments', args)
            return LLMResult(text=reply('ABSTAIN'), model=self.model,
                             tool_calls=[ToolCall('match_payments', args, result)])
    result = cfg.answer(Guesser(''), [], 'Did I pay any invoice twice?')
    call = next(e for e in result.context[0]['tool_events'] if e['tool'] == 'match_payments')
    assert call['executed_args'] is None
    assert 'not established' in json.loads(call['result'])['error']
