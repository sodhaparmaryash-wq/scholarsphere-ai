"""Populate a fresh installation with synthetic sample documents, chunks and graph data."""
from pathlib import Path
from config import BASE_DIR
from backend.document_processing.chunker import chunk_pages
from services.sample_data import SAMPLE_RECORDS, build_sample_pdf
from utils.helpers import new_id, utc_now_iso


def _dublin_core(doc: dict) -> dict:
    return {
        "dc:title": doc["title"],
        "dc:creator": list(doc["authors"]),
        "dc:subject": list(doc["subjects"]) + list(doc["keywords"]),
        "dc:description": doc["abstract"],
        "dc:date": str(doc["year"]),
        "dc:publisher": doc["institution"],
        "dc:type": "Text",
        "dc:format": "application/pdf",
        "dc:language": "en",
        "dc:identifier": doc.get("doi") or doc["key"],
        "dc:rights": "Synthetic demonstration record; educational use only",
    }


def seed_if_empty(store, force: bool = False) -> int:
    """Create sample PDFs, documents and chunks when the document collection is empty."""
    docs_col = store["documents"]
    if docs_col.count_documents({}) > 0 and not force:
        return 0

    sample_dir = BASE_DIR / "uploads" / "samples"
    sample_dir.mkdir(parents=True, exist_ok=True)
    inserted = 0

    for record in SAMPLE_RECORDS:
        pdf_path = sample_dir / f"{record['key']}.pdf"
        pages = build_sample_pdf(record, pdf_path)
        doc_id = new_id()
        doc = {
            "_id": doc_id,
            "key": record["key"],
            "title": record["title"],
            "authors": record["authors"],
            "abstract": record["abstract"],
            "keywords": record["keywords"],
            "subjects": record["subjects"],
            "institution": record["institution"],
            "department": record["department"],
            "year": record["year"],
            "doi": "",
            "orcid": "",
            "file_path": str(pdf_path.relative_to(BASE_DIR)).replace("\\", "/"),
            "filename": pdf_path.name,
            "file_size": pdf_path.stat().st_size,
            "page_count": len(pages),
            "access": "public",
            "uploader_id": None,
            "uploaded_by": "Sample Data Seeder",
            "version": 1,
            "version_chain": [],
            "is_sample": True,
            "extraction_status": "success",
            "views": 0,
            "downloads": 0,
            "dc": _dublin_core({
                **record, "key": record["key"], "doi": ""
            }),
            "created_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        docs_col.insert_one(doc)
        chunks = chunk_pages(pages, doc_id)
        if chunks:
            store["document_chunks"].insert_many(chunks)
        inserted += 1

    # Sync graph and FAISS index when those services become available.
    try:
        from backend.knowledge_graph.service import sync_document_graph
        sync_document_graph(store)
    except ImportError:
        pass
    try:
        from backend.semantic_search.service import rebuild_index
        rebuild_index(store)
    except ImportError:
        pass
    return inserted
