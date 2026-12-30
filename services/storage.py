"""Document storage abstraction.

Uses MongoDB (pymongo) when MONGO_URI is configured and reachable. Otherwise uses a
persistent, JSON-file-backed collection API with the same query semantics so the whole
platform runs locally without installing a database server.

Collections used across the app:
  documents       - academic publications and Dublin Core metadata
  document_chunks - chunked full text with page numbers (used by FAISS/RAG)
  collections     - personal research collections
  bookmarks       - saved papers, notes, tags
  search_history  - saved/executed search queries
  workflows       - agentic research workflow state
  graph_nodes     - knowledge graph nodes (fallback mode)
  graph_edges     - knowledge graph relationships (fallback mode)
"""
import copy
import fnmatch
import json
import re
import threading
from pathlib import Path
from typing import Any

from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from utils.helpers import new_id, utc_now_iso


def _get_path(doc: dict, dotted: str) -> Any:
    cur: Any = doc
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _match_condition(value: Any, condition: Any) -> bool:
    if not isinstance(condition, dict):
        return value == condition or (isinstance(value, list) and condition in value)
    for op, operand in condition.items():
        if op == "$in":
            candidates = operand if isinstance(operand, (list, tuple, set)) else [operand]
            if isinstance(value, list):
                if not any(c in candidates for c in value):
                    return False
            elif value not in candidates:
                return False
        elif op == "$nin":
            candidates = operand if isinstance(operand, (list, tuple, set)) else [operand]
            if value in candidates:
                return False
        elif op == "$ne":
            if value == operand:
                return False
        elif op == "$eq":
            if value != operand:
                return False
        elif op == "$gt":
            if value is None or not (value > operand):
                return False
        elif op == "$gte":
            if value is None or not (value >= operand):
                return False
        elif op == "$lt":
            if value is None or not (value < operand):
                return False
        elif op == "$lte":
            if value is None or not (value <= operand):
                return False
        elif op == "$exists":
            exists = value is not None
            if exists != bool(operand):
                return False
        elif op == "$regex":
            pattern = operand
            flags = re.IGNORECASE if condition.get("$options", "i") else 0
            text = " ".join(map(str, value)) if isinstance(value, list) else str(value or "")
            try:
                if not re.search(pattern, text, flags):
                    return False
            except re.error:
                if not fnmatch.fnmatch(text.lower(), str(pattern).lower()):
                    return False
        elif op == "$options":
            continue
        else:
            return False
    return True


def matches(doc: dict, query: dict | None) -> bool:
    """Evaluate the supported MongoDB-style query subset against a dict."""
    if not query:
        return True
    for key, condition in query.items():
        if key == "$or":
            if not any(matches(doc, sub) for sub in condition):
                return False
        elif key == "$and":
            if not all(matches(doc, sub) for sub in condition):
                return False
        elif key == "$nor":
            if any(matches(doc, sub) for sub in condition):
                return False
        else:
            if not _match_condition(_get_path(doc, key), condition):
                return False
    return True


def _sort_docs(docs: list[dict], sort: Any) -> list[dict]:
    if not sort:
        return docs
    specs = [sort] if isinstance(sort, tuple) else list(sort)
    result = list(docs)
    for field, direction in reversed(specs):
        def sort_key(d):
            val = _get_path(d, field)
            numeric = isinstance(val, (int, float))
            return (val is None, not numeric, val if numeric else str(val or ""))
        result.sort(key=sort_key, reverse=(direction == -1 or direction == DESCENDING))
    return result


