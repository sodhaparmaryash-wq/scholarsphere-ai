# ScholarSphere AI

A modular, AI-powered academic research and discovery platform built with Flask. It combines a PDF repository, semantic search (FAISS), source-grounded RAG, a scholarly knowledge graph, approval-gated multi-agent workflows, analytics, OAI-PMH interoperability, personal libraries, role-based auth, and a REST API.

## Quick start

```powershell
cd E:\2026\Project\scholarsphere-ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # optional; defaults work offline
python run.py
```

Open `http://127.0.0.1:5000`.

Default administrator: **admin@scholarsphere.local** / **Admin@12345** (override with `ADMIN_EMAIL` and `ADMIN_PASSWORD` before first run). The first launch seeds **19 clearly labelled synthetic sample papers**, generated PDFs, indexed chunks, a local knowledge graph, and a FAISS index — no fake DOIs or ORCIDs are invented, and no external network calls are required.

Run the test suite:

```powershell
python -m pytest
```

## Features

| Module | What it does |
|---|---|
| Auth | Registration, scrypt password hashing, Flask-Login, 4 roles (`administrator`, `researcher`, `student`, `guest`), one-time password reset tokens (local link when SMTP is unset) |
| Repository | PDF upload with header validation, PyMuPDF text + page extraction, heuristic metadata/keyword/subject inference, Dublin Core, preview/download, metadata correction, versions, deletion, access control |
| Semantic Search | Sentence-Transformers embeddings when the model is available, otherwise deterministic offline hashed embeddings; FAISS `IndexFlatIP` cosine search, hybrid/semantic/keyword modes, related papers, suggestions, saved history |
| AI Assistant (RAG) | Grounded answers with document title + PDF page citations, structured summaries, paper comparison, concept explanation, topic suggestions, calibrated abstention; optional OpenAI-compatible LLM via `LLM_API_KEY` |
| Knowledge Graph | Author, institution, subject, keyword, and document nodes; Neo4j when configured, otherwise persistent local graph; author search, similar researchers, topic publications, collaborations, live Cytoscape visualization |
| Agentic Workspace | 5 specialized agents (Planner, Search, Analysis, Summarizer, Report) orchestrated with an explicit human approval gate before report generation |
| Analytics | Live DB-backed Chart.js dashboards (year, subject, keywords, authors, institution trends, access breakdown, collaboration network) |
| Interoperability | Dublin Core mapping, JSON/CSV import with validation and duplicate DOI/title detection, JSON/CSV export, OAI-PMH 2.0 provider (`/interoperability/oai`) and live HTTP harvesting client |
| Personal Library | Collections, bookmarks, reading notes, tags, saved search history, APA/IEEE citations and BibTeX/JSON/CSV export that flags missing metadata instead of inventing it |
| Admin Console | User/role management, activation, activity audit log, live integration status |
| REST API | Flask-RESTful `/api/v1` with stateless bearer tokens; interactive docs at `/api/docs` |

## Configuration (`.env.example`)

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev-only | Signing key; set a strong random value in production |
| `MONGO_URI`, `MONGO_DB_NAME` | empty | Use MongoDB when reachable; otherwise persistent JSON collections in `data/mongo_fallback/` |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | empty | Use Neo4j when reachable; otherwise `data/graph_local.json` |
| `EMBEDDING_BACKEND` | `auto` | `auto`, `sentence_transformers`, or `hashed`; `EMBEDDING_LOCAL_ONLY=true` by default |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Used only if the model is cached or downloadable |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | empty | Optional OpenAI-compatible provider; without a key RAG uses grounded extractive mode |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD` | empty | Optional SMTP; without it reset links are displayed locally |
| `RATELIMIT_ENABLED`, `SEED_SAMPLE_DATA`, `MAX_UPLOAD_MB` | `true`, `true`, `25` | Runtime controls |

## Layout

```
app.py                 Flask app factory, startup index/graph consistency
config.py              Environment-driven configuration
models/                SQLAlchemy User, PasswordResetToken, ActivityLog, extensions
services/              DocumentStore (+ local JSON fallback), runtime registry, sample seeder
backend/               Feature modules (auth, main, repository, document_processing,
                       embeddings, semantic_search, rag, knowledge_graph, agents,
                       analytics, interoperability, library, admin)
api/                   Flask-RESTful v1 resources and bearer-token auth
frontend/              Jinja templates and static CSS/JS
uploads/samples/       Generated synthetic sample PDFs
vector_store/          faiss.index + metadata.json
data/                  SQLite DB + persistent local fallbacks
tests/                 Pytest suite with isolated temporary storage
```

All generated artifacts (DB, local JSON collections, graph file, FAISS index, uploaded PDFs) are ignored by `.gitignore`.
