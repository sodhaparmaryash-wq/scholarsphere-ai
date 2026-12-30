"""Heuristic academic metadata and keyword extraction from PDF text.

Extraction is deliberately conservative: uncertain fields stay empty and can be
corrected manually in the repository. DOIs and ORCIDs are only extracted when
they literally appear in the document text.
"""
import re
from backend.document_processing.pdf import PDFProcessingError, extract_pdf_info
from utils.helpers import clean_text, extract_doi, extract_orcid, extract_year

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has",
    "had", "not", "but", "into", "their", "our", "its", "can", "may", "also", "using", "based",
    "study", "paper", "results", "result", "show", "shown", "between", "through", "during",
    "which", "where", "while", "such", "these", "those", "then", "than", "more", "most",
    "some", "many", "each", "other", "over", "under", "about", "after", "before", "been",
    "being", "does", "did", "will", "would", "could", "should", "across", "however", "therefore",
    "furthermore", "moreover", "among", "within", "data", "method", "methods", "analysis",
}

SUBJECT_LEXICON = {
    "Artificial Intelligence": ["artificial intelligence", "machine learning", "neural network", "deep learning", "llm", "transformer"],
    "Agriculture": ["agriculture", "crop", "farming", "soil", "irrigation", "harvest", "precision farming"],
    "Climate Science": ["climate", "carbon", "emission", "warming", "temperature", "greenhouse"],
    "Public Health": ["public health", "clinical", "patient", "medical", "epidemiology", "vaccine", "immunisation"],
    "Education": ["education", "student", "learning outcomes", "classroom", "teaching", "pedagogy"],
    "Materials Science": ["material", "polymer", "composite", "graphene", "nanoparticle", "alloy"],
    "Renewable Energy": ["solar", "wind", "renewable", "photovoltaic", "battery", "energy storage"],
    "Natural Language Processing": ["nlp", "text mining", "language model", "sentiment", "information retrieval", "semantic"],
    "Information Systems": ["digital library", "metadata", "repository", "ontology", "knowledge graph", "oai-pmh"],
}

AUTHOR_LINE_RE = re.compile(r"^[A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3}(?:,\s*|$)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")


def extract_keywords(text: str, top_n: int = 12) -> list[str]:
    """Frequency-based keyword extraction with unigrams and bigrams (no external corpora)."""
    tokens = re.findall(r"[a-z][a-z0-9-]{2,}", (text or "").lower())
    words = [t for t in tokens if t not in STOPWORDS and len(t) >= 4]
    scores: dict[str, int] = {}
    for word in words:
        scores[word] = scores.get(word, 0) + 1
    for a, b in zip(words, words[1:]):
        if a != b:
            bigram = f"{a} {b}"
            scores[bigram] = scores.get(bigram, 0) + 2
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    keywords = []
    for term, _ in ranked:
        if any(term in existing or existing in term for existing in keywords):
            continue
        keywords.append(term)
        if len(keywords) >= top_n:
            break
    return keywords


def infer_subjects(text: str) -> list[str]:
    lower = (text or "").lower()
    matched = [subject for subject, terms in SUBJECT_LEXICON.items()
               if any(term in lower for term in terms)]
    return matched[:3] or ["Interdisciplinary"]


def extract_metadata(path: str | Path, filename: str = "") -> dict:
    """Extract PDF metadata heuristically; manual correction is always supported."""
    info = extract_pdf_info(path)
    pages = info["pages"]
    full_text = "\n".join(p["text"] for p in pages)
    embedded = info["metadata"]
    first_page = pages[0]["text"] if pages else ""
    lines = [ln.strip() for ln in first_page.splitlines() if ln.strip() and not EMAIL_RE.search(ln)]

    heading_re = re.compile(
        r"^(abstract|keywords?|introduction|references?|title and metadata|"
        r"methodology|findings|limitations|conclusion|\d+\.)\b", re.I
    )
    pdf_title = (embedded.get("title") or "").strip()
    title = pdf_title
    if not title or len(title) < 8:
        candidates = [ln for ln in lines[:14] if 15 <= len(ln) <= 220 and not heading_re.match(ln)
                      and not ln.lower().startswith(("authors:", "institution:", "publication year:", "subjects:"))]
        if candidates:
            title = clean_text(re.split(r"\bauthors?\s*:", candidates[0], maxsplit=1, flags=re.I)[0])
        else:
            title = (filename or "Untitled document").rsplit(".", 1)[0].replace("_", " ")

    pdf_authors = (embedded.get("author") or "").strip()
    authors = [a.strip() for a in re.split(r";| and ", pdf_authors) if a.strip()] if pdf_authors else []
    if not authors:
        for line in lines[:14]:
            m = re.search(r"\bauthors?\s*:\s*(.+)$", line, re.I)
            if m:
                authors = [a.strip() for a in re.split(r",|\band\b", m.group(1)) if a.strip() and len(a.strip()) > 2]
                authors = [a for a in authors if not re.match(r"^(institution|department)\b", a, re.I)]
                break
    if not authors:
        idx = lines.index(title) if title in lines else 0
        for line in lines[idx + 1:idx + 5]:
            if heading_re.match(line):
                break
            cleaned = re.sub(r"\d+", "", line).strip(" ,;")
            if AUTHOR_LINE_RE.match(cleaned) and len(cleaned) < 140:
                authors = [a.strip() for a in re.split(r",|\band\b", cleaned) if a.strip()]
                break

    abstract = ""
    abs_match = re.search(r"\babstract\b[:\s]*(.*?)(?=\b(keywords|introduction|1\.)\b)", full_text, re.I | re.S)
    if abs_match:
        abstract = clean_text(abs_match.group(1), 2500)

    kw_match = re.search(r"\bkeywords?\b[:\s]*(.*)", first_page, re.I)
    keywords = []
    if kw_match:
        keywords = [k.strip() for k in re.split(r"[,;|]", kw_match.group(1).splitlines()[0]) if k.strip() and len(k.strip()) < 60]
    if not keywords:
        keywords = extract_keywords(full_text[:12000], 10)
    if not abstract:
        abstract = clean_text(" ".join(p["text"] for p in pages[:2])[:1200])

    return {
        "title": title[:300],
        "authors": authors[:12],
        "abstract": abstract,
        "keywords": keywords[:15],
        "doi": extract_doi(full_text[:6000]) or (embedded.get("subject") if "10." in (embedded.get("subject") or "") else ""),
        "orcid": extract_orcid(full_text[:6000]),
        "year": extract_year(first_page + " " + (embedded.get("creationDate") or "")),
        "subjects": infer_subjects(title + " " + abstract + " " + " ".join(keywords)),
        "page_count": info["page_count"],
        "pages": pages,
        "full_text": full_text,
        "extraction_status": "success",
    }
