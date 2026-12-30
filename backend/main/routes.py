"""Primary web routes: landing page and main dashboard."""
from flask import Blueprint, render_template
from flask_login import current_user, login_required

from services.runtime import services

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    docs = services.store["documents"].count_documents({})
    return render_template("landing.html", total_documents=docs)


@main_bp.route("/dashboard")
@login_required
def dashboard():
    docs = services.store["documents"].all()
    authors = {a for d in docs for a in d.get("authors", [])}
    institutions = {d.get("institution") for d in docs if d.get("institution")}
    subjects = {s for d in docs for s in d.get("subjects", [])}
    recent = sorted(docs, key=lambda d: str(d.get("created_at", "")), reverse=True)[:6]
    return render_template(
        "dashboard.html",
        stats={
            "documents": len(docs),
            "authors": len(authors),
            "institutions": len(institutions),
            "subjects": len(subjects),
        },
        recent_documents=recent,
        storage_status=services.store.status(),
    )
