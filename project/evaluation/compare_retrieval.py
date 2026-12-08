"""Compare C1 and C5 retrieval on development bundles. No language model is called.

    cd project
    python evaluation/compare_retrieval.py data/dev/cafe_01 data/dev/plumbing_01

Every scored turn with gold evidence is retrieved through each configuration's own
answer() code, with a stand-in model that returns an empty reply. Earlier user turns
are carried as in a real run, but earlier assistant replies are empty, so dialogue
state that depends on displayed replies is not exercised. Both configurations get the
same query on every turn. C5 needs the optional "rag" extra.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import yaml

from cashbooks.configs.answer import Turn, build_configs
from cashbooks.contracts.evaluation import QuerySuite
from cashbooks.llm.base import LLMResult
from cashbooks.scoring import doc_level
from cashbooks.store.load_gold import load_gold

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "evaluation"))
from retrieval_diagnosis import compute_retrieval_at_rank  # noqa: E402


class NoLLM:
    model = "none"

    def complete(self, system, messages, json_schema=None):
        return LLMResult(text="")


def collect_turns(bundle: Path, names: list[str]) -> list[dict]:
    if (PROJECT / "data" / "dev").resolve() not in bundle.resolve().parents:
        raise SystemExit(f"{bundle} is not a development bundle; only data/dev is allowed here")
    suite = QuerySuite.model_validate(yaml.safe_load((PROJECT / "evaluation" / "queries.yaml").read_text(encoding="utf-8")))
    gold = yaml.safe_load((bundle / "gold.yaml").read_text(encoding="utf-8"))
    biz = json.loads((bundle / "ledger.json").read_text(encoding="utf-8"))["business"]
    gold_store, _ = load_gold(bundle)
    configs = build_configs(bundle, gold_store, None, biz["name"], date.fromisoformat(biz["evaluation_clock"]), names)

    records = []
    for cname, cfg in configs.items():
        for conv in suite.conversations:
            if conv.id not in gold:
                continue
            entry = gold[conv.id]
            scored = iter(entry.get("turns", []) if isinstance(entry, dict) else entry)
            setup_text = entry.get("setup_text") if isinstance(entry, dict) else None
            history: list[Turn] = []
            for ti, turn in enumerate(conv.turns):
                g = next(scored, {}) if turn.scored else {}
                text = str((g.get("text") if turn.scored else setup_text) or turn.text)
                out = cfg.answer(NoLLM(), history, text)
                history.append(Turn(text, ""))
                if turn.scored:
                    records.append({
                        "configuration": cname, "query_id": conv.id, "turn_index": ti,
                        "gold_evidence": list(g.get("evidence") or []),
                        "ranked_docs": list(dict.fromkeys(doc_level(c["chunk_id"]) for c in out.context)),
                    })
    return records


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundles", nargs="+", type=Path)
    ap.add_argument("--per-turn", action="store_true", help="also list turns where recall@8 differs")
    a = ap.parse_args(argv)
    print("| Bundle | Config | Turns | Recall@8 | MRR |\n| --- | --- | --- | --- | --- |")
    diffs = []
    for bundle in a.bundles:
        records = collect_turns(bundle, ["C1", "C5"])
        for cname, st in compute_retrieval_at_rank(records).items():
            print(f"| {bundle.name} | {cname} | {st['turns_with_gold']} | {st['recall_at_k'][8]:.3f} | {st['mrr']:.3f} |")
        recall: dict[tuple, dict[str, float]] = {}
        for r in records:
            if r["gold_evidence"]:
                gold = set(r["gold_evidence"])
                recall.setdefault((r["query_id"], r["turn_index"]), {})[r["configuration"]] = (
                    len(gold & set(r["ranked_docs"])) / len(gold))
        diffs += [f"{bundle.name} {q} t{t}: C1 {v['C1']:.2f}, C5 {v['C5']:.2f}"
                  for (q, t), v in recall.items() if v["C1"] != v["C5"]]
    if a.per_turn:
        print("\n" + "\n".join(diffs or ["recall@8 is the same on every turn"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
