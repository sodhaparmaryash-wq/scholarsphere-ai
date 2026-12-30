"""Environment-driven configuration for ScholarSphere AI.

No secrets are hardcoded here. Copy .env.example to .env and adjust values.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-in-production")
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = _bool(os.getenv("FLASK_DEBUG"), False)

    # SQLAlchemy is used for authentication, roles and password resets.
    DATA_DIR = BASE_DIR / "data"
    DATA_DIR.mkdir(exist_ok=True)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(DATA_DIR / 'scholarsphere.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Document/metadata store: MongoDB when reachable, otherwise persistent local JSON.
    MONGO_URI = os.getenv("MONGO_URI", "")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "scholarsphere")
    MONGO_FALLBACK_DIR = BASE_DIR / "data" / "mongo_fallback"
    MONGO_TIMEOUT_MS = int(os.getenv("MONGO_TIMEOUT_MS", "1500"))

    # Neo4j knowledge graph: Neo4j when reachable, otherwise local graph store.
    NEO4J_URI = os.getenv("NEO4J_URI", "")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
    NEO4J_TIMEOUT_MS = int(os.getenv("NEO4J_TIMEOUT_MS", "1500"))
    GRAPH_FALLBACK_FILE = BASE_DIR / "data" / "graph_local.json"

    # Vector search
    VECTOR_STORE_DIR = BASE_DIR / "vector_store"
    EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "auto")  # auto|sentence_transformers|hashed
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "384"))
    EMBEDDING_LOCAL_ONLY = _bool(os.getenv("EMBEDDING_LOCAL_ONLY"), True)

    # Configurable OpenAI-compatible LLM provider (optional)
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "45"))

    # Flask-Mail (optional: without SMTP, reset links are shown locally, never emailed)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = _bool(os.getenv("MAIL_USE_TLS"), True)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "noreply@scholarsphere.local")
    APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:5000")

    # Uploads and security
    UPLOAD_FOLDER = BASE_DIR / "uploads"
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf"}
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_ENABLED = _bool(os.getenv("RATELIMIT_ENABLED"), True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_ENABLED = False  # REST API + JSON forms; auth routes validate inputs explicitly
    SEED_SAMPLE_DATA = _bool(os.getenv("SEED_SAMPLE_DATA"), True)
