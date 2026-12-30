"""Flask-RESTful v1 API resources for ScholarSphere AI."""
from flask import abort, g, request, send_file
from flask_restful import Resource

from api.auth import api_login_required, api_roles_required, issue_api_token
from backend.agents.orchestrator import WorkflowError, WorkflowOrchestrator
from backend.analytics import service as analytics
from backend.interoperability import service as interop
from backend.library import service as library
from backend.rag import service as rag
from backend.repository import service as repo
from backend.semantic_search import service as search_service
from models.extensions import limiter
from models.user import ROLE_ADMIN, ROLE_RESEARCHER, ROLE_STUDENT, User
from services.runtime import services
from utils.helpers import paginate

WORKFLOWS = WorkflowOrchestrator()


def _user():
    return getattr(g, "current_api_user", None)


def _json():
    return request.get_json(silent=True) or {}


def _doc_or_404(doc_id: str):
    doc = repo.get_document(doc_id, _user(), count_view=False)
    if not doc:
        abort(404, description="Document not found or access denied.")
    return doc


def _can_edit(doc, user):
    return user and (user.role == ROLE_ADMIN or doc.get("uploader_id") == user.id)


class StatusResource(Resource):
    def get(self):
        from backend.semantic_search.service import _get_embedder, _get_index
        from config import Config

        return {
            "service": "ScholarSphere AI API v1",
            "status": "ok",
            "document_store": services.store.status(),
            "documents": len(services.store["documents"].all()),
            "chunks": len(services.store["document_chunks"].all()),
            "faiss_vectors": _get_index(Config.EMBEDDING_DIM).status()["vectors"],
            "embeddings": _get_embedder().status(),
            "llm": rag.llm_status(),
        }


class TokenResource(Resource):
    @limiter.limit("20 per minute")
    def post(self):
        data = _json()
        user = User.query.filter_by(email=str(data.get("email", "")).lower().strip()).first()
        if not user or not user.is_active or not user.check_password(str(data.get("password", ""))):
            abort(401, description="Invalid credentials.")
        return {"access_token": issue_api_token(user), "token_type": "Bearer",
                "expires_in": 86400, "user": user.to_dict()}


class DocumentListResource(Resource):
    def get(self):
        filters = {}
        for key in ("q", "subject", "institution", "access", "year", "author", "keyword"):
            val = request.args.get(key, "").strip()
            if val:
                filters[key] = val
        docs = repo.query_documents(filters, _user(), request.args.get("sort", "newest"))
        page = paginate(docs, int(request.args.get("page", 1)), int(request.args.get("per_page", 20)))
        return {"page": page["page"], "per_page": page["per_page"], "total": page["total"],
                "total_pages": page["pages"], "documents": page["rows"]}

    @api_roles_required(ROLE_RESEARCHER)
    @limiter.limit("30 per minute")
    def post(self):
        if request.files.get("pdf"):
            doc = repo.upload_document(request.files["pdf"], _user(),
                                       access=request.form.get("access", "public"))
            return doc, 201
        data = _json()
        records = data.get("records") or [data]
        result = interop.import_records(records, _user(), source="api")
        return result, 201 if result["inserted"] else 200


class DocumentResource(Resource):
    def get(self, doc_id):
        doc = _doc_or_404(doc_id)
        chunks = services.store["document_chunks"].find({"document_id": doc_id},
                                                        sort=[("page", 1), ("chunk_index", 1)])
        return {"document": doc, "chunks": chunks}

    @api_roles_required(ROLE_RESEARCHER)
    def patch(self, doc_id):
        doc = _doc_or_404(doc_id)
        if not _can_edit(doc, _user()):
            abort(403, description="Only the uploader or an administrator can edit metadata.")
        try:
            updated = repo.update_metadata(doc_id, _json(), _user())
        except repo.RepositoryError as exc:
            abort(400, description=str(exc))
        return updated

    @api_roles_required(ROLE_RESEARCHER)
    def delete(self, doc_id):
        doc = _doc_or_404(doc_id)
        if not _can_edit(doc, _user()):
            abort(403, description="Only the uploader or an administrator can delete documents.")
        repo.delete_document(doc_id, _user())
        return {"deleted": doc_id}


class DocumentDownloadResource(Resource):
    def get(self, doc_id):
        doc = _doc_or_404(doc_id)
        path = repo.resolve_file_path(doc)
        if not path or not path.is_file():
            abort(404, description="No PDF file is stored for this record.")
        return send_file(path, mimetype="application/pdf", as_attachment=True,
                         download_name=doc.get("original_filename") or doc.get("filename") or f"{doc_id}.pdf")


