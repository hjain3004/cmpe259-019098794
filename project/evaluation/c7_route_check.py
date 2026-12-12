"""Check which turns C7 answers or stops from code, without calling a model.

    python evaluation/c7_route_check.py

Every turn of the development bundles goes through C7's graph and its route is
compared with the gold answer type:

    over-clarification   code asked which bill, gold is not CLARIFY
    false abstention     code said "not found", gold is not ABSTAIN
    left to the model    gold is CLARIFY or ABSTAIN and the turn reached the model (not an error)
    unresolved CLARIFY to model
                         gold is CLARIFY and the turn reached the model although it points at something
                         ("them", "it", "this bill") with no vendor or bill named, no focus and no
                         earlier list (part of "left to the model")

The model step is replaced by a replay. A follow-up needs the focus and list left
by earlier replies, so it is checked only when a log holds C3's reply and tool
calls for the earlier turns; otherwise it is counted as unchecked.

Exit status 1 if there is any over-clarification, false abstention or missed pointing word.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import yaml

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "code" / "src"))

from cashbooks.configs.c7_graph import C7Config  # noqa: E402
from cashbooks.contracts.evaluation import QuerySuite  # noqa: E402
from cashbooks.llm.base import ToolCall  # noqa: E402
from cashbooks.store.db import Store  # noqa: E402
from cashbooks.tools.registry import run_tool  # noqa: E402

# Development data only. A held-out bundle must never be added here.
BUNDLES = ("data/dev/cafe_01", "data/dev/plumbing_01", "data/test/landscaping_01")
CAFE_LOG = PROJECT / "evaluation/results/20261208-091052-cafe_01-claude-haiku-5-5/log.jsonl"
PLUMBING_LOG = PROJECT / "evaluation/results/20261208-100243-plumbing_01-claude-haiku-5-5/log.jsonl"
LANDSCAPING_LOG = PROJECT / "evaluation/results/20261208-100948-landscaping_01-claude-haiku-5-5/log.jsonl"
REPLAY = "replay"
LIST_TOOLS = ("list_open_bills", "sum_amount_due")
COLUMNS = ("turns", "checked", "code CLARIFY", "over-clarification", "code not_found",
           "false abstention", "left to the model", "unresolved CLARIFY to model", "unchecked")
# Written separately from the patterns in c7_graph.py, so that a gap there shows up here.
POINTING = re.compile(r"\b(?:them|they|it|(?:this|that|these|those)(?:\s+(?:ones?|bills?|invoices?|vendors?|suppliers?))?)\b",
                      re.I)


class Replay:
    """Stands in for the model: returns C3's logged reply and reruns its tool calls."""

    def __init__(self, store: Store):
        self.store = store
        self.row: dict | None = None

    def run(self, messages: list) -> SimpleNamespace:
        row = self.row or {}
        # The update step reads only the two bill listings. The log cuts long results short,
        # so run those again with the logged arguments.
        calls = [ToolCall(c["tool"], c["args"], run_tool(self.store, c["tool"], c["args"]))
                 for c in row.get("context", []) if c.get("tool") in LIST_TOOLS]
        text = row.get("scores", {}).get("normalized_response", row.get("raw_response", ""))
        return SimpleNamespace(response=None, raw_text=text, tool_calls=calls,
                               input_tokens=0, output_tokens=0, latency_ms=0, error=None)


def read_log(path: Path | None) -> dict[tuple[str, int], dict]:
    if path is None or not path.is_file():
        return {}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(r["query_id"], r["turn_index"]): r for r in rows if r["configuration"] == "C3"}


def unresolved_pointing_word(config: C7Config, thread_id: str, text: str) -> bool:
    """Whether `text` points at something that neither it nor the thread so far identifies."""
    before = config.graph.get_state(config._thread(thread_id)).values
    known_vendors, missing_vendors = config.records.vendors_in(text)
    return bool(POINTING.search(text)) and not (
        before.get("focus") or before.get("last_list")
        or config.records.numbers_in(text) or known_vendors or missing_vendors)


