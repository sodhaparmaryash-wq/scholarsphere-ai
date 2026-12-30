"""Web routes for the AI research assistant."""
from flask import Blueprint, render_template, request
from flask_login import current_user

from backend.rag import service as rag
from backend.repository import service as repo
from services.runtime import services

rag_bp = Blueprint("rag", __name__, url_prefix="/assistant")


@rag_bp.route("/", methods=["GET", "POST"])
def index():
    docs = repo.query_documents({}, current_user if current_user.is_authenticated else None)
    action = request.args.get("action", "ask") or "ask"
    question = request.args.get("q", "").strip()
    selected_ids = request.form.getlist("doc_ids") or request.args.getlist("doc_id") or []
    result = None

    if request.method == "POST" or question:
        if action == "summarize":
            result = rag.summarize_documents(selected_ids, current_user if current_user.is_authenticated else None)
        elif action == "compare":
            result = rag.compare_documents(selected_ids, current_user if current_user.is_authenticated else None)
        elif action == "topics":
            result = {"topics": rag.suggest_topics(question)["topics"],
                      "note": "Derived purely from existing repository keywords; no external literature invented."}
        elif action == "explain":
            result = rag.explain_concept(question, current_user if current_user.is_authenticated else None)
        elif question:
            result = rag.answer_question(question, doc_ids=selected_ids or None,
                                         user=current_user if current_user.is_authenticated else None)
    return render_template(
        "rag/index.html",
        docs=docs, result=result, action=action, question=question,
        selected_ids=selected_ids, llm=rag.llm_status(),
    )
