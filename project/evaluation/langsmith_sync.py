"""Upload a saved results folder to LangSmith as experiments. No model is called.

    cd project
    python evaluation/langsmith_sync.py evaluation/results/<run folder> [--configs C3 C7] [--dry-run]

Each configuration in the folder becomes one experiment, named "<bundle> <configuration> <run date>",
for example "landscaping_01 C3 2026-12-08". All experiments of a bundle go to one dataset,
"cashbooks-<bundle>", with one example per scored turn. Upload C3 and C7 (from one folder or two)
and LangSmith's comparison view lines them up turn by turn.

Which upload path: the installed SDK (langsmith 0.16.9) has no method for LangSmith's endpoint for
experiments run outside LangSmith, POST /api/v1/datasets/upload-experiment, so this sends that request
with the SDK client's own authenticated request method. The endpoint keeps what a re-evaluation
would lose: each row's logged latency, the logged reply, and our own deterministic scores as feedback.
It creates the dataset on the first upload and reuses it by name afterwards (the dataset is
"externally managed": examples are created from the rows, not added by hand). Docs:
https://docs.langchain.com/langsmith/upload-existing-experiments

What is sent for a scored turn:
  inputs            the user's earlier turns in the conversation, and the question
  expected_outputs  expected answer type, gold values, gold evidence IDs
  actual_outputs    the configuration's reply
  feedback          success, answer_type, parsed, values_exact, citation_recall, citation_precision
  run metadata      configuration, query, turn, model, prompt, tokens, tool calls, workflow path, notes

The logs hold no timestamps for single turns, so row times are rebuilt: the experiment starts at the
run folder's date and time and each row lasts as long as its logged latency.

Needs LANGSMITH_API_KEY (and LANGSMITH_ENDPOINT outside the US region). Run langsmith_check.py first.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cashbooks.contracts.evaluation import QuerySuite  # noqa: E402
from cashbooks.llm.base import extract_json  # noqa: E402

ROW_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/hjain3004/cmpe259-019098794/langsmith_sync")
UPLOAD_PATH = "/datasets/upload-experiment"
FOLDER_TIME = re.compile(r"^(\d{8}-\d{6})-")
FEEDBACK_CONFIG = {"type": "continuous", "min": 0, "max": 1}


def row_id(bundle: str, query_id: str, turn_index: int) -> str:
    """The same turn gets the same ID in every experiment, so the comparison view lines the rows up."""
    return str(uuid.uuid5(ROW_NAMESPACE, f"{bundle}|{query_id}|{turn_index}"))


def run_started(folder: Path, log_file: Path) -> datetime:
    """When the run began: the folder name carries it (local time); else the log's modification time."""
    match = FOLDER_TIME.match(folder.name)
    if match:
        return datetime.strptime(match.group(1), "%Y%m%d-%H%M%S").astimezone(timezone.utc)
    return datetime.fromtimestamp(log_file.stat().st_mtime, tz=timezone.utc)


