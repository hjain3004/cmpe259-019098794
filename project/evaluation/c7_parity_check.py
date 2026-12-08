"""Check C3/C7 evaluation plumbing with scripted responses; no model calls."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from cashbooks.scoring import read_log

PROJECT = Path(__file__).resolve().parent.parent


def check(out: Path) -> None:
    if out.exists() and any(out.iterdir()):
        raise SystemExit('Use an empty parity output directory')
    import run_eval
    from cashbooks.configs import lc_agent
    from c7_scripted_model import ScriptedChatModel

    factory = lc_agent.make_chat_model
    def scripted_model(spec):
        if spec != 'scripted':
            raise ValueError('Parity check only supports scripted models')
        return ScriptedChatModel()
    lc_agent.make_chat_model = scripted_model
    try:
        run_eval.main([str(PROJECT / 'data/dev/cafe_01'), '--configs', 'C3', 'C7',
                       '--llm', 'scripted', '--queries', 'Q01', 'Q17', 'Q20', '--out', str(out)])
    finally:
        lc_agent.make_chat_model = factory
    rows = read_log(out / 'log.jsonl')
    if {r.configuration for r in rows} != {'C3', 'C7'}:
        raise RuntimeError('Parity run did not produce both configurations')
    if not all(row.parsed_ok for row in rows):
        raise RuntimeError('A scripted response did not satisfy the reply contract')
    by_config = {config: {(r.query_id, r.turn_index) for r in rows if r.configuration == config}
                 for config in ('C3', 'C7')}
    if by_config['C3'] != by_config['C7'] or {r.query_id for r in rows} != {'Q01', 'Q17', 'Q20'}:
        raise RuntimeError('Configuration logs do not contain matching turns')
    for row in rows:
        metadata = [item for item in row.context if isinstance(item, dict) and 'thread_id' in item]
        if row.configuration == 'C7':
            if len(metadata) != 1 or not metadata[0]['thread_id'].endswith(':' + row.query_id):
                raise RuntimeError('C7 thread ID missing or incorrect')
            if 'workflow_path' not in metadata[0]:
                raise RuntimeError('C7 workflow path missing')
        elif metadata:
            raise RuntimeError('C3 unexpectedly has C7 thread metadata')
    for name in ('summary.json', 'summary.md', 'course.csv'):
        if not (out / name).is_file():
            raise RuntimeError(f'Missing {name}')
    print(f'Parity passed: {len(rows)} valid rows across three conversations; {out}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, help='empty output directory; temporary by default')
    args = ap.parse_args(argv)
    if args.out:
        check(args.out)
    else:
        with tempfile.TemporaryDirectory(prefix='c7-parity-') as tmp:
            check(Path(tmp) / 'run')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
