"""Web routes for natural-language semantic and hybrid search."""
from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user

from backend.repository import service as repo
from backend.semantic_search import service as search_service

semantic_bp = Blueprint("semantic", __name__, url_prefix="/search")


@semantic_bp.route("/")
def index():
    query = request.args.get("q", "").strip()
    mode = request.args.get("mode", "hybrid")
    filters = {k: request.args.get(k, "") for k in ("author", "subject", "institution", "year")}
    results = {"results": [], "backend": {}, "query": query, "mode": mode}
    if query:
        results = search_service.search(
            query, top_k=15, filters=filters, mode=mode,
            user=current_user if current_user.is_authenticated else None,
        )
        if current_user.is_authenticated:
            search_service.save_search(current_user.id, query, mode, len(results["results"]))
    return render_template(
        "semantic/index.html",
        query=query, mode=mode, filters=filters, results=results,
        options=repo.filter_options(),
        history=search_service.get_search_history(current_user.id, 8) if current_user.is_authenticated else [],
        status=search_service._get_embedder().status(),
        index_status=search_service._get_index(search_service._get_embedder().dim).status(),
    )


@semantic_bp.route("/suggestions")
def suggestions():
    return jsonify({"suggestions": search_service.suggestions(request.args.get("q", ""))})
