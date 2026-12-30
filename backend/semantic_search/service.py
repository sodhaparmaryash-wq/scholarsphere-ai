"""FAISS-backed semantic and hybrid search over document chunks.

Vectors are L2-normalised and stored in faiss.IndexFlatIP, so inner-product scores
are exactly cosine similarities in [0, 1] for non-negative text features.
"""
import json
import math
import re
from pathlib import Path

import faiss
import numpy as np

from backend.embeddings.service import EmbeddingService
from config import Config
from services.runtime import services
from utils.helpers import new_id, utc_now_iso

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,}")


class VectorIndex:
    def __init__(self, dim: int, store_dir: Path | None = None):
        self.dim = dim
        self.store_dir = Path(store_dir) if store_dir else Config.VECTOR_STORE_DIR
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.store_dir / "faiss.index"
        self.meta_path = self.store_dir / "metadata.json"
        self.index = faiss.IndexFlatIP(dim)
        self.metadata: list[dict] = []
        self._load()

    def _load(self) -> None:
        if self.index_path.exists() and self.meta_path.exists():
            try:
                self.index = faiss.read_index(str(self.index_path))
                self.metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
                if self.index.d != self.dim:
                    raise ValueError("Index dimension mismatch")
            except Exception:  # noqa: BLE001
                self.index = faiss.IndexFlatIP(self.dim)
                self.metadata = []

    def rebuild(self, vectors: np.ndarray, metadata: list[dict]) -> None:
        self.index = faiss.IndexFlatIP(self.dim)
        self.metadata = metadata
        if vectors is not None and len(vectors):
            faiss.normalize_L2(vectors)
            self.index.add(np.ascontiguousarray(vectors, dtype=np.float32))
        self.save()

    def save(self) -> None:
        faiss.write_index(self.index, str(self.index_path))
        self.meta_path.write_text(json.dumps(self.metadata, ensure_ascii=False), encoding="utf-8")

    def search(self, vector: np.ndarray, k: int) -> list[tuple[float, dict]]:
        if self.index.ntotal == 0:
            return []
        k = min(k, self.index.ntotal)
        vec = np.ascontiguousarray(vector.reshape(1, -1), dtype=np.float32)
        faiss.normalize_L2(vec)
        scores, ids = self.index.search(vec, k)
        return [(float(score), self.metadata[int(idx)])
                for score, idx in zip(scores[0], ids[0]) if int(idx) >= 0]

    def status(self) -> dict:
        return {"vectors": self.index.ntotal, "dimension": self.dim, "uses_faiss": True}


def _chunk_embedding_text(chunk: dict, doc: dict) -> str:
    """Include document context so chunks with pronouns/titles still embed meaningfully."""
    return (
        f"Title: {doc.get('title', '')}\n"
        f"Subjects: {', '.join(doc.get('subjects', []))}\n"
        f"Keywords: {', '.join(doc.get('keywords', []))}\n"
        f"Abstract: {(doc.get('abstract') or '')[:600]}\n"
        f"Text: {chunk.get('text', '')}"
    )


def _keyword_score(query: str, text: str) -> float:
    q_tokens = set(TOKEN_RE.findall(query.lower()))
    d_tokens = set(TOKEN_RE.findall(text.lower()))
    if not q_tokens or not d_tokens:
        return 0.0
    overlap = len(q_tokens & d_tokens)
    return overlap / math.sqrt(len(q_tokens) * len(d_tokens))


def rebuild_index(store=None, force: bool = False) -> VectorIndex:
    store = store or services.store
    embedder = _get_embedder()
    index = _get_index(embedder.dim)
    chunks = store["document_chunks"].all()
    docs = {d["_id"]: d for d in store["documents"].all()}
    texts, metadata = [], []
    for chunk in chunks:
        doc = docs.get(chunk.get("document_id"))
        if not doc:
            continue
        texts.append(_chunk_embedding_text(chunk, doc))
        metadata.append({
            "chunk_id": chunk["_id"],
            "document_id": doc["_id"],
            "page": chunk.get("page", 1),
            "chunk_index": chunk.get("chunk_index", 0),
            "text": chunk.get("text", ""),
            "title": doc.get("title", ""),
            "authors": doc.get("authors", []),
            "year": doc.get("year"),
            "institution": doc.get("institution", ""),
            "subjects": doc.get("subjects", []),
            "keywords": doc.get("keywords", []),
            "access": doc.get("access", "public"),
            "is_sample": bool(doc.get("is_sample")),
        })
    vectors = embedder.encode(texts) if texts else np.zeros((0, embedder.dim), dtype=np.float32)
    index.rebuild(vectors, metadata)
    return index


