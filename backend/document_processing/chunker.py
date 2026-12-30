"""Split extracted PDF pages into overlapping text chunks with page references."""
import re
from utils.helpers import new_id

CHUNK_SIZE = 1100
CHUNK_OVERLAP = 150


def chunk_pages(pages: list[dict], document_id: str,
                chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """Create searchable chunks preserving the 1-based source page number."""
    chunks = []
    idx = 0
    for page in pages:
        text = re.sub(r"\s+", " ", page.get("text") or "").strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(len(text), start + chunk_size)
            segment = text[start:end].strip()
            if segment:
                chunks.append({
                    "_id": new_id(),
                    "document_id": document_id,
                    "chunk_index": idx,
                    "page": int(page.get("page") or 1),
                    "text": segment,
                })
                idx += 1
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks
