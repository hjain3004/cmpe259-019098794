"""Validate a run folder before continuing a partially written evaluation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from cashbooks.scoring import read_log


def prepare_resume(out: Path, bundle: Path, queries: Path, gold: Path, spec: Path | None,
                   configs: list[str], model: str, conversations, prompt_version: str):
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path and path.exists() else None
    signature = {'bundle': str(bundle.resolve()), 'scenario': bundle.name, 'queries_sha256': digest(queries),
                 'gold_sha256': digest(gold), 'ledger_sha256': digest(bundle / 'ledger.json'),
                 'bank_sha256': digest(bundle / 'bank.csv'), 'vendors_sha256': digest(bundle / 'vendor_history.json'),
                 'extracted_sha256': digest(bundle / 'extracted.sqlite'), 'spec_sha256': digest(spec),
                 'configs': configs, 'model': model, 'prompt_version': prompt_version,
                 'conversations': [c.id for c in conversations],
                 'documents': {str(p.relative_to(bundle)): digest(p) for folder in ('invoices', 'credits')
                               for p in sorted((bundle / folder).glob('*')) if p.is_file()},
                 'messages_sha256': digest(bundle / 'messages.jsonl'),
                 'prompt_sha256': digest(Path(__file__).resolve().parents[3] / 'prompts' / f'{prompt_version}.md')}
    marker = out / 'resume.json'
    log = out / 'log.jsonl'
    if marker.exists():
        if json.loads(marker.read_text()) != signature:
            raise SystemExit('Cannot resume: run inputs or configuration differ from resume.json')
    legacy = not marker.exists() and log.exists() and bool(log.stat().st_size)
    try:
        old = read_log(log) if log.exists() else []
    except Exception as exc:
        raise SystemExit(f'Cannot resume: log contains an incomplete or invalid row: {exc}') from exc
    index = {}
    valid = {(name, c.id, i) for name in configs for c in conversations for i, _ in enumerate(c.turns)}
    for row in old:
        key = (row.configuration, row.query_id, row.turn_index)
        if key in index or key not in valid or row.model_version != model or row.scenario != bundle.name:
            raise SystemExit(f'Cannot resume: duplicate or incompatible log row {key}')
        index[key] = row
    for name in configs:
        for conv in conversations:
            seen_gap = False
            for i, _ in enumerate(conv.turns):
                if (name, conv.id, i) not in index:
                    seen_gap = True
                elif seen_gap:
                    raise SystemExit(f"Cannot resume: missing earlier turn in {name} {conv.id}")
    if not marker.exists() and (not legacy or set(index) != valid):
        if legacy:
            print('Resuming a legacy log without saved input hashes; verify its original inputs.')
        marker.write_text(json.dumps(signature, indent=2) + '\n')
    return index, valid
