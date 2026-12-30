"""Pytest fixtures: isolated temporary storage so tests never mutate project data."""
import pytest
from app import create_app
from config import Config
from services import runtime


@pytest.fixture(scope="session")
def app(tmp_path_factory):
    root = tmp_path_factory.mktemp("scholarsphere_test")
    Config.DATA_DIR = root / "data"
    Config.DATA_DIR.mkdir(exist_ok=True)
    Config.MONGO_FALLBACK_DIR = Config.DATA_DIR / "mongo_fallback"
    Config.GRAPH_FALLBACK_FILE = Config.DATA_DIR / "graph_local.json"
    Config.VECTOR_STORE_DIR = root / "vector_store"
    Config.VECTOR_STORE_DIR.mkdir(exist_ok=True)
    Config.UPLOAD_FOLDER = root / "uploads"
    Config.UPLOAD_FOLDER.mkdir(exist_ok=True)
    Config.SQLALCHEMY_DATABASE_URI = f"sqlite:///{(Config.DATA_DIR / 'test.db').as_posix()}"
    Config.EMBEDDING_BACKEND = "hashed"
    Config.RATELIMIT_ENABLED = False
    Config.SEED_SAMPLE_DATA = True
    runtime.services.store = None
    runtime.services.embedder = None
    runtime.services.vector_index = None
    runtime.services.graph = None
    runtime.services.seeded = False

    application = create_app()
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False)
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin_client(app):
    c = app.test_client()
    c.post("/auth/login", data={"email": "admin@scholarsphere.local", "password": "Admin@12345"})
    return c


@pytest.fixture
def user_client(app):
    c = app.test_client()
    c.post("/auth/register", data={
        "full_name": "Test Researcher", "email": "researcher@test.edu",
        "password": "Researcher#2026", "confirm": "Researcher#2026",
        "institution": "Test University", "department": "Computer Science",
        "role": "researcher",
    })
    c.post("/auth/login", data={"email": "researcher@test.edu", "password": "Researcher#2026"})
    return c


def make_pdf(text: str) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text[:1800], fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data
