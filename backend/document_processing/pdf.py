"""PDF text extraction using PyMuPDF (modern `pymupdf` import, no deprecated fitz)."""
from pathlib import Path
import pymupdf


class PDFProcessingError(Exception):
    pass


def extract_pdf_pages(path: str | Path) -> list[dict]:
    """Return [{page, text}] with 1-based page numbers."""
    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:  # noqa: BLE001
        raise PDFProcessingError(f"Could not open PDF: {exc}") from exc
    try:
        pages = []
        for index, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            pages.append({"page": index, "text": text})
        return pages
    finally:
        doc.close()


def extract_pdf_info(path: str | Path) -> dict:
    """PDF embedded metadata plus full page text."""
    try:
        doc = pymupdf.open(str(path))
        meta = dict(doc.metadata or {})
        page_count = doc.page_count
        doc.close()
    except Exception as exc:  # noqa: BLE001
        raise PDFProcessingError(f"Could not read PDF metadata: {exc}") from exc
    return {"metadata": meta, "page_count": page_count, "pages": extract_pdf_pages(path)}


def extract_first_page_text(path: str | Path) -> str:
    pages = extract_pdf_pages(path)
    return pages[0]["text"] if pages else ""
