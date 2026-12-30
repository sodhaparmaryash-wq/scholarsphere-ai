"""Academic repository business logic: upload, extraction, metadata, versions, access."""
from pathlib import Path
from flask import current_app
from werkzeug.utils import secure_filename

from config import BASE_DIR
from backend.document_processing.chunker import chunk_pages
from backend.document_processing.metadata import extract_metadata
from backend.document_processing.pdf import PDFProcessingError
from models.extensions import logger
from models.user import ActivityLog, ROLE_ADMIN, ROLE_GUEST
from services.runtime import services
from utils.helpers import clean_text, new_id, utc_now_iso, safe_upload_name

EDITABLE_FIELDS = (
    "title", "authors", "abstract", "keywords", "subjects", "institution",
    "department", "year", "doi", "orcid", "access", "allowed_users",
)


class RepositoryError(Exception):
    pass


def _sync_derived_services():
    """Rebuild FAISS and graph after metadata or document changes when available."""
    try:
        from backend.semantic_search.service import rebuild_index
        rebuild_index(services.store)
    except ImportError:
        pass
    try:
        from backend.knowledge_graph.service import sync_document_graph
        sync_document_graph(services.store)
    except ImportError:
        pass


def build_dublin_core(doc: dict) -> dict:
    return {
        "dc:title": doc.get("title", ""),
        "dc:creator": list(doc.get("authors", [])),
        "dc:subject": list(doc.get("subjects", [])) + list(doc.get("keywords", [])),
        "dc:description": doc.get("abstract", ""),
        "dc:date": str(doc.get("year") or ""),
        "dc:publisher": doc.get("institution", ""),
        "dc:type": "Text",
        "dc:format": "application/pdf",
        "dc:language": "en",
        "dc:identifier": doc.get("doi") or doc["_id"],
        "dc:rights": doc.get("access", "public"),
    }


def resolve_file_path(doc: dict) -> Path:
    """Resolve a stored relative path safely inside BASE_DIR."""
    raw = Path(str(doc.get("file_path", "")))
    full = (BASE_DIR / raw).resolve()
    if not str(full).startswith(str(BASE_DIR.resolve())):
        raise RepositoryError("Invalid document path.")
    return full


def can_access(doc: dict, user=None) -> bool:
    if doc.get("access") == "public":
        return True
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.role == ROLE_ADMIN or str(doc.get("uploader_id")) == str(user.id):
        return True
    return str(user.id) in [str(u) for u in doc.get("allowed_users", [])]


def validate_pdf_upload(file_storage) -> tuple[str, Path]:
    filename = secure_filename(file_storage.filename or "")
    if not filename.lower().endswith(".pdf"):
        raise RepositoryError("Only PDF documents are accepted.")
    safe_name = safe_upload_name(filename)
    dest_dir = BASE_DIR / "uploads" / "papers"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / safe_name
    file_storage.save(str(dest))
    if dest.stat().st_size == 0:
        dest.unlink(missing_ok=True)
        raise RepositoryError("Uploaded file is empty.")
    with dest.open("rb") as fh:
        header = fh.read(5)
    if header != b"%PDF-":
        dest.unlink(missing_ok=True)
        raise RepositoryError("File is not a valid PDF (missing PDF header).")
    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 25 * 1024 * 1024)
    if dest.stat().st_size > max_bytes:
        dest.unlink(missing_ok=True)
        raise RepositoryError("File exceeds the configured upload size limit.")
    return safe_name, dest


def upload_document(file_storage, user, overrides: dict | None = None,
                    access: str = "public") -> dict:
    if user.role == ROLE_GUEST:
        raise RepositoryError("Guest accounts cannot upload documents.")
    safe_name, dest = validate_pdf_upload(file_storage)
    try:
        extracted = extract_metadata(dest, safe_name)
    except PDFProcessingError as exc:
        dest.unlink(missing_ok=True)
        raise RepositoryError(str(exc)) from exc

    doc_id = new_id()
    doc = {
        "_id": doc_id,
        "key": f"upload-{doc_id[:10]}",
        "title": clean_text(extracted["title"], 300),
        "authors": extracted["authors"],
        "abstract": extracted["abstract"],
        "keywords": extracted["keywords"],
        "subjects": extracted["subjects"],
        "institution": (getattr(user, "institution", "") or ""),
        "department": (getattr(user, "department", "") or ""),
        "year": extracted["year"],
        "doi": extracted["doi"],
        "orcid": extracted["orcid"] or (getattr(user, "orcid", "") or ""),
        "file_path": str(dest.relative_to(BASE_DIR)).replace("\\", "/"),
        "filename": safe_name,
        "original_filename": secure_filename(file_storage.filename or "document.pdf"),
        "file_size": dest.stat().st_size,
        "page_count": extracted["page_count"],
        "access": access if access in {"public", "restricted"} else "public",
        "allowed_users": [],
        "uploader_id": user.id,
        "uploaded_by": user.full_name,
        "version": 1,
        "version_chain": [],
        "superseded_by": None,
        "is_sample": False,
        "extraction_status": "success",
        "views": 0,
        "downloads": 0,
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
    }
    for key, value in (overrides or {}).items():
        if key in EDITABLE_FIELDS and value not in (None, ""):
            doc[key] = _coerce_field(key, value)
    doc["dc"] = build_dublin_core(doc)
    services.store["documents"].insert_one(doc)
    chunks = chunk_pages(extracted["pages"], doc_id)
    if chunks:
        services.store["document_chunks"].insert_many(chunks)
    ActivityLog.record("document_uploaded", doc["title"][:200], user.id)
    logger.info("Uploaded document %s (%d chunks)", doc_id, len(chunks))
    _sync_derived_services()
    return doc


