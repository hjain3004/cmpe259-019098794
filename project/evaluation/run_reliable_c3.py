"""Run the opt-in reliable C3 workflow in a separate output directory."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import run_eval
from cashbooks.experiments.reliable_tools import ReliableToolConfig


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if '--configs' not in args or '--out' not in args:
        raise SystemExit('Specify --configs C3 and a separate --out directory')
    pos = args.index('--configs')
    if pos + 1 >= len(args) or args[pos + 1] != 'C3' or (pos + 2 < len(args) and not args[pos + 2].startswith('--')):
        raise SystemExit('This experiment supports only --configs C3')
    out_i = args.index('--out')
    if out_i + 1 >= len(args):
        raise SystemExit('--out requires a directory')
    out = Path(args[out_i + 1])
    marker = out / 'reliability_experiment.json'
    if out.exists() and any(out.iterdir()) and not marker.exists():
        raise SystemExit('Use an empty output directory or resume this experiment')
    out.mkdir(parents=True, exist_ok=True)
    implementation = Path(__file__).resolve().parents[1] / 'code/src/cashbooks/experiments/reliable_tools.py'
    spec = {'workflow': 'reliable_c3_v2', 'baseline': 'C3', 'claim_support_verification': False,
            'max_repairs': 1, 'date_rule': 'unqualified next N days, inclusive',
            'implementation_sha256': hashlib.sha256(implementation.read_bytes()).hexdigest()}
    if marker.exists() and json.loads(marker.read_text()) != spec:
        raise SystemExit('The output directory belongs to a different experiment version')
    marker.write_text(json.dumps(spec, indent=2) + '\n')
    original = run_eval.build_configs
    def build(bundle, gold_store, extracted_store, business_name, as_of, names):
        configs = original(bundle, gold_store, extracted_store, business_name, as_of, names)
        base = configs['C3']
        enhanced = ReliableToolConfig('C3', base.store, business_name, as_of)
        enhanced.dialogue_store = base.dialogue_store
        return {'C3': enhanced}
    run_eval.build_configs = build
    try:
        return run_eval.main(args)
    finally:
        run_eval.build_configs = original


if __name__ == '__main__':
    raise SystemExit(main())