def _get_embedder() -> EmbeddingService:
    if getattr(services, "embedder", None) is None:
        from flask import current_app, has_app_context
        cfg = current_app.config if has_app_context() else Config
        services.embedder = EmbeddingService(
            backend=cfg.get("EMBEDDING_BACKEND", "auto"),
            model_name=cfg.get("EMBEDDING_MODEL", ""),
            dim=int(cfg.get("EMBEDDING_DIM", 384)),
            local_only=bool(cfg.get("EMBEDDING_LOCAL_ONLY", True)),
        )
    return services.embedder


def _get_index(dim: int) -> VectorIndex:
    if getattr(services, "vector_index", None) is None or services.vector_index.dim != dim:
        services.vector_index = VectorIndex(dim)
    return services.vector_index


def _passes_filters(meta: dict, filters: dict | None) -> bool:
    if not filters:
        return True
    if filters.get("author") and filters["author"] not in meta.get("authors", []):
        return False
    if filters.get("subject") and filters["subject"] not in meta.get("subjects", []):
        return False
    if filters.get("institution") and filters["institution"] != meta.get("institution", ""):
        return False
    if filters.get("year"):
        try:
            if int(filters["year"]) != meta.get("year"):
                return False
        except (TypeError, ValueError):
            return False
    return True


def search(query: str, top_k: int = 10, filters: dict | None = None,
           mode: str = "hybrid", user=None) -> dict:
    """Return document-level results with their best matching chunk and cosine score."""
    embedder = _get_embedder()
    index = _get_index(embedder.dim)
    if index.index.ntotal == 0 or not (query or "").strip():
        return {"query": query, "mode": mode, "results": [], "backend": embedder.status()}
    q_vec = embedder.encode([query])[0]
    candidates = index.search(q_vec, min(max(top_k * 8, 40), index.index.ntotal))
    best_by_doc: dict[str, dict] = {}
    for cosine, meta in candidates:
        if not _passes_filters(meta, filters):
            continue
        if user is None or not getattr(user, "is_authenticated", False):
            if meta.get("access") != "public":
                continue
        lexical = _keyword_score(query, f"{meta['title']} {meta['text']} {' '.join(meta.get('keywords', []))}")
        if mode == "semantic":
            combined = cosine
        elif mode == "keyword":
            combined = lexical
        else:
            combined = 0.75 * cosine + 0.25 * lexical
        doc_id = meta["document_id"]
        if combined > best_by_doc.get(doc_id, {}).get("score", -1):
            best_by_doc[doc_id] = {
                "document_id": doc_id,
                "title": meta["title"],
                "authors": meta["authors"],
                "year": meta["year"],
                "institution": meta["institution"],
                "subjects": meta["subjects"],
                "keywords": meta["keywords"],
                "page": meta["page"],
                "chunk_id": meta["chunk_id"],
                "snippet": meta["text"][:420],
                "cosine_similarity": round(cosine, 4),
                "lexical_score": round(lexical, 4),
                "score": round(combined, 4),
                "is_sample": meta.get("is_sample", False),
            }
    ranked = sorted(best_by_doc.values(), key=lambda r: -r["score"])[:top_k]
    return {"query": query, "mode": mode, "results": ranked, "backend": embedder.status()}


def related_documents(doc_id: str, top_k: int = 5, user=None) -> list[dict]:
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc:
        return []
    query = f"{doc.get('title', '')} {doc.get('abstract', '')} {' '.join(doc.get('keywords', []))}"
    result = search(query, top_k=top_k + 1, user=user)
    return [r for r in result["results"] if r["document_id"] != doc_id][:top_k]


def suggestions(prefix: str, limit: int = 8) -> list[str]:
    text = (prefix or "").strip().lower()
    if len(text) < 2:
        return []
    pool: set[str] = set()
    for doc in services.store["documents"].all():
        pool.update(doc.get("keywords", []))
        pool.update(doc.get("subjects", []))
    return sorted([p for p in pool if text in p.lower()], key=lambda s: (not s.lower().startswith(text), s))[:limit]


def save_search(user_id: int, query: str, mode: str, result_count: int) -> dict:
    entry = {
        "_id": new_id(), "user_id": user_id, "query": query, "mode": mode,
        "result_count": result_count, "created_at": utc_now_iso(),
    }
    services.store["search_history"].insert_one(entry)
    return entry


def get_search_history(user_id: int, limit: int = 20) -> list[dict]:
    return services.store["search_history"].find({"user_id": user_id}, sort=[("created_at", -1)], limit=limit)
