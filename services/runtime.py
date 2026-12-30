"""Runtime service registry.

Single place where the app's heavyweight services (document store, graph, vector index,
embedding model) are constructed once per Flask application instance.
"""
from pathlib import Path
from services.storage import DocumentStore


class RuntimeServices:
    def __init__(self):
        self.store: DocumentStore | None = None
        self.embedder = None
        self.vector_index = None
        self.graph = None
        self.seeded = False

    def init_store(self, app) -> DocumentStore:
        cfg = app.config
        self.store = DocumentStore(
            uri=cfg.get("MONGO_URI", ""),
            db_name=cfg.get("MONGO_DB_NAME", "scholarsphere"),
            timeout_ms=cfg.get("MONGO_TIMEOUT_MS", 1500),
            fallback_dir=cfg.get("MONGO_FALLBACK_DIR") or Path(cfg["DATA_DIR"]) / "mongo_fallback",
        )
        return self.store


services = RuntimeServices()
