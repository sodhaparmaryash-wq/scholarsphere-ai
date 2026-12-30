"""Small reusable helpers for validation, serialization and safe filenames."""
from datetime import datetime, timezone
import re
import uuid
from werkzeug.utils import secure_filename

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", re.IGNORECASE)
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex


def valid_email(value: str) -> bool:
    return bool(value and EMAIL_RE.match(value.strip()))


def safe_upload_name(filename: str) -> str:
    cleaned = secure_filename(filename or "document.pdf")
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return f"{new_id()[:12]}_{cleaned}"


def clean_text(value: str, max_len: int = 20000) -> str:
    return re.sub(r"[ \t]+", " ", (value or "").replace("\r", "")).strip()[:max_len]


def extract_doi(text: str) -> str:
    match = DOI_RE.search(text or "")
    return match.group(0).rstrip(".,;)") if match else ""


def extract_orcid(text: str) -> str:
    match = ORCID_RE.search(text or "")
    return match.group(0) if match else ""


def extract_year(text: str) -> int | None:
    current_year = datetime.utcnow().year
    years = [int(y) for y in YEAR_RE.findall(text or "") if int(y) <= current_year + 1]
    return max(years) if years else None


def paginate(items: list, page: int = 1, per_page: int = 20) -> dict:
    page = max(1, int(page or 1))
    per_page = max(1, min(100, int(per_page or 20)))
    start = (page - 1) * per_page
    chunk = items[start:start + per_page]
    return {
        "rows": chunk,
        "page": page,
        "per_page": per_page,
        "total": len(items),
        "pages": max(1, (len(items) + per_page - 1) // per_page),
    }
