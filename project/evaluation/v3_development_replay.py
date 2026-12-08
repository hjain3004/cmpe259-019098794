"""Replay saved development turns and inspect purchase matching without model calls."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from pathlib import Path

import yaml
from cashbooks.configs.answer import Turn, dialogue_state_for_question
from cashbooks.configs.dialogue_state import resolve_reference
from cashbooks.contracts.tools import SummarizePurchasesArgs
from cashbooks.llm.base import extract_json
from cashbooks.store.db import Store
from cashbooks.tools.more import summarize_purchases

ROOT = Path(__file__).resolve().parents[1]
SETS = [
    ('cafe_01', 'data/dev/cafe_01', '20261206-170228-cafe_01-claude-haiku-5-5'),
    ('plumbing_01', 'data/dev/plumbing_01', '20261206-171006-plumbing_01-claude-haiku-5-5'),
    ('landscaping_01', 'data/test/landscaping_01', '20261206-174642-landscaping_01-claude-haiku-5-5'),
]
ITEMS = {'cafe_01': [('Q14', 'coffee beans'), ('Q15', 'five-pound coffee bags')],
         'plumbing_01': [('Q14', 'copper pipe'), ('Q15', '3/4 in Type L copper pipe lengths')],
         'landscaping_01': [('Q14', 'grass seed'), ('Q15', '50 lb grass seed bags')]}


def display(raw):
    obj = extract_json(raw or '')
    if obj is None:
        return raw, 'unparsed'
    parts = [obj.get('answer', '')]
    for key, label in [('clarifying_question', 'Clarifying question'), ('next_step', 'Next step')]:
        if obj.get(key):
            parts.append(label + ': ' + obj[key])
    return '\n'.join(parts), obj.get('answerability', 'unparsed')


def escape(value):
    return str(value).replace('|', '\\|').replace('\n', ' ')


def run():
    q = yaml.safe_load((ROOT / 'evaluation/queries.yaml').read_text())
    qs = {c['id']: c for c in q['conversations']}
    report = ['# Version 3 development replay', '',
              'The replay uses recorded prior replies, not regenerated conversations. '
              'The match column compares explicit invoice IDs in gold; n/a means gold specifies no invoice ID. '
              'A match does not imply that the answer would pass. Turn indices are zero-based.', '',
              '| Bundle | Config | Turn | User text | v2 type | v3 referent | Gold expected values/evidence | Referent matches gold? |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
    purchase = []
    for name, folder, run_id in SETS:
        bundle = ROOT / folder
        ledger = json.loads((bundle / 'ledger.json').read_text())
        biz = ledger['business']
        as_of = date.fromisoformat(biz['evaluation_clock'])
        connection = sqlite3.connect(str(bundle / 'extracted.sqlite'))
        connection.row_factory = sqlite3.Row
        store = Store(connection, biz['business_id'])
        gold = yaml.safe_load((bundle / 'gold.yaml').read_text())
        rows = [json.loads(line) for line in (ROOT / 'evaluation/results' / run_id / 'log.jsonl').read_text().splitlines()]
        histories = {}
        for row in rows:
            key = (row['configuration'], row['query_id'])
            history = histories.setdefault(key, [])
            if row['turn_index'] > 0 and row['success'] is False:
                state = dialogue_state_for_question(history, row['turn_text'], store, as_of)
                resolution = resolve_reference(state, row['turn_text'])
                referent = resolution.resolved_invoice or resolution.resolved_vendor or 'none'
                entry = gold[row['query_id']]
                turns = entry.get('turns', []) if isinstance(entry, dict) else entry
                # Gold omits unscored setup turns.
                t_idx = sum(1 for t in qs[row['query_id']]['turns'][:row['turn_index']] if t.get('scored', True))
                gt = turns[t_idx] if t_idx < len(turns) else {}
                expected = {'type': qs[row['query_id']]['turns'][row['turn_index']].get('expected'), 'values': gt.get('values', {}), 'evidence': gt.get('evidence', [])}
                ids = {e[4:].upper() for e in expected['evidence'] if e.startswith('inv_')}
                ids.update(str(v).upper() for v in expected['values'].values() if isinstance(v, str) and any(v.upper() == b.invoice_number.upper() for b in store.bills()))
                gold_vendors = {e[3:] for e in expected['evidence'] if e.startswith('vh_')}
                resolved_bill = next((b for b in store.bills() if b.invoice_number.upper() == str(referent).upper()), None)
                if gold_vendors and resolved_bill:
                    verdict = 'yes' if resolved_bill.vendor_id in gold_vendors else 'no'
                elif ids and (referent == 'none' or resolution.resolved_invoice):
                    verdict = 'yes' if str(referent).upper() in ids else 'no'
                else:
                    verdict = 'n/a'
                _, answer_type = display(row['raw_response'])
                cells = [name, row['configuration'], f"{row['query_id']} t{row['turn_index']}", row['turn_text'], answer_type, referent, json.dumps(expected, ensure_ascii=False, separators=(',', ':')), verdict]
                report.append('| ' + ' | '.join(escape(c) for c in cells) + ' |')
            response, _ = display(row['raw_response'])
            history.append(Turn(row['turn_text'], response))
        for qid, item in ITEMS[name]:
            g = gold[qid][0]
            question = g.get('text') or qs[qid]['turns'][0]['text']
            result = summarize_purchases(store, SummarizePurchasesArgs(item=item, date_from=date(2026, 8, 1), date_to=date(2026, 8, 31)))
            purchase.append((name, qid, question, item, result.match_method, result.matched_lines, ', '.join(f'{x.quantity} {x.unit}' for x in result.quantities) or 'none',
                             '; '.join(result.matched_descriptions) or ', '.join(result.evidence_ids) or 'none',
                             ', '.join(f'{x.amount} {x.currency}' for x in result.spend) or 'none', json.dumps(g.get('values', {}))))
        connection.close()
    report += ['', '## Purchase questions', '',
               'The item phrase is supplied explicitly to the tool. August invoice lines are searched; '
               'the listed spend is purchases, not stock. Semantic matches are candidates, not verified equivalences.', '',
               '| Bundle | Turn | Question | Item phrase | Match method | Lines | Quantities | Matched descriptions or evidence | Spend | Gold values |',
               '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    report += ['| ' + ' | '.join(escape(c) for c in row) + ' |' for row in purchase]
    report += ['', 'Q29 in each bundle asks for stock on hand, not purchases; invoice purchase totals cannot establish inventory.', '']
    path = ROOT / 'evaluation/v3_development_report.md'
    path.write_text('\n'.join(report))
    print('wrote', path)


if __name__ == '__main__':
    os.environ.setdefault('HF_HUB_OFFLINE', '1')
    os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
    run()
