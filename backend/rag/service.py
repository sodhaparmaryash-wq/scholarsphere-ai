"""Retrieval-Augmented Generation (RAG) service with strict grounding rules.

Every answer is built only from retrieved document chunks. Each chunk keeps its
document title and 1-based PDF page number. When no LLM API key is configured,
the service returns an extractive, source-grounded response instead of calling
an external model. It never invents citations and abstains when evidence is weak.
"""
from collections import Counter
import math
import re

import numpy as np
import requests

from backend.semantic_search import service as search_service
from config import Config
from models.extensions import logger
from services.runtime import services

STOP = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "what", "which", "how", "does", "do", "is", "of", "in", "on", "to", "a", "an",
        "about", "paper", "documents", "document", "research", "study", "explain", "summarize"}

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,}")


class LLMUnavailable(Exception):
    pass


def _cfg():
    from flask import current_app, has_app_context
    if has_app_context():
        return current_app.config
    return {k: getattr(Config, k) for k in dir(Config) if k.isupper()}


def llm_status() -> dict:
    cfg = _cfg()
    configured = bool(cfg.get("LLM_API_KEY"))
    return {
        "configured": configured,
        "mode": "Configured LLM provider" if configured else "Grounded extractive mode (no LLM key)",
        "model": cfg.get("LLM_MODEL", "") if configured else None,
    }


def _tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOP and len(t) >= 3}


def retrieve_chunks(question: str, top_k: int = 6, doc_ids: list[str] | None = None,
                    user=None) -> list[dict]:
    """Retrieve the most relevant chunks with page-level provenance."""
    embedder = search_service._get_embedder()
    index = search_service._get_index(embedder.dim)
    if index.index.ntotal == 0 or not (question or "").strip():
        return []
    q_vec = embedder.encode([question])[0]
    allowed = set(doc_ids) if doc_ids else None
    q_tokens = _tokens(question)
    results = []
    seen_texts = set()
    for cosine, meta in index.search(q_vec, min(index.index.ntotal, 80)):
        if allowed and meta["document_id"] not in allowed:
            continue
        if user is None or not getattr(user, "is_authenticated", False):
            if meta.get("access") != "public":
                continue
        snippet = meta.get("text", "")
        key = snippet[:120]
        if key in seen_texts:
            continue
        seen_texts.add(key)
        overlap = len(q_tokens & _tokens(snippet))
        results.append({
            "source_id": f"S{len(results) + 1}",
            "document_id": meta["document_id"],
            "title": meta["title"],
            "authors": meta.get("authors", []),
            "year": meta.get("year"),
            "page": meta.get("page", 1),
            "text": snippet,
            "cosine": round(cosine, 4),
            "lexical_overlap": overlap,
        })
        if len(results) >= top_k:
            break
    return results


def _format_sources(sources: list[dict]) -> str:
    lines = []
    for s in sources:
        meta = f"{s['title']} ({s['year'] or 'n.d.'}), p. {s['page']}"
        lines.append(f"[{s['source_id']}] {meta}\n{s['text']}")
    return "\n\n".join(lines)


def _public_sources(sources: list[dict]) -> list[dict]:
    return [{
        "source_id": s["source_id"],
        "document_id": s["document_id"],
        "title": s["title"],
        "authors": s["authors"],
        "year": s["year"],
        "page": s["page"],
        "cosine": s["cosine"],
        "excerpt": s["text"][:260],
    } for s in sources]