class SearchResource(Resource):
    @limiter.limit("60 per minute")
    def post(self):
        data = _json()
        query = str(data.get("query", "")).strip()
        if len(query) < 2:
            abort(400, description="Query must be at least 2 characters.")
        return search_service.search(
            query, int(data.get("top_k", 10)), data.get("filters") or {},
            data.get("mode", "hybrid"), _user(),
        )

    @limiter.limit("60 per minute")
    def get(self):
        query = request.args.get("q", "").strip()
        if len(query) < 2:
            abort(400, description="Query parameter 'q' is required.")
        return search_service.search(
            query, int(request.args.get("top_k", 10)), {},
            request.args.get("mode", "hybrid"), _user(),
        )


class AskResource(Resource):
    @limiter.limit("30 per minute")
    def post(self):
        data = _json()
        question = str(data.get("question", "")).strip()
        if len(question) < 5:
            abort(400, description="Question must be at least 5 characters.")
        return rag.answer_question(question, data.get("doc_ids"), int(data.get("top_k", 6)), _user())


class SummaryResource(Resource):
    @limiter.limit("20 per minute")
    def post(self):
        data = _json()
        doc_ids = data.get("doc_ids") or []
        if not doc_ids:
            abort(400, description="doc_ids list is required.")
        return rag.summarize_documents(doc_ids[:10], _user())


class GraphResource(Resource):
    def get(self):
        from backend.knowledge_graph.service import get_graph_service

        graph = get_graph_service().get_graph()
        limit = min(300, int(request.args.get("limit", 120)))
        return {"node_count": len(graph["nodes"]), "edge_count": len(graph["edges"]),
                "nodes": graph["nodes"][:limit], "edges": graph["edges"][:limit * 3]}


class GraphQueryResource(Resource):
    def get(self):
        from backend.knowledge_graph.service import get_graph_service

        kind = request.args.get("type", "author")
        value = request.args.get("value", "").strip()
        gsvc = get_graph_service()
        if kind == "author":
            return {"type": kind, "value": value, "publications": gsvc.search_authors(value)}
        if kind == "topic":
            return {"type": kind, "value": value, "publications": gsvc.publications_for_topic(value)}
        if kind == "collaborators":
            return {"type": kind, "value": value, "collaborators": gsvc.similar_researchers(value)}
        abort(400, description="type must be author, topic or collaborators.")


class AnalyticsResource(Resource):
    @api_roles_required(ROLE_STUDENT)
    def get(self):
        return analytics.all_analytics()


class WorkflowListResource(Resource):
    @api_login_required
    def get(self):
        return {"workflows": WORKFLOWS.list_for_user(_user())}

    @api_roles_required(ROLE_STUDENT)
    @limiter.limit("10 per minute")
    def post(self):
        data = _json()
        topic = str(data.get("topic", "")).strip()
        if len(topic) < 5:
            abort(400, description="Topic must be at least 5 characters.")
        try:
            workflow = WORKFLOWS.create(topic, _user(), min(10, max(1, int(data.get("max_papers", 5)))))
            workflow = WORKFLOWS.execute_discovery(workflow["workflow_id"], _user())
            return workflow, 201
        except WorkflowError as exc:
            abort(400, description=str(exc))


class WorkflowResource(Resource):
    @api_login_required
    def get(self, workflow_id):
        try:
            return WORKFLOWS._get(workflow_id, _user())
        except WorkflowError:
            abort(404, description="Workflow not found.")


class WorkflowApproveResource(Resource):
    @api_roles_required(ROLE_STUDENT)
    def post(self, workflow_id):
        try:
            return WORKFLOWS.approve_and_generate_report(workflow_id, _user(), True)
        except WorkflowError as exc:
            abort(400, description=str(exc))


class LibraryResource(Resource):
    @api_login_required
    def get(self):
        user = _user()
        return {"collections": library.list_collections(user.id),
                "bookmarks": library.list_bookmarks(user.id),
                "bibliography": library.bibliography(user.id, style=request.args.get("style", "apa"))}

    @api_login_required
    def post(self):
        data = _json()
        try:
            entry = library.add_bookmark(_user().id, str(data.get("doc_id", "")),
                                         str(data.get("collection_id", "")),
                                         str(data.get("note", "")), str(data.get("tags", "")))
        except library.LibraryError as exc:
            abort(400, description=str(exc))
        return entry, 201


class OAIResource(Resource):
    def get(self):
        from flask import Response
        return Response(interop.handle_oai_pmh(request.args.to_dict(), request.url),
                        mimetype="application/xml")