def _coerce_field(key: str, value):
    if key in {"authors", "keywords", "subjects", "allowed_users"}:
        if isinstance(value, str):
            return [v.strip() for v in value.replace(";", ",").split(",") if v.strip()]
        return [str(v).strip() for v in value if str(v).strip()]
    if key == "year":
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    return clean_text(str(value), 2500 if key == "abstract" else 300)


def update_metadata(doc_id: str, updates: dict, user) -> dict | None:
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc:
        return None
    if user.role != ROLE_ADMIN and str(doc.get("uploader_id")) != str(user.id):
        raise RepositoryError("You are not permitted to edit this record.")
    changes = {k: _coerce_field(k, v) for k, v in updates.items() if k in EDITABLE_FIELDS}
    if not changes:
        return doc
    changes["updated_at"] = utc_now_iso()
    services.store["documents"].update_one({"_id": doc_id}, {"$set": changes})
    updated = services.store["documents"].find_one({"_id": doc_id})
    updated["dc"] = build_dublin_core(updated)
    services.store["documents"].update_one({"_id": doc_id}, {"$set": {"dc": updated["dc"]}})
    ActivityLog.record("metadata_updated", doc_id, user.id)
    _sync_derived_services()
    return updated


def create_new_version(doc_id: str, file_storage, user) -> dict:
    parent = services.store["documents"].find_one({"_id": doc_id})
    if not parent:
        raise RepositoryError("Document not found.")
    if user.role != ROLE_ADMIN and str(parent.get("uploader_id")) != str(user.id):
        raise RepositoryError("You are not permitted to create a new version.")
    new_doc = upload_document(file_storage, user, overrides={
        "title": parent["title"],
        "authors": parent["authors"],
        "abstract": parent["abstract"],
        "keywords": parent["keywords"],
        "subjects": parent["subjects"],
        "institution": parent.get("institution", ""),
        "department": parent.get("department", ""),
        "year": parent.get("year"),
        "doi": parent.get("doi", ""),
    }, access=parent.get("access", "public"))
    services.store["documents"].update_one({"_id": new_doc["_id"]}, {"$set": {
        "version": int(parent.get("version", 1)) + 1,
        "version_chain": list(parent.get("version_chain", [])) + [parent["_id"]],
    }})
    services.store["documents"].update_one({"_id": doc_id}, {"$set": {
        "superseded_by": new_doc["_id"], "is_current_version": False,
    }})
    return services.store["documents"].find_one({"_id": new_doc["_id"]})


def delete_document(doc_id: str, user) -> bool:
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc:
        return False
    if user.role != ROLE_ADMIN and str(doc.get("uploader_id")) != str(user.id):
        raise RepositoryError("You are not permitted to delete this document.")
    services.store["document_chunks"].delete_many({"document_id": doc_id})
    services.store["documents"].delete_one({"_id": doc_id})
    if not doc.get("is_sample") and doc.get("file_path"):
        try:
            path = resolve_file_path(doc)
            if path.is_file():
                path.unlink(missing_ok=True)
        except RepositoryError:
            pass
    ActivityLog.record("document_deleted", doc_id, user.id)
    _sync_derived_services()
    return True


def query_documents(filters: dict, user=None, sort_by: str = "newest") -> list[dict]:
    query = {}
    text = (filters.get("q") or "").strip()
    if text:
        rx = {"$regex": text.replace(" ", ".*"), "$options": "i"}
        query["$or"] = [
            {"title": rx}, {"abstract": rx}, {"authors": rx},
            {"keywords": rx}, {"subjects": rx}, {"institution": rx},
        ]
    for field in ("author", "institution", "subject", "year", "access"):
        value = filters.get(field)
        if value not in (None, "", "all"):
            if field == "author":
                query["authors"] = {"$in": [value]}
            elif field == "subject":
                query["subjects"] = {"$in": [value]}
            elif field == "year":
                try:
                    query["year"] = int(value)
                except ValueError:
                    pass
            else:
                query[field] = value
    sort_map = {
        "newest": [("created_at", -1)],
        "oldest": [("created_at", 1)],
        "year_desc": [("year", -1)],
        "year_asc": [("year", 1)],
        "title": [("title", 1)],
    }
    docs = services.store["documents"].find(query, sort=sort_map.get(sort_by, [("created_at", -1)]))
    return [d for d in docs if can_access(d, user)]


def get_document(doc_id: str, user=None, count_view: bool = True) -> dict | None:
    doc = services.store["documents"].find_one({"_id": doc_id})
    if doc and count_view:
        services.store["documents"].update_one({"_id": doc_id}, {"$inc": {"views": 1}})
        doc["views"] = int(doc.get("views", 0)) + 1
    return doc


def filter_options() -> dict:
    docs = services.store["documents"].all()
    return {
        "authors": sorted({a for d in docs for a in d.get("authors", [])}),
        "institutions": sorted({d["institution"] for d in docs if d.get("institution")}),
        "subjects": sorted({s for d in docs for s in d.get("subjects", [])}),
        "years": sorted({d["year"] for d in docs if d.get("year")}, reverse=True),
    }