def _call_llm(system_prompt: str, user_prompt: str) -> str:
    cfg = _cfg()
    api_key = cfg.get("LLM_API_KEY")
    if not api_key:
        raise LLMUnavailable("LLM_API_KEY is not configured")
    base = (cfg.get("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": cfg.get("LLM_MODEL", "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }
    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload, timeout=int(cfg.get("LLM_TIMEOUT", 45)),
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return str(content).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM request failed: %s", exc)
        raise LLMUnavailable(f"Configured LLM provider failed: {exc}") from exc


SYSTEM_PROMPT = (
    "You are a careful academic research assistant. Answer ONLY from the numbered source "
    "excerpts provided. Cite every factual claim using [S#] identifiers that match the "
    "sources. Never invent citations, numbers, authors, or findings. If the sources do not "
    "contain the answer, respond exactly: 'The answer is not present in the provided documents.' "
    "Keep the answer concise and structured."
)


def _extractive_answer(question: str, sources: list[dict]) -> str:
    """Rank verbatim sentences from retrieved chunks; no paraphrasing or invention."""
    q_tokens = _tokens(question)
    scored = []
    for s in sources:
        for sentence in SENTENCE_RE.split(s["text"]):
            sentence = sentence.strip()
            if len(sentence) < 35:
                continue
            s_tokens = _tokens(sentence)
            if not s_tokens:
                continue
            overlap = len(q_tokens & s_tokens)
            score = overlap / math.sqrt(len(q_tokens or {"x"}) * len(s_tokens))
            if overlap >= 2 or score >= 0.32:
                scored.append((score, s["source_id"], s["page"], sentence))
    scored.sort(key=lambda row: -row[0])
    chosen = scored[:5]
    if not chosen:
        return "The answer is not present in the provided documents."
    lines = [f"- {sentence} [{sid}, p. {page}]" for _, sid, page, sentence in chosen]
    return "Source-based extract (verbatim evidence from the repository):\n\n" + "\n".join(lines)


def answer_question(question: str, doc_ids: list[str] | None = None,
                    top_k: int = 6, user=None) -> dict:
    sources = retrieve_chunks(question, top_k=top_k, doc_ids=doc_ids, user=user)
    if not sources or (sources[0]["cosine"] < 0.06 and sources[0]["lexical_overlap"] == 0):
        return {
            "question": question,
            "answer": "The answer is not present in the provided documents. Try rephrasing or uploading relevant papers.",
            "sources": [],
            "mode": "abstained",
            "llm": llm_status(),
            "grounded": True,
        }
    context = _format_sources(sources)
    prompt = f"Question: {question}\n\nNumbered sources:\n{context}\n\nAnswer with [S#] citations:"
    mode = "llm_rag"
    try:
        answer = _call_llm(SYSTEM_PROMPT, prompt)
        if not answer:
            raise LLMUnavailable("Empty LLM response")
    except LLMUnavailable as exc:
        answer = _extractive_answer(question, sources)
        mode = "extractive_local"
        if not answer.startswith("The answer is not present"):
            answer += f"\n\n_Extractive fallback: {str(exc)}._"
    return {
        "question": question,
        "answer": answer,
        "sources": _public_sources(sources),
        "mode": mode,
        "llm": llm_status(),
        "grounded": True,
    }


def _section_sentences(text: str, headers: tuple[str, ...]) -> list[str]:
    for header in headers:
        m = re.search(rf"\b{header}\b\s*[:\.]?\s*(.*?)(?=\b(?:Methodology|Findings|Limitations|Conclusion|References|Abstract)\b|$)",
                      text, re.I | re.S)
        if m:
            return [s.strip() for s in SENTENCE_RE.split(m.group(1).strip()) if len(s.strip()) > 25]
    return []


def summarize_documents(doc_ids: list[str], user=None) -> dict:
    """Structured, source-cited summary of one or more documents."""
    if not doc_ids:
        return {"answer": "Select at least one document to summarize.", "sources": [], "mode": "empty"}
    docs = [services.store["documents"].find_one({"_id": did}) for did in doc_ids]
    docs = [d for d in docs if d]
    if not docs:
        return {"answer": "Selected documents were not found.", "sources": [], "mode": "empty"}
    all_sources = []
    sections = {}
    for label, headers in {
        "Methodology": ("Methodology", "Methods", "Method"),
        "Findings": ("Findings", "Results"),
        "Limitations": ("Limitations",),
        "Conclusion": ("Conclusion", "Conclusions"),
    }.items():
        sections[label] = []
    for doc in docs:
        chunks = services.store["document_chunks"].find(
            {"document_id": doc["_id"]}, sort=[("chunk_index", 1)]
        )
        combined = " ".join(c.get("text", "") for c in chunks)
        if not combined:
            combined = doc.get("abstract", "")
        first_page = max(1, min(c.get("page", 1) for c in chunks)) if chunks else 1
        for label, headers in {
            "Methodology": ("Methodology", "Methods", "Method"),
            "Findings": ("Findings", "Results"),
            "Limitations": ("Limitations",),
            "Conclusion": ("Conclusion", "Conclusions"),
        }.items():
            sentences = _section_sentences(combined, headers)
            if sentences:
                page = next((c.get("page", first_page) for c in chunks
                             if any(h.lower() in c.get("text", "").lower() for h in headers)), first_page)
                sid = f"S{len(all_sources) + 1}"
                all_sources.append({
                    "source_id": sid, "document_id": doc["_id"], "title": doc["title"],
                    "authors": doc.get("authors", []), "year": doc.get("year"),
                    "page": page, "cosine": 1.0, "excerpt": " ".join(sentences)[:260],
                })
                sections[label].append(f"- {doc['title']}: {' '.join(sentences[:3])} [{sid}, p. {page}]")
        if not any(doc["title"] in line for lines in sections.values() for line in lines):
            sid = f"S{len(all_sources) + 1}"
            all_sources.append({
                "source_id": sid, "document_id": doc["_id"], "title": doc["title"],
                "authors": doc.get("authors", []), "year": doc.get("year"),
                "page": first_page, "cosine": 1.0, "excerpt": (doc.get("abstract") or "")[:260],
            })
            sections["Conclusion"].append(f"- {doc['title']}: {doc.get('abstract', 'No abstract.')[:400]} [{sid}, p. {first_page}]")

    parts = [f"Structured summary of {len(docs)} document(s) (verbatim evidence):"]
    for label, lines in sections.items():
        if lines:
            parts.append(f"\n**{label}**\n" + "\n".join(lines))
        else:
            parts.append(f"\n**{label}**\n- Not stated explicitly in the indexed text of these documents.")
    return {
        "question": "Summarize selected documents",
        "answer": "\n".join(parts),
        "sources": all_sources,
        "mode": "extractive_structured",
        "llm": llm_status(),
        "grounded": True,
    }


def compare_documents(doc_ids: list[str], user=None) -> dict:
    """Side-by-side, source-cited comparison of two or more papers."""
    summary = summarize_documents(doc_ids, user=user)
    if summary["mode"] == "empty":
        return summary
    header = "Comparison based on indexed text (verbatim section evidence):\n"
    return {
        **summary,
        "answer": header + summary["answer"].split(":\n", 1)[-1],
        "mode": "extractive_comparison",
    }


def explain_concept(concept: str, user=None) -> dict:
    return answer_question(f"What does the repository say about {concept}?", top_k=5, user=user)


def suggest_topics(focus: str = "", limit: int = 6) -> dict:
    """Topic suggestions derived strictly from repository keywords and subjects."""
    docs = services.store["documents"].all()
    counts: Counter = Counter()
    for doc in docs:
        haystack = " ".join(doc.get("keywords", []) + doc.get("subjects", []) + [doc.get("title", "")]).lower()
        if focus and focus.lower() not in haystack:
            continue
        for kw in doc.get("keywords", []):
            counts[kw.lower()] += 1
    if not counts:
        return {"topics": [], "note": "No repository keywords matched this focus area."}
    topics = []
    for term, freq in counts.most_common(limit * 3):
        related = [d["title"] for d in docs if term in " ".join(d.get("keywords", [])).lower()][:2]
        topics.append({"topic": term, "keyword_frequency": freq, "example_documents": related})
        if len(topics) >= limit:
            break
    return {
        "topics": topics,
        "note": "Derived purely from existing repository keywords; no external literature invented.",
    }