class LocalCollection:
    """Thread-safe JSON-file collection emulating the subset of PyMongo we use."""

    def __init__(self, path: Path, name: str):
        self.path = path
        self.name = name
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._docs: list[dict] = self._load()

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._docs, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def insert_one(self, document: dict) -> dict:
        with self._lock:
            doc = copy.deepcopy(document)
            doc.setdefault("_id", new_id())
            doc.setdefault("created_at", utc_now_iso())
            self._docs.append(doc)
            self._save()
            return {"inserted_id": doc["_id"]}

    def insert_many(self, documents: list[dict]) -> dict:
        with self._lock:
            ids = []
            for document in documents:
                doc = copy.deepcopy(document)
                doc.setdefault("_id", new_id())
                doc.setdefault("created_at", utc_now_iso())
                self._docs.append(doc)
                ids.append(doc["_id"])
            self._save()
            return {"inserted_ids": ids}

    def find(self, query: dict | None = None, sort: Any = None, skip: int = 0, limit: int = 0) -> list[dict]:
        with self._lock:
            docs = [copy.deepcopy(d) for d in self._docs if matches(d, query)]
        docs = _sort_docs(docs, sort)
        if skip:
            docs = docs[skip:]
        if limit:
            docs = docs[:limit]
        return docs

    def all(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._docs)

    def find_one(self, query: dict | None = None, sort: Any = None) -> dict | None:
        docs = self.find(query, sort=sort, limit=1)
        return docs[0] if docs else None

    def count_documents(self, query: dict | None = None) -> int:
        with self._lock:
            return sum(1 for d in self._docs if matches(d, query))

    def update_one(self, query: dict, update: dict, upsert: bool = False) -> dict:
        with self._lock:
            for doc in self._docs:
                if matches(doc, query):
                    self._apply_update(doc, update)
                    self._save()
                    return {"matched_count": 1, "modified_count": 1}
            if upsert:
                doc = copy.deepcopy({k: v for k, v in query.items() if not str(k).startswith("$")})
                doc.setdefault("_id", new_id())
                doc.setdefault("created_at", utc_now_iso())
                self._apply_update(doc, update)
                self._docs.append(doc)
                self._save()
                return {"matched_count": 0, "modified_count": 0, "upserted_id": doc["_id"]}
            return {"matched_count": 0, "modified_count": 0}

    def update_many(self, query: dict, update: dict) -> dict:
        with self._lock:
            count = 0
            for doc in self._docs:
                if matches(doc, query):
                    self._apply_update(doc, update)
                    count += 1
            if count:
                self._save()
            return {"matched_count": count, "modified_count": count}

    @staticmethod
    def _apply_update(doc: dict, update: dict) -> None:
        for op, fields in update.items():
            if op == "$set":
                for key, value in fields.items():
                    parts = key.split(".")
                    cur = doc
                    for part in parts[:-1]:
                        cur = cur.setdefault(part, {})
                    cur[parts[-1]] = copy.deepcopy(value)
            elif op == "$unset":
                for key in fields:
                    doc.pop(key, None)
            elif op == "$inc":
                for key, delta in fields.items():
                    doc[key] = (doc.get(key) or 0) + delta
            elif op == "$push":
                for key, value in fields.items():
                    doc.setdefault(key, []).append(copy.deepcopy(value))
            elif op == "$pull":
                for key, value in fields.items():
                    if key in doc and isinstance(doc[key], list):
                        doc[key] = [item for item in doc[key] if item != value]
            else:
                raise ValueError(f"Unsupported update operator: {op}")

    def delete_one(self, query: dict) -> dict:
        with self._lock:
            for i, doc in enumerate(self._docs):
                if matches(doc, query):
                    self._docs.pop(i)
                    self._save()
                    return {"deleted_count": 1}
            return {"deleted_count": 0}

    def delete_many(self, query: dict) -> dict:
        with self._lock:
            before = len(self._docs)
            self._docs = [d for d in self._docs if not matches(d, query)]
            deleted = before - len(self._docs)
            if deleted:
                self._save()
            return {"deleted_count": deleted}

    def create_index(self, keys: Any, **kwargs: Any) -> str:
        return "local_index"


