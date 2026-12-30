"""Personal research library: collections, bookmarks, notes, history and bibliography."""
from utils.helpers import clean_text, new_id, utc_now_iso
from services.runtime import services


class LibraryError(Exception):
    pass


def list_collections(user_id: int) -> list[dict]:
    return services.store["collections"].find({"user_id": user_id}, sort=[("created_at", -1)])


def create_collection(user_id: int, name: str, description: str = "", topic: str = "") -> dict:
    name = (name or "").strip()
    if len(name) < 2 or len(name) > 100:
        raise LibraryError("Collection name must be 2-100 characters.")
    col = {
        "_id": new_id(), "user_id": user_id, "name": name,
        "description": clean_text(description, 500), "topic": clean_text(topic, 100),
        "created_at": utc_now_iso(),
    }
    services.store["collections"].insert_one(col)
    return col


def delete_collection(user_id: int, collection_id: str) -> bool:
    col = services.store["collections"].find_one({"_id": collection_id, "user_id": user_id})
    if not col:
        return False
    services.store["bookmarks"].delete_many({"user_id": user_id, "collection_id": collection_id})
    services.store["collections"].delete_one({"_id": collection_id})
    return True


def add_bookmark(user_id: int, doc_id: str, collection_id: str = "",
                 note: str = "", tags: str = "") -> dict:
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc:
        raise LibraryError("Document not found.")
    query = {"user_id": user_id, "document_id": doc_id, "collection_id": collection_id or ""}
    existing = services.store["bookmarks"].find_one(query)
    if existing:
        changes = {}
        if note:
            changes["note"] = clean_text(note, 2000)
        if tags:
            changes["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        if changes:
            services.store["bookmarks"].update_one({"_id": existing["_id"]}, {"$set": changes})
        return services.store["bookmarks"].find_one({"_id": existing["_id"]})
    entry = {
        "_id": new_id(), "user_id": user_id, "document_id": doc_id,
        "collection_id": collection_id or "",
        "note": clean_text(note, 2000),
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "created_at": utc_now_iso(),
    }
    services.store["bookmarks"].insert_one(entry)
    return entry


def list_bookmarks(user_id: int, collection_id: str | None = None) -> list[dict]:
    query = {"user_id": user_id}
    if collection_id:
        query["collection_id"] = collection_id
    entries = services.store["bookmarks"].find(query, sort=[("created_at", -1)])
    docs = {d["_id"]: d for d in services.store["documents"].all()}
    result = []
    for entry in entries:
        doc = docs.get(entry["document_id"])
        if doc:
            result.append({**entry, "document": doc})
    return result


def update_bookmark(user_id: int, bookmark_id: str, note: str, tags: str) -> dict | None:
    entry = services.store["bookmarks"].find_one({"_id": bookmark_id, "user_id": user_id})
    if not entry:
        return None
    services.store["bookmarks"].update_one({"_id": bookmark_id}, {"$set": {
        "note": clean_text(note, 2000),
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
    }})
    return services.store["bookmarks"].find_one({"_id": bookmark_id})


def remove_bookmark(user_id: int, bookmark_id: str) -> bool:
    return services.store["bookmarks"].delete_one({"_id": bookmark_id, "user_id": user_id})["deleted_count"] > 0


def _authors_string(authors: list[str], style: str) -> str:
    if not authors:
        return ""
    if style == "ieee":
        return ", ".join(authors) if len(authors) <= 3 else f"{authors[0]}, et al."
    if len(authors) == 1:
        return authors[0]
    if len(authors) == 2:
        return f"{authors[0]} & {authors[1]}"
    return f"{authors[0]}, et al."


def bibliography(user_id: int, collection_id: str | None = None, style: str = "apa") -> list[dict]:
    """Format ONLY real metadata stored for saved papers; never invent missing fields."""
    entries = list_bookmarks(user_id, collection_id)
    seen = set()
    out = []
    for entry in entries:
        doc = entry["document"]
        if doc["_id"] in seen:
            continue
        seen.add(doc["_id"])
        authors = _authors_string(doc.get("authors", []), style)
        year = f"({doc['year']})." if doc.get("year") else ""
        title = doc.get("title", "Untitled")
        inst = doc.get("institution", "")
        doi = doc.get("doi", "")
        if style == "ieee":
            parts = [p for p in [authors, f'"{title},"', year, inst + "," if inst else "", doi] if p]
            text = " ".join(parts).rstrip(" ,")
        else:
            parts = [p for p in [authors, year, title + ".", inst + "." if inst else "", doi] if p]
            text = " ".join(parts)
        out.append({"document_id": doc["_id"], "title": title, "citation": text,
                    "missing_fields": [f for f, v in [("authors", authors), ("year", year),
                                                      ("institution", inst), ("doi", doi)] if not v]})
    return out


def export_references(user_id: int, fmt: str = "json", style: str = "apa",
                      collection_id: str | None = None) -> str:
    import csv
    import io
    import json

    items = bibliography(user_id, collection_id, style)
    if fmt == "json":
        return json.dumps({"style": style, "references": items}, ensure_ascii=False, indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        fields = ["title", "citation", "document_id"]
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)
        return buf.getvalue()
    if fmt == "bib":
        blocks = []
        for item in items:
            doc = services.store["documents"].find_one({"_id": item["document_id"]})
            fields = [("title", doc.get("title", "")), ("author", " and ".join(doc.get("authors", []))),
                      ("year", doc.get("year")), ("publisher", doc.get("institution", "")),
                      ("doi", doc.get("doi", ""))]
            lines = [f"@misc{{{doc['_id'][:10]},\n  type = {{Text}}"] + [
                f"  {k} = {{{v}}}," for k, v in fields if v] + ["}"]
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)
    raise LibraryError("Unsupported export format.")
