from datetime import date
from pathlib import Path
import sqlite3
import pytest
from cashbooks.configs.answer import Turn, build_configs
from cashbooks.configs.dialogue_state import DialogueState, resolve_reference
from cashbooks.contracts.tools import SummarizePurchasesArgs
from cashbooks.llm.scripted import ScriptedLLM
from cashbooks.store.db import Store
from cashbooks.store.load_gold import load_gold
from cashbooks.tools.more import summarize_purchases

ROOT = Path(__file__).resolve().parents[2]
CAFE = ROOT / 'data/dev/cafe_01'


def cafe_configs():
    gold, _ = load_gold(CAFE)
    conn = sqlite3.connect(CAFE / 'extracted.sqlite')
    conn.row_factory = sqlite3.Row
    store = Store(conn, 'cafe_01')
    return build_configs(CAFE, gold, store, 'Cafe', date(2026, 9, 24), ['C3'])


@pytest.mark.parametrize(('history', 'question', 'expected'), [
    ([Turn('Bill?', 'GP-221 is unpaid.')], 'Show me the payment.', 'GP-221'),
    ([Turn('List bills', '1. GP-221\n2. GP-228')], 'What is the second one?', 'GP-228'),
    ([Turn('List bills', '1. GP-221\n2. GP-228'), Turn('The second one?', 'GP-228 is unpaid.')], 'What about the one before that?', 'GP-221'),
    ([Turn('Pay it now.', 'No bill was named.')], 'Then draft a verification message.', 'BW-771'),
])
def test_scripted_followup_paths(history, question, expected):
    llm = ScriptedLLM()
    cafe_configs()['C3'].answer(llm, history, question)
    prompt = llm.calls[0][1][-1].text
    assert f'Resolved reference in current question: invoice {expected}' in prompt
    assert 'state the assumption' in prompt


def test_shared_number_remains_ambiguous():
    state = DialogueState(selected_invoice='CP-401', turn_count=1, duplicate_invoices=['CP-401'])
    result = resolve_reference(state, 'Show me the payment.')
    assert result.resolved_invoice is None and 'multiple vendors' in result.ambiguous_reason


def test_multiple_attention_items_remain_ambiguous():
    state = DialogueState(turn_count=1, attention_invoices=['SB-522', 'SUM-44'])
    assert resolve_reference(state, 'Could it be a typo?').ambiguous_reason


def test_semantic_synonym_and_below_threshold(monkeypatch):
    from cashbooks.tools import semantic_purchases as semantic
    class FakeEmbeddings:
        def encode(self, texts, **kwargs):
            return [[1., 0.], [0.8, 0.6], [0.1, 0.995]]
    monkeypatch.setattr(semantic, 'load_model', lambda: FakeEmbeddings())
    result = semantic.semantic_matches('grass seed', ['Fescue Turf Blend', 'copper pipe'])
    assert [i for i, _ in result] == [0]


def test_semantic_result_names_line(monkeypatch):
    from cashbooks.tools import semantic_purchases as semantic
    monkeypatch.setattr(semantic, 'semantic_matches', lambda query, descriptions: [(0, 0.8)])
    store, _ = load_gold(CAFE)
    result = summarize_purchases(store, SummarizePurchasesArgs(item='made up synonym', date_from=date(2026, 8, 1), date_to=date(2026, 8, 31)))
    assert result.match_method == 'meaning' and result.matched_descriptions and result.evidence_ids


def test_scripted_shared_number_requests_clarification():
    from types import SimpleNamespace
    from cashbooks.configs.answer import _history
    class Records:
        def bills(self):
            return [SimpleNamespace(invoice_number='AB-123', vendor_id='a'),
                    SimpleNamespace(invoice_number='AB-123', vendor_id='b')]
    llm = ScriptedLLM(default={'answerability': 'CLARIFY', 'answer': 'Which vendor?',
                               'as_of': '2026-09-24', 'clarifying_question': 'Which vendor?'})
    messages = _history([Turn('Which bill?', 'Invoice AB-123.')], 'Show me the payment.', None,
                        Records(), date(2026, 9, 24))
    result = llm.complete('Respond using the records.', messages)
    assert 'multiple vendors' in messages[-1].text and 'reply CLARIFY' in messages[-1].text
    assert '"CLARIFY"' in result.text


def test_weight_filter_excludes_other_package_size(monkeypatch):
    from cashbooks.tools import semantic_purchases as semantic
    class FakeEmbeddings:
        def encode(self, texts, **kwargs):
            return [[1., 0.], [0.8, 0.6], [0.9, 0.43589]]
    monkeypatch.setattr(semantic, 'load_model', lambda: FakeEmbeddings())
    result = semantic.semantic_matches('five-pound coffee bags', ['Espresso Blend, 5 lb bag', 'Decaf House Blend, 2 lb bag'])
    assert [i for i, _ in result] == [0]