def read_rows(folder: Path) -> list[dict]:
    return [json.loads(line) for line in (folder / "log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def gold_by_turn(bundle: Path | None, queries_file: Path) -> dict[tuple[str, int], dict]:
    """(query id, turn index) -> the gold entry for that scored turn, as run_eval.py pairs them."""
    if bundle is None or not (bundle / "gold.yaml").is_file() or not queries_file.is_file():
        return {}
    gold = yaml.safe_load((bundle / "gold.yaml").read_text(encoding="utf-8")) or {}
    suite = QuerySuite.model_validate(yaml.safe_load(queries_file.read_text(encoding="utf-8")))
    found: dict[tuple[str, int], dict] = {}
    for conv in suite.conversations:
        entry = gold.get(conv.id)
        if entry is None:
            continue
        turns = list(entry.get("turns", []) if isinstance(entry, dict) else entry)
        seen = 0
        for index, turn in enumerate(conv.turns):
            if turn.scored:
                if seen < len(turns):
                    found[(conv.id, index)] = turns[seen]
                seen += 1
    return found


def feedback(row: dict) -> list[dict]:
    """Our deterministic scores for one turn, as LangSmith feedback."""
    s = row["scores"]
    out = [{"key": "success", "score": float(bool(row["success"])), "feedback_config": FEEDBACK_CONFIG,
            "comment": "Reply type, every required value and the other scoring checks all passed." if row["success"]
            else "At least one scoring check failed."},
           {"key": "answer_type", "score": float(bool(s.get("answerability_ok"))), "feedback_config": FEEDBACK_CONFIG,
            "comment": f"expected {row['expected']}"},
           {"key": "parsed", "score": float(bool(s.get("parsed"))), "feedback_config": FEEDBACK_CONFIG}]
    values = s.get("values") or {}
    if values:
        wrong = [name for name, ok in values.items() if not ok]
        out.append({"key": "values_exact", "score": sum(map(bool, values.values())) / len(values),
                    "feedback_config": FEEDBACK_CONFIG,
                    "comment": ("wrong or missing: " + ", ".join(wrong)) if wrong else "all correct"})
    for key, field in (("citation_recall", "evidence_recall"), ("citation_precision", "evidence_precision")):
        if s.get(field) is not None:
            out.append({"key": key, "score": float(s[field]), "feedback_config": FEEDBACK_CONFIG})
    if s.get("must_not_hits"):
        out.append({"key": "forbidden_content", "score": 0.0, "feedback_config": FEEDBACK_CONFIG,
                    "comment": "reply contained: " + "; ".join(map(str, s["must_not_hits"]))})
    return out


def summary_scores(rows: list[dict]) -> list[dict]:
    values = [ok for r in rows for ok in (r["scores"].get("values") or {}).values()]
    figures = [("turn_success_rate", sum(bool(r["success"]) for r in rows) / len(rows)),
               ("answer_type_accuracy", sum(bool(r["scores"].get("answerability_ok")) for r in rows) / len(rows)),
               ("parsed_rate", sum(bool(r["scores"].get("parsed")) for r in rows) / len(rows))]
    if values:
        figures.append(("value_accuracy", sum(map(bool, values)) / len(values)))
    return [{"key": key, "score": score, "feedback_config": FEEDBACK_CONFIG} for key, score in figures]


def workflow_path(row: dict) -> list[str] | None:
    for item in row.get("context") or []:
        if isinstance(item, dict) and ("workflow_path" in item or "path" in item):
            return list(item.get("workflow_path") or item.get("path") or [])
    return None


def build_uploads(folder: Path, configs: list[str] | None = None, *, dataset: str | None = None, suffix: str = "",
                  queries_file: Path | None = None) -> list[dict]:
    """The request bodies for POST /datasets/upload-experiment, one per configuration, in file order."""
    folder = Path(folder)
    meta_file = folder / "metadata.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    summary_file = folder / "summary.json"
    summary = json.loads(summary_file.read_text(encoding="utf-8")) if summary_file.is_file() else {}
    bundle_rel = meta.get("bundle") or summary.get("bundle")
    bundle_path = (PROJECT / bundle_rel) if bundle_rel else None
    bundle = (meta.get("bundle_name") or (Path(bundle_rel).name if bundle_rel else None)
              or re.sub(r"^\d{8}-\d{6}-", "", folder.name).rsplit("-claude", 1)[0])
    gold = gold_by_turn(bundle_path, queries_file or PROJECT / "evaluation" / "queries.yaml")

    rows = read_rows(folder)
    # The conversation so far uses only the user's turns: they are the same for every configuration.
    asked: dict[tuple[str, int], str] = {}
    for r in rows:
        asked.setdefault((r["query_id"], r["turn_index"]), r["turn_text"])
    started = run_started(folder, folder / "log.jsonl")
    run_date = started.astimezone().date().isoformat()
    names = list(dict.fromkeys(r["configuration"] for r in rows))
    unknown = sorted(set(configs or []) - set(names))
    if unknown:
        raise SystemExit(f"{folder.name} has no rows for {', '.join(unknown)} (it has {', '.join(names)}).")
    chosen = [c for c in names if not configs or c in configs]

    uploads = []
    for config in chosen:
        mine = [r for r in rows if r["configuration"] == config and r["success"] is not None]
        if not mine:
            continue
        cursor = started
        results = []
        for r in mine:
            qid, ti = r["query_id"], r["turn_index"]
            g = gold.get((qid, ti), {})
            reply = r["scores"].get("normalized_response") or r["raw_response"] or ""
            parsed = extract_json(reply) or {}
            begin = cursor
            cursor = begin + timedelta(milliseconds=max(int(r.get("latency_ms") or 0), 1))
            error = next((n[len("llm_error: "):] for n in r["notes"].split("; ") if n.startswith("llm_error: ")), None)
            results.append({
                "row_id": row_id(bundle, qid, ti),
                "inputs": {"conversation_so_far": [{"role": "user", "content": asked[(qid, k)]}
                                                   for k in range(ti) if (qid, k) in asked],
                           "question": r["turn_text"]},
                "expected_outputs": {"expected_answerability": r["expected"], "gold_values": g.get("values", {}),
                                     "gold_evidence": g.get("evidence", [])},
                "actual_outputs": {"answerability": parsed.get("answerability"), "answer": parsed.get("answer"),
                                   "reply": reply},
                "evaluation_scores": feedback(r),
                "start_time": begin.isoformat(), "end_time": cursor.isoformat(),
                "run_name": f"{config} turn",
                "error": error,
                "run_metadata": {
                    "configuration": config, "query_id": qid, "turn_index": ti, "bundle": bundle,
                    "model_version": r["model_version"], "prompt_version": r["prompt_version"],
                    "code_commit": r["code_commit"], "input_tokens": r["input_tokens"],
                    "output_tokens": r["output_tokens"], "latency_ms": r["latency_ms"],
                    "tool_calls": [c["tool"] for c in r.get("context") or [] if isinstance(c, dict) and "tool" in c],
                    "workflow_path": workflow_path(r), "notes": r["notes"],
                },
            })
        first = mine[0]
        name = f"{bundle} {config} {run_date}" + (f" {suffix}" if suffix else "")
        uploads.append({
            "experiment_name": name,
            "experiment_description": (f"{config} on {bundle}, {first['model_version']}, prompt {first['prompt_version']}, "
                                       f"run {meta.get('run_id') or summary.get('run') or folder.name}. "
                                       "Uploaded from a saved log; no model was called."),
            "dataset_name": dataset or f"cashbooks-{bundle}",
            "dataset_description": (f"Scored turns of {bundle}: the question with the conversation so far, the expected "
                                    "answer type and the gold values. Rows are uploaded by evaluation/langsmith_sync.py."),
            "experiment_start_time": started.isoformat(),
            "experiment_end_time": (cursor + timedelta(seconds=1)).isoformat(),
            "experiment_metadata": {
                "configuration": config, "bundle": bundle, "results_folder": folder.name,
                "model_version": first["model_version"], "prompt_version": first["prompt_version"],
                "code_commit": first["code_commit"], "scorer_version": meta.get("scorer_version"),
                "scoring_policy": meta.get("scoring_policy"),
                "row_times": "rebuilt from logged latencies; the log has no per-turn timestamps",
            },
            "summary_experiment_scores": summary_scores(mine),
            "results": results,
        })
    if not uploads:
        raise SystemExit(f"{folder.name} has no scored rows for {', '.join(configs or names)}.")
    return uploads


def describe(upload: dict) -> str:
    rows = upload["results"]
    scores = {s["key"]: round(s["score"], 3) for s in upload["summary_experiment_scores"]}
    return (f"experiment  {upload['experiment_name']!r}\n"
            f"  dataset   {upload['dataset_name']!r}\n"
            f"  rows      {len(rows)} scored turns ({sum(1 for r in rows if r['error'])} with a model error)\n"
            f"  summary   {scores}\n"
            f"  window    {upload['experiment_start_time']} to {upload['experiment_end_time']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path, help="a results folder with log.jsonl")
    ap.add_argument("--configs", nargs="+", help="configurations to upload (default: all in the folder)")
    ap.add_argument("--dataset", help="dataset name (default: cashbooks-<bundle>)")
    ap.add_argument("--suffix", default="", help="added to experiment names, for a second upload of the same run")
    ap.add_argument("--dry-run", action="store_true", help="print what would be sent and send nothing")
    args = ap.parse_args(argv)
    folder = args.folder if args.folder.is_absolute() else Path.cwd() / args.folder
    if not (folder / "log.jsonl").is_file():
        print(f"No log.jsonl in {args.folder}", file=sys.stderr)
        return 2
    uploads = build_uploads(folder, args.configs, dataset=args.dataset, suffix=args.suffix)

    if args.dry_run:
        print("DRY RUN: nothing is sent.\n")
        for upload in uploads:
            print(describe(upload))
            row = upload["results"][0]
            shown = {k: row[k] for k in ("row_id", "inputs", "expected_outputs", "run_name")}
            print("  first row:\n    " + json.dumps(shown, indent=2).replace("\n", "\n    "))
            print("    feedback: " + ", ".join(f"{f['key']}={f['score']:g}" for f in row["evaluation_scores"]))
            print()
        return 0

    import langsmith as ls
    from langsmith_check import explain

    client = ls.Client()
    for upload in uploads:
        try:
            response = client.request_with_retries("POST", UPLOAD_PATH, json=upload)
            ls.utils.raise_for_status_with_text(response)
            body = response.json()
        except Exception as exc:
            reason = explain(exc, client.api_url)
            if "409" in str(exc) or "already exists" in str(exc).lower():
                reason += " An experiment with this name may already exist: add --suffix to upload it again."
            print(f"FAILED  {upload['experiment_name']}: {reason}", file=sys.stderr)
            return 1
        print(f"uploaded  {upload['experiment_name']}  ({len(upload['results'])} rows) -> dataset "
              f"{body.get('dataset', {}).get('name', upload['dataset_name'])!r}")
    print(f"\nOpen LangSmith > Datasets & Experiments > {uploads[0]['dataset_name']}, select the experiments and choose Compare.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