class MongoCollection:
    """Thin wrapper ensuring string _id and consistent helper methods."""

    def __init__(self, collection):
        self.collection = collection
        self.name = collection.name

    def all(self) -> list[dict]:
        return list(self.collection.find({}))

    def find(self, query: dict | None = None, sort: Any = None, skip: int = 0, limit: int = 0) -> list[dict]:
        cursor = self.collection.find(query or {})
        if sort:
            specs = [sort] if isinstance(sort, tuple) else list(sort)
            cursor = cursor.sort([(f, ASCENDING if d == 1 else DESCENDING) for f, d in specs])
        if skip:
            cursor = cursor.skip(skip)
        if limit:
            cursor = cursor.limit(limit)
        return list(cursor)

    def find_one(self, query: dict | None = None, sort: Any = None):
        return self.collection.find_one(query or {}, sort=sort)

    def insert_one(self, document: dict) -> dict:
        doc = dict(document)
        doc.setdefault("_id", new_id())
        doc.setdefault("created_at", utc_now_iso())
        result = self.collection.insert_one(doc)
        return {"inserted_id": result.inserted_id}

    def insert_many(self, documents: list[dict]) -> dict:
        docs = []
        for document in documents:
            doc = dict(document)
            doc.setdefault("_id", new_id())
            doc.setdefault("created_at", utc_now_iso())
            docs.append(doc)
        result = self.collection.insert_many(docs)
        return {"inserted_ids": result.inserted_ids}

    def count_documents(self, query: dict | None = None) -> int:
        return self.collection.count_documents(query or {})

    def update_one(self, query: dict, update: dict, upsert: bool = False) -> dict:
        result = self.collection.update_one(query, update, upsert=upsert)
        return {
            "matched_count": result.matched_count,
            "modified_count": result.modified_count,
            "upserted_id": result.upserted_id,
        }

    def update_many(self, query: dict, update: dict) -> dict:
        result = self.collection.update_many(query, update)
        return {"matched_count": result.matched_count, "modified_count": result.modified_count}

    def delete_one(self, query: dict) -> dict:
        return {"deleted_count": self.collection.delete_one(query).deleted_count}

    def delete_many(self, query: dict) -> dict:
        return {"deleted_count": self.collection.delete_many(query).deleted_count}

    def create_index(self, keys: Any, **kwargs: Any) -> str:
        return self.collection.create_index(keys, **kwargs)


class DocumentStore:
    """Factory/registry for all document collections."""

    COLLECTIONS = (
        "documents", "document_chunks", "collections", "bookmarks",
        "search_history", "workflows", "graph_nodes", "graph_edges", "activity",
    )

    def __init__(self, uri: str = "", db_name: str = "scholarsphere", timeout_ms: int = 1500,
                 fallback_dir: Path | None = None, client=None):
        self.mode = "local_json"
        self.connection_error = ""
        self.client = None
        self._collections: dict[str, LocalCollection | MongoCollection] = {}

        if client is not None:
            self._init_mongo(client, db_name)
        elif uri:
            try:
                test_client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms)
                test_client.admin.command("ping")
                self._init_mongo(test_client, db_name)
            except PyMongoError as exc:
                self.connection_error = str(exc)[:300]

        if self.mode != "mongodb":
            base = Path(fallback_dir) if fallback_dir else Path("data") / "mongo_fallback"
            base.mkdir(parents=True, exist_ok=True)
            for name in self.COLLECTIONS:
                self._collections[name] = LocalCollection(base / f"{name}.json", name)

    def _init_mongo(self, client, db_name: str) -> None:
        self.client = client
        self.mode = "mongodb"
        database = client[db_name]
        for name in self.COLLECTIONS:
            self._collections[name] = MongoCollection(database[name])
        # Indexes for common filters
        self._collections["documents"].create_index([("title", 1)])
        self._collections["documents"].create_index([("year", -1)])
        self._collections["documents"].create_index([("subjects", 1)])
        self._collections["documents"].create_index([("doi", 1)])
        self._collections["document_chunks"].create_index([("document_id", 1)])

    def __getitem__(self, name: str) -> LocalCollection | MongoCollection:
        if name not in self._collections:
            raise KeyError(f"Unknown collection: {name}")
        return self._collections[name]

    def get(self, name: str):
        return self._collections.get(name)

    def status(self) -> dict:
        return {
            "backend": self.mode,
            "database": "MongoDB" if self.mode == "mongodb" else "Local JSON (offline fallback)",
            "connected": self.mode == "mongodb",
            "error": self.connection_error,
        }
