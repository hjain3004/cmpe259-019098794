"""Evaluation-only helpers for C7 configuration and run identity."""
from __future__ import annotations

import inspect
import json
from pathlib import Path


def model_spec_for(kind: str, model: str) -> str:
    if kind == 'openai':
        return f'openai-compatible:{model}'
    if kind == 'claude':
        return f'anthropic:{model}'
    if kind == 'scripted':
        return 'scripted'
    if kind == 'gemini':
        raise SystemExit('C7 currently supports the Anthropic and OpenAI-compatible providers; Gemini is not implemented')
    raise ValueError(f'Unsupported provider: {kind}')


def build_with_model(factory, args: tuple, spec: str):
    params = inspect.signature(factory).parameters
    if 'model_spec' in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return factory(*args, model_spec=spec)
    configs = factory(*args)
    if not isinstance(configs, dict) or 'C7' not in configs or not hasattr(configs['C7'], 'model_spec'):
        raise SystemExit('C7 registration must expose a model_spec; install the C7 integration first.')
    configs['C7'].model_spec = spec
    return configs


def stable_run_id(out: Path, proposed: str, model_spec: str) -> str:
    marker = out / 'c7_run_identity.json'
    if marker.exists():
        data = json.loads(marker.read_text(encoding='utf-8'))
        if data.get('model_spec') != model_spec or not data.get('run_id'):
            raise SystemExit('C7 run identity does not match the requested model')
        return data['run_id']
    data = {'run_id': proposed, 'model_spec': model_spec}
    marker.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return proposed


def recorded_context(context: list[dict], thread_id: str, checkpoint: dict | None = None) -> list[dict]:
    result = []
    recorded = False
    for original in context:
        if not isinstance(original, dict):
            result.append(original)
            continue
        item = dict(original)
        if not recorded and ('path' in item or 'workflow_path' in item or 'thread_id' in item):
            path = item.get('workflow_path', item.get('path', []))
            item['workflow_path'] = path if isinstance(path, list) else [path]
            item['thread_id'] = thread_id
            if checkpoint is not None:
                item['checkpoint'] = checkpoint
            recorded = True
        result.append(item)
    if not recorded:
        metadata = {'thread_id': thread_id, 'workflow_path': []}
        if checkpoint is not None:
            metadata['checkpoint'] = checkpoint
        result.append(metadata)
    return result


def restore_thread(cfg, history: list, thread_id: str, checkpoint: dict | None = None) -> None:
    """Rebuild a missing in-memory checkpoint from saved, displayed turns."""
    if not history:
        return
    if not all(hasattr(cfg, key) for key in ('graph', '_thread', '_replay')):
        raise SystemExit('C7 does not expose checkpoint restoration for a resumed conversation')
    key = cfg._thread(thread_id)
    snapshot = cfg.graph.get_state(key)
    if not snapshot.values:
        seed = cfg._replay(history)
        if checkpoint is not None:
            seed.update({k: checkpoint[k] for k in ('focus', 'last_list', 'pending_clarification') if k in checkpoint})
        cfg.graph.update_state(key, seed, as_node='update')


def capture_checkpoint(cfg, thread_id: str) -> dict:
    """Save the non-message state needed to resume an in-memory thread."""
    values = cfg.graph.get_state(cfg._thread(thread_id)).values or {}
    return {k: values[k] for k in ('focus', 'last_list', 'pending_clarification') if k in values}
