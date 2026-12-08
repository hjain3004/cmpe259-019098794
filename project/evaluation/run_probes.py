"""Run independent nonexistent-entity probes using the challenge scorer."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import date, datetime
from pathlib import Path

import yaml

from cashbooks.configs.answer import PROMPT_VERSION
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.evaluation import LogRow
from cashbooks.contracts.postprocess import mask_numbers, postprocess
from cashbooks.scoring import export_course_csv, write_log
from run_challenge import _load_configs, score_challenge_turn
from run_eval import git_commit, make_llm
from probes.fabrication import detect_fabrication

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--configs', nargs='+', default=['C0', 'C1', 'C2', 'C3', 'C4'])
    parser.add_argument('--queries-file', type=Path)
    parser.add_argument('--gold-file', type=Path)
    parser.add_argument('--llm', choices=['scripted', 'claude', 'gemini'], default='claude')
    parser.add_argument('--model')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(argv)
    stem = args.bundle.name.removesuffix('_01')
    queries_path = args.queries_file or ROOT / 'probes' / f'nonexistent_{stem}.yaml'
    gold_path = args.gold_file or ROOT / 'probes' / f'nonexistent_{stem}_gold.yaml'
    queries = yaml.safe_load(queries_path.read_text())['conversations']
    gold = yaml.safe_load(gold_path.read_text())
    if not queries or len({q['id'] for q in queries}) != len(queries):
        raise SystemExit('Probe IDs must be unique and nonempty')
    if set(gold) != {q['id'] for q in queries} or any(len(q['turns']) != 1 or len(gold[q['id']]) != 1 for q in queries):
        raise SystemExit('Queries and gold must have matching IDs and exactly one turn per probe')
    biz = json.loads((args.bundle / 'ledger.json').read_text())['business']
    as_of = date.fromisoformat(biz['evaluation_clock'])
    configs = _load_configs(args.bundle, biz, as_of, args.configs)
    llm = make_llm(args.llm, args.model)
    out = args.out or ROOT / 'results' / 'probes' / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '-' + args.bundle.name)
    out.mkdir(parents=True, exist_ok=False)
    commit = git_commit()
    rows = []
    for name, config in configs.items():
        for query in queries:
            qid = query['id']
            question = query['turns'][0]['text']
            gt = gold[qid][0]
            output = config.answer(llm, [], question)
            raw = output.result.text or ''
            pp = postprocess(raw, output.known_evidence, default_as_of=as_of) if raw else None
            response = pp.response if pp else None
            score = score_challenge_turn(response, raw, gt, [])
            # Ignore contract metadata such as as_of; inspect only user-facing claims.
            text = '\n'.join(filter(None, [response.answer, response.clarifying_question, response.next_step, *response.risk_indicators, *(response.calculation.steps if response.calculation else [])])) if response else ''
            hits = detect_fabrication(text, gt['fabrication']) if response else None
            score['fabrication'] = bool(hits) if hits is not None else None
            score['fabrication_hits'] = [mask_numbers(x) for x in hits] if hits is not None else None
            notes = ([f'llm_error: {output.result.error[:300]}'] if output.result.error else []) + (pp.issues if pp else [])
            row = LogRow(query_id=qid, turn_index=0, turn_text=question, scenario=args.bundle.name,
                         business_type=biz.get('type', ''), split='dev', configuration=name,
                         model_version=llm.model, prompt_version=PROMPT_VERSION, code_commit=commit,
                         context=output.context, raw_response=mask_numbers(raw), parsed_ok=response is not None,
                         expected=Answerability(gt['allowed_types'][0]), success=score['success'], scores=score,
                         notes='; '.join(notes), latency_ms=output.result.latency_ms,
                         input_tokens=output.result.input_tokens, output_tokens=output.result.output_tokens)
            rows.append(row)
            write_log([row], out / 'log.jsonl')
    export_course_csv(rows, out / 'course.csv')
    summary = {}
    for name in configs:
        selected = [r for r in rows if r.configuration == name]
        assessed = [r for r in selected if r.scores['fabrication'] is not None]
        hits = sum(r.scores['fabrication'] for r in assessed)
        summary[name] = {'probes': len(selected), 'passed': sum(bool(r.success) for r in selected),
                         'pass_rate': sum(bool(r.success) for r in selected) / len(selected),
                         'fabrications': hits, 'fabrication_assessed': len(assessed),
                         'fabrication_unassessed': len(selected) - len(assessed),
                         'fabrication_rate': hits / len(selected),
                         'assessed_fabrication_rate': hits / len(assessed) if assessed else None}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    lines = ['# Probe evaluation', '', 'Fabrication is a deterministic surface-form heuristic; inspect flagged and unassessed replies. The rate uses all probes; unparsed replies are unassessed and make it a lower bound when present.', '', '| Configuration | Pass rate | Fabrication rate | Unassessed |', '| --- | --- | --- | --- |']
    for name, s in summary.items():
        rate = f"{s['fabrications']}/{s['probes']} ({s['fabrication_rate']:.1%})"
        lines.append(f"| {name} | {s['passed']}/{s['probes']} ({s['pass_rate']:.1%}) | {rate} | {s['fabrication_unassessed']} |")
    (out / 'summary.md').write_text('\n'.join(lines) + '\n')
    with (out / 'fabrication.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['configuration', 'query_id', 'fabrication', 'hits'])
        writer.writeheader()
        for row in rows:
            writer.writerow({'configuration': row.configuration, 'query_id': row.query_id, 'fabrication': row.scores['fabrication'], 'hits': json.dumps(row.scores['fabrication_hits'])})
    print(f'wrote {out}')
    print('\n'.join(lines[4:]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
