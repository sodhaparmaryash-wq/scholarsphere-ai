"""Administrator console: users, roles, activity logs and live system status."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from backend.auth.decorators import roles_required
from models.extensions import db
from models.user import ActivityLog, ROLE_ADMIN, ROLE_GUEST, ROLE_HIERARCHY, ROLE_RESEARCHER, ROLE_STUDENT, User
from services.runtime import services

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

ROLES = [ROLE_GUEST, ROLE_STUDENT, ROLE_RESEARCHER, ROLE_ADMIN]


def system_status() -> dict:
    from backend.rag.service import llm_status
    from backend.semantic_search.service import _get_embedder, _get_index
    from backend.knowledge_graph.service import get_graph_service
    from config import Config

    graph_svc = get_graph_service()
    graph = graph_svc.get_graph()

    try:
        store_mode = services.store.status()["database"]
    except Exception as exc:
        store_mode = f"degraded ({type(exc).__name__})"
    return {
        "document_store": store_mode,
        "configured_store": Config.MONGO_URI or "local JSON fallback",
        "graph": "Neo4j" if graph_svc.driver is not None else "local persistent graph",
        "configured_graph": Config.NEO4J_URI or "local JSON fallback",
        "embeddings": _get_embedder().status(),
        "neural_embeddings_requested": Config.EMBEDDING_BACKEND != "hashed",
        "llm": llm_status(),
        "faiss_vectors": _get_index(Config.EMBEDDING_DIM).status()["vectors"],
        "documents": len(services.store["documents"].all()),
        "chunks": len(services.store["document_chunks"].all()),
        "workflows": len(services.store["workflows"].all()),
        "graph_nodes": len(graph["nodes"]),
        "graph_edges": len(graph["edges"]),
        "python_sqlite": db.engine.url.database,
    }


@admin_bp.route("/")
@login_required
@roles_required(ROLE_ADMIN)
def index():
    users = User.query.order_by(User.created_at.desc()).all()
    role_counts = {r: User.query.filter_by(role=r).count() for r in ROLES}
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(40).all()
    return render_template("admin/index.html", users=users, role_counts=role_counts,
                           logs=logs, status=system_status(), roles=ROLES)


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@login_required
@roles_required(ROLE_ADMIN)
def change_role(user_id):
    user = User.query.get_or_404(user_id)
    role = request.form.get("role", "")
    if role not in ROLES:
        flash("Unknown role.", "danger")
    elif user.id == current_user.id and role != ROLE_ADMIN:
        flash("You cannot demote your own administrator account.", "danger")
    else:
        previous = user.role
        user.role = role
        ActivityLog.record("role_changed", f"{user.email}: {previous} -> {role}", current_user.id)
        db.session.commit()
        flash(f"Updated {user.email} to {role}.", "success")
    return redirect(url_for("admin.index"))


@admin_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@login_required
@roles_required(ROLE_ADMIN)
def toggle_active(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own account.", "danger")
    else:
        user.is_active = not user.is_active
        ActivityLog.record("user_toggled", f"{user.email}: active={user.is_active}", current_user.id)
        db.session.commit()
        flash(f"{user.email} is now {'active' if user.is_active else 'deactivated'}.", "success")
    return redirect(url_for("admin.index"))
