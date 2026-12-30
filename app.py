"""ScholarSphere AI application factory."""
import logging
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from config import Config
from models.extensions import db, limiter, login_manager, mail
from models.user import User
from backend.auth.service import ensure_default_admin
from services.runtime import services
from utils.navigation import available_navigation


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, template_folder="frontend/templates", static_folder="frontend/static")
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    if app.config.get("RATELIMIT_ENABLED"):
        limiter.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.logger.setLevel(logging.INFO)

    services.init_store(app)

    with app.app_context():
        db.create_all()
        ensure_default_admin()
        if app.config.get("SEED_SAMPLE_DATA"):
            from services.seed import seed_if_empty
            seed_if_empty(services.store)
        from backend.semantic_search.service import rebuild_index
        _chunks = services.store["document_chunks"].count_documents({})
        if services.vector_index is None or services.vector_index.index.ntotal != _chunks:
            rebuild_index(services.store)
        from backend.knowledge_graph.service import sync_document_graph
        if services.store["graph_nodes"].count_documents({}) == 0 and _chunks > 0:
            sync_document_graph(services.store)

    # --- Blueprints (extended phase by phase) ---
    from backend.auth.routes import auth_bp
    app.register_blueprint(auth_bp)

    from backend.main.routes import main_bp
    app.register_blueprint(main_bp)

    from backend.repository.routes import repository_bp
    app.register_blueprint(repository_bp)

    from backend.semantic_search.routes import semantic_bp
    app.register_blueprint(semantic_bp)

    from backend.rag.routes import rag_bp
    app.register_blueprint(rag_bp)

    from backend.knowledge_graph.routes import graph_bp
    app.register_blueprint(graph_bp)

    from backend.agents.routes import agents_bp
    app.register_blueprint(agents_bp)

    from backend.analytics.routes import analytics_bp
    app.register_blueprint(analytics_bp)

    from backend.interoperability.routes import interop_bp
    app.register_blueprint(interop_bp)

    from backend.library.routes import library_bp
    app.register_blueprint(library_bp)

    from backend.admin.routes import admin_bp
    app.register_blueprint(admin_bp)

    from api import api_bp
    app.register_blueprint(api_bp)
    app.add_url_rule("/api/docs", endpoint="api_docs_alias",
                     redirect_to="/api/v1/docs")

    @app.context_processor
    def inject_globals():
        return {
            "nav_groups": available_navigation(),
            "storage_status": services.store.status(),
            "has_endpoint": lambda ep: ep in app.view_functions,
            "current_year": 2026,
        }

    @app.errorhandler(401)
    def handle_401(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Authentication required"}), 401
        return render_template("errors/base.html", code=401,
                               title="Sign in required", message="Please sign in to continue."), 401

    @app.errorhandler(403)
    def handle_403(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Insufficient permissions"}), 403
        return render_template("errors/base.html", code=403,
                               title="Access denied", message="Your role cannot access this resource."), 403

    @app.errorhandler(404)
    def handle_404(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found"}), 404
        return render_template("errors/base.html", code=404,
                               title="Page not found", message="The requested page does not exist."), 404

    @app.errorhandler(413)
    def handle_413(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "File too large"}), 413
        return render_template("errors/base.html", code=413,
                               title="File too large", message="Maximum upload size exceeded."), 413

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("Unhandled error on %s", request.path)
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error"}), 500
        return render_template("errors/base.html", code=500,
                               title="Unexpected error", message="Something went wrong. Please try again."), 500

    return app
