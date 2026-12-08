"""C5: hybrid retrieval with reranking over the same raw chunks as C1.

BM25 and dense embeddings each rank the chunks, reciprocal rank fusion merges
the two lists into 20 candidates, and a cross-encoder reranks them down to k.
The query, prompt, history and log format are inherited from C1's classes, so
C5 differs from C1 only in retrieval.

The retrieval libraries are imported only when C5 is built. Install them with
the optional extra, from project/code: pip install -e ".[rag]"
"""

from __future__ import annotations

import uuid
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from typing import Protocol

from cashbooks.configs.answer import RetrievalConfig
from cashbooks.configs.retrieval import BM25Retriever, Chunk, build_raw_chunks

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
CANDIDATES = 20  # taken from each ranking, and kept after fusion
RRF_C = 60       # the usual constant from the RRF paper (Cormack et al., 2009)
DEVICE = "cpu"   # fixed, so scores do not depend on which accelerator is present

_MODULES = ("chromadb", "langchain_chroma", "langchain_community", "langchain_core",
            "langchain_huggingface", "sentence_transformers")
INSTALL_HINT = 'C5 needs the optional "rag" extra: from project/code, run pip install -e ".[rag]"'


class Dense(Protocol):
    def search(self, query: str, k: int) -> list[str]: ...


class Reranker(Protocol):
    def score(self, pairs: list[tuple[str, str]]) -> list[float]: ...


def extra_installed() -> bool:
    return all(find_spec(name) is not None for name in _MODULES)


def rrf_fuse(rankings: list[list[str]], limit: int, c: int = RRF_C) -> list[str]:
    """Reciprocal rank fusion: each list adds 1 / (c + rank) to an ID's score. Ties go to the lower ID."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (c + rank)
    return sorted(scores, key=lambda cid: (-scores[cid], cid))[:limit]


def _passage(chunk: Chunk) -> str:
    return f"{chunk.source}\n{chunk.text}"  # BM25 also indexes the source label with the text


@lru_cache(maxsize=1)
def load_embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL, model_kwargs={"device": DEVICE})


@lru_cache(maxsize=1)
def load_reranker():
    from langchain_community.cross_encoders import HuggingFaceCrossEncoder
    return HuggingFaceCrossEncoder(model_name=RERANKER_MODEL, model_kwargs={"device": DEVICE})


class DenseIndex:
    """An in-memory Chroma collection holding one bundle's chunks."""

    def __init__(self, chunks: list[Chunk], embeddings):
        import chromadb
        from langchain_chroma import Chroma
        from langchain_core.documents import Document

        # In-memory clients share one database per process, so every index needs its own collection.
        self.store = Chroma(
            collection_name=f"chunks-{uuid.uuid4().hex}",
            embedding_function=embeddings,
            client=chromadb.EphemeralClient(chromadb.Settings(anonymized_telemetry=False)),
            collection_metadata={"hnsw:space": "cosine"},
        )
        self.store.add_documents(
            [Document(page_content=_passage(c), metadata={"chunk_id": c.chunk_id}) for c in chunks],
            ids=[c.chunk_id for c in chunks],
        )

    def search(self, query: str, k: int) -> list[str]:
        return [d.metadata["chunk_id"] for d in self.store.similarity_search(query, k=k)]


class HybridRetriever(BM25Retriever):
    """Replaces BM25Retriever.search; search_conversation is inherited unchanged."""

    def __init__(self, chunks: list[Chunk], dense: Dense, reranker: Reranker):
        super().__init__(chunks)
        self.dense, self.reranker = dense, reranker
        self.by_id = {c.chunk_id: c for c in chunks}

    def search(self, query: str, k: int = 8) -> list[Chunk]:
        sparse_ids = [c.chunk_id for c in super().search(query, CANDIDATES)]
        fused = rrf_fuse([sparse_ids, self.dense.search(query, CANDIDATES)], limit=CANDIDATES)
        candidates = [self.by_id[cid] for cid in fused]
        scores = self.reranker.score([(query, _passage(c)) for c in candidates])
        order = sorted(range(len(candidates)), key=lambda i: -float(scores[i]))  # stable: ties keep the fused order
        return [candidates[i] for i in order[:k]]


class HybridRetrievalConfig(RetrievalConfig):
    """C5. Answers exactly as C1 does; only the retriever differs."""

    def __init__(self, name: str, retriever: HybridRetriever, business_name: str, as_of):
        super().__init__(name, retriever, business_name, as_of)


def build_hybrid_retriever(bundle: Path) -> HybridRetriever:
    if not extra_installed():
        raise SystemExit(INSTALL_HINT)
    chunks = build_raw_chunks(bundle)
    return HybridRetriever(chunks, DenseIndex(chunks, load_embeddings()), load_reranker())