def check_bundle(bundle: Path, suite: QuerySuite, logged: dict) -> tuple[dict, list[str], list[str]]:
    """(counts, errors, notes) for one bundle."""
    business = json.loads((bundle / "ledger.json").read_text(encoding="utf-8"))["business"]
    gold = yaml.safe_load((bundle / "gold.yaml").read_text(encoding="utf-8"))
    conn = sqlite3.connect(f"file:{bundle / 'extracted.sqlite'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    store = Store(conn, business["business_id"])
    config = C7Config("C7", store, business["name"], date.fromisoformat(business["evaluation_clock"]),
                      model_spec=REPLAY)
    replay = config._runners[REPLAY] = Replay(store)

    counts = dict.fromkeys(COLUMNS, 0)
    errors: list[str] = []
    notes: list[str] = []
    for conversation in suite.conversations:
        if conversation.id not in gold:
            continue
        entry = gold[conversation.id]
        turns = list(entry.get("turns", []) if isinstance(entry, dict) else entry)
        setup_text = entry.get("setup_text") if isinstance(entry, dict) else None
        scored = 0
        state_known = True
        for index, turn in enumerate(conversation.turns):
            if turn.scored:
                text = str((turns[scored] if scored < len(turns) else {}).get("text") or turn.text)
                scored += 1
            else:
                text = str(setup_text or turn.text)
            counts["turns"] += 1
            if not state_known:
                counts["unchecked"] += 1
                continue
            replay.row = logged.get((conversation.id, index))
            thread_id = f"{bundle.name}:{conversation.id}"
            unresolved = unresolved_pointing_word(config, thread_id, text)
            output = config.answer(None, [], text, thread_id=thread_id)
            path = output.context[-1]["path"]
            counts["checked"] += 1
            expected = turn.expected.value
            where = f"{conversation.id} t{index}  gold {expected:<7}  {text!r}"
            if "clarify" in path:
                counts["code CLARIFY"] += 1
                if expected != "CLARIFY":
                    counts["over-clarification"] += 1
                    errors.append(f"over-clarification  {where}")
            elif "not_found" in path:
                counts["code not_found"] += 1
                if expected != "ABSTAIN":
                    counts["false abstention"] += 1
                    errors.append(f"false abstention    {where}")
            elif expected in ("CLARIFY", "ABSTAIN"):
                counts["left to the model"] += 1
                missed = expected == "CLARIFY" and unresolved
                counts["unresolved CLARIFY to model"] += missed
                notes.append(f"left to the model   {where}" + ("  (missed pointing word)" if missed else ""))
            # A reply built by code is known. A model reply is known only if it was logged.
            state_known = "agent" not in path or replay.row is not None
    return counts, errors, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cafe-log", type=Path, default=CAFE_LOG,
                        help="evaluation log with C3 rows for the cafe follow-ups")
    parser.add_argument("--plumbing-log", type=Path, default=PLUMBING_LOG,
                        help="evaluation log with C3 rows for the plumbing follow-ups")
    parser.add_argument("--landscaping-log", type=Path, default=LANDSCAPING_LOG,
                        help="evaluation log with C3 rows for the landscaping follow-ups")
    args = parser.parse_args(argv)
    suite = QuerySuite.model_validate(yaml.safe_load((PROJECT / "evaluation/queries.yaml").read_text("utf-8")))

    total = dict.fromkeys(COLUMNS, 0)
    table = []
    details = []
    logs = {"cafe_01": args.cafe_log, "plumbing_01": args.plumbing_log,
            "landscaping_01": args.landscaping_log}
    for name in BUNDLES:
        bundle = PROJECT / name
        logged = read_log(logs[bundle.name])
        if not logged:
            print(f"no C3 rows in {logs[bundle.name]}; {bundle.name} follow-ups are unchecked", file=sys.stderr)
        counts, errors, notes = check_bundle(bundle, suite, logged)
        table.append((bundle.name, counts))
        total = {k: total[k] + counts[k] for k in COLUMNS}
        details.append((bundle.name, errors, notes))

    print("| bundle | " + " | ".join(COLUMNS) + " |")
    print("|---" * (len(COLUMNS) + 1) + "|")
    for name, counts in [*table, ("total", total)]:
        print(f"| {name} | " + " | ".join(str(counts[k]) for k in COLUMNS) + " |")
    for name, errors, notes in details:
        print(f"\n{name}")
        for line in errors + notes:
            print(f"  {line}")
    return int(bool(total["over-clarification"] or total["false abstention"]
                    or total["unresolved CLARIFY to model"]))


if __name__ == "__main__":
    raise SystemExit(main())
