"""C5: hybrid retrieval (BM25 + dense, reciprocal rank fusion) with reranking.

No network and no model downloads. Fusion, reranking and answering are tested
with small stand-ins; tests that build a real Chroma index skip when the
optional "rag" extra is not installed.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import zlib
from datetime import date
from pathlib import Path

import pytest

from cashbooks.configs import hybrid
from cashbooks.configs.answer import RetrievalConfig, Turn, build_configs
from cashbooks.configs.hybrid import HybridRetrievalConfig, HybridRetriever, rrf_fuse
from cashbooks.configs.retrieval import BM25Retriever, Chunk, build_raw_chunks, tokenize
from cashbooks.contracts.common import Answerability
from cashbooks.contracts.evaluation import LogRow
from cashbooks.llm.scripted import ScriptedLLM
from cashbooks.store.load_gold import load_gold

PROJECT = Path(__file__).resolve().parents[2]
CAFE = PROJECT / "data" / "dev" / "cafe_01"
AS_OF = date(2026, 9, 24)

CHUNKS = [Chunk(f"txn_{i:02d}", f"bank row {i}", f"payment number{i} vendor{i % 3}") for i in range(30)]


class ReverseDense:
    """Ranks the highest-numbered chunks first and records what it was asked."""

    def __init__(self, chunks):
        self.chunks, self.queries = chunks, []

    def search(self, query: str, k: int) -> list[str]:
        self.queries.append((query, k))
        return [c.chunk_id for c in reversed(self.chunks)][:k]


class HashEmbeddings:
    """Bag of words hashed into 64 buckets: deterministic and offline."""

    def _embed(self, text: str) -> list[float]:
        v = [0.0] * 64
        for t in tokenize(text):
            v[zlib.crc32(t.encode()) % 64] += 1.0
        return v

    def embed_documents(self, texts):
        return [self._embed(t) for t in texts]

    def embed_query(self, text):
        return self._embed(text)


class OverlapReranker:
    def score(self, pairs):
        return [float(len(set(tokenize(q)) & set(tokenize(d)))) for q, d in pairs]


class NumberReranker:
    """Prefers chunks whose row number is closest to 15, whatever the fused order was."""

    def __init__(self):
        self.pairs = []

    def score(self, pairs):
        self.pairs = list(pairs)
        return [-abs(int(re.search(r"number(\d+)", d).group(1)) - 15.2) for _, d in pairs]


def _need_rag():
    pytest.importorskip("chromadb", reason='needs the "rag" extra')
    pytest.importorskip("langchain_chroma", reason='needs the "rag" extra')


# ------------------------------------------------------------ fusion and reranking


def test_rrf_rewards_agreement_between_rankings():
    # b: 1/62 + 1/61 beats a: 1/61 + 1/63; c and d appear once each
    assert rrf_fuse([["a", "b", "c"], ["b", "d", "a"]], limit=10) == ["b", "a", "d", "c"]


def test_rrf_breaks_ties_by_id_and_respects_the_limit():
    assert rrf_fuse([["z"], ["a"]], limit=10) == ["a", "z"]
    assert rrf_fuse([["a", "b", "c"], ["b", "d", "a"]], limit=2) == ["b", "a"]


def test_reranker_sees_twenty_fused_candidates_and_keeps_eight():
    dense, reranker = ReverseDense(CHUNKS), NumberReranker()
    retriever = HybridRetriever(CHUNKS, dense, reranker)
    got = retriever.search("payment number3", k=8)
    assert len(got) == 8
    assert dense.queries == [("payment number3", 20)]

    sparse_ids = [c.chunk_id for c in BM25Retriever(CHUNKS).search("payment number3", 20)]
    expected = rrf_fuse([sparse_ids, [c.chunk_id for c in reversed(CHUNKS)][:20]], limit=20)
    by_id = {c.chunk_id: c for c in CHUNKS}
    assert reranker.pairs == [("payment number3", f"{by_id[i].source}\n{by_id[i].text}") for i in expected]

    def closeness(cid):
        return abs(int(cid[4:]) - 15.2)
    assert [c.chunk_id for c in got] == sorted(expected, key=closeness)[:8]


# ------------------------------------------------------------ answering


def test_ctx_order_is_the_final_rank_order():
    retriever = HybridRetriever(CHUNKS, ReverseDense(CHUNKS), NumberReranker())
    cfg = HybridRetrievalConfig("C5", retriever, "Ember & Oat Cafe", AS_OF)
    out = cfg.answer(ScriptedLLM(), [], "payment number3")
    final = retriever.search("payment number3", k=8)
    assert out.context == [{"chunk_id": c.chunk_id, "source": c.source} for c in final]
    assert out.known_evidence == {c.chunk_id for c in CHUNKS}


def test_c5_builds_its_query_and_prompt_as_c1_does():
    history = [Turn("What about vendor2?", "Invoice NS-1048 from vendor2 is open."), Turn("And vendor1?", "Nothing open.")]
    question = "Is it paid?"

    seen = {}
    class Recording(BM25Retriever):
        def search(self, query, k=8):
            seen.setdefault("queries", []).append((query, k))
            return super().search(query, k)

    class SameOrder:  # returns BM25's own order, so both configurations get the same chunks
        def score(self, pairs):
            seen["rerank_query"] = {q for q, _ in pairs}
            top = [c.source + "\n" + c.text for c in BM25Retriever(CHUNKS).search(pairs[0][0], len(CHUNKS))]
            return [-top.index(d) for _, d in pairs]

    class BM25Dense:
        def search(self, query, k):
            return [c.chunk_id for c in BM25Retriever(CHUNKS).search(query, k)]

    llm1, llm5 = ScriptedLLM(), ScriptedLLM()
    out1 = RetrievalConfig("C1", Recording(CHUNKS), "Cafe", AS_OF).answer(llm1, history, question)
    out5 = HybridRetrievalConfig("C5", HybridRetriever(CHUNKS, BM25Dense(), SameOrder()), "Cafe", AS_OF).answer(
        llm5, history, question)
    assert seen["rerank_query"] == {seen["queries"][0][0]}
    assert llm5.calls == llm1.calls
    assert out5.context == out1.context


# ------------------------------------------------------------ built through build_configs


def test_dense_indexes_of_two_bundles_stay_separate():
    _need_rag()
    first = hybrid.DenseIndex([Chunk("a1", "s", "coffee beans")], HashEmbeddings())
    second = hybrid.DenseIndex([Chunk("b1", "s", "coffee beans"), Chunk("b2", "s", "pipe fittings")], HashEmbeddings())
    assert first.search("coffee beans", 20) == ["a1"]
    assert second.search("pipe fittings", 20) == ["b2", "b1"]


def test_c5_answers_a_cafe_question_with_the_scripted_llm(monkeypatch):
    _need_rag()
    monkeypatch.setattr(hybrid, "load_embeddings", HashEmbeddings)
    monkeypatch.setattr(hybrid, "load_reranker", OverlapReranker)
    gold_store, _ = load_gold(CAFE)
    question = "Did I already pay invoice NS-1048?"
    reply = {"answerability": "ANSWER", "answer": "Scripted answer.", "as_of": "2026-09-24"}
    llm = ScriptedLLM(replies={question: reply})

    cfg = build_configs(CAFE, gold_store, None, "Ember & Oat Cafe", AS_OF, ["C5"])["C5"]
    out = cfg.answer(llm, [], question)

    assert json.loads(out.result.text) == reply
    assert len(out.context) == 8
    assert any("NS-1048" in c["chunk_id"] for c in out.context)
    assert out.known_evidence == {c.chunk_id for c in build_raw_chunks(CAFE)}
    prompt = llm.calls[0][1][-1].text
    positions = [prompt.index(f"[{c['chunk_id']}]") for c in out.context]
    assert positions == sorted(positions)


def test_missing_extra_gives_an_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "langchain_chroma", None)
    monkeypatch.setattr(hybrid, "load_embeddings", HashEmbeddings)
    monkeypatch.setattr(hybrid, "load_reranker", OverlapReranker)
    gold_store, _ = load_gold(CAFE)
    with pytest.raises(SystemExit, match="rag"):
        build_configs(CAFE, gold_store, None, "Ember & Oat Cafe", AS_OF, ["C5"])


# ------------------------------------------------------------ logs and diagnosis


def test_c5_log_rows_are_valid_and_diagnosed(tmp_path):
    from cashbooks.scoring import write_log

    spec = importlib.util.spec_from_file_location("retrieval_diagnosis", PROJECT / "evaluation" / "retrieval_diagnosis.py")
    rd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rd)

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "queries.yaml").write_text((PROJECT / "evaluation" / "queries.yaml").read_text(encoding="utf-8"))
    (bundle / "gold.yaml").write_text("Q01:\n  - evidence: [txn_02]\n    values: {}\n")
    row = LogRow(
        query_id="Q01", turn_index=0, turn_text="q", scenario="mini", business_type="cafe", split="dev",
        configuration="C5", model_version="scripted", prompt_version="v", code_commit="x",
        context=[{"chunk_id": "txn_01", "source": "s"}, {"chunk_id": "txn_02", "source": "s"}],
        raw_response="{}", parsed_ok=True, expected=Answerability.ANSWER, success=True, scores={},
        latency_ms=0, input_tokens=0, output_tokens=0,
    )
    write_log([row], tmp_path / "log.jsonl")
    analysis = rd.analyze_run(tmp_path, bundle_override=bundle)
    stats = rd.compute_retrieval_at_rank(analysis["turns"])["C5"]
    assert stats["recall_at_k"][8] == 1.0
    assert stats["mrr"] == 0.5
    assert "| C5 |" in rd.format_retrieval_md(analysis)


def test_demo_refuses_c5_when_the_extra_is_missing(monkeypatch):
    from cashbooks.demo.web import CONFIGS, DemoService

    assert CONFIGS["C5"][0] == "Hybrid search + reranking"
    monkeypatch.setitem(sys.modules, "langchain_chroma", None)
    with pytest.raises(ValueError, match="rag"):
        DemoService().create("C5")


def test_offline_comparison_only_accepts_development_bundles():
    spec = importlib.util.spec_from_file_location("compare_retrieval", PROJECT / "evaluation" / "compare_retrieval.py")
    cr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cr)
    with pytest.raises(SystemExit, match="development"):
        cr.collect_turns(PROJECT / "data" / "test" / "any_bundle", ["C1"])
    assert {r["configuration"] for r in cr.collect_turns(CAFE, ["C1"])} == {"C1"}
