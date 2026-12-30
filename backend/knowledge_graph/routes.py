"""Web and JSON routes for the academic knowledge graph."""
from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user

from backend.knowledge_graph.service import get_graph_service

graph_bp = Blueprint("graph", __name__, url_prefix="/graph")


@graph_bp.route("/")
def index():
    svc = get_graph_service()
    return render_template("graph/index.html", status=svc.status(), stats=svc.statistics())


@graph_bp.route("/data")
def data():
    svc = get_graph_service()
    node_type = request.args.get("type") or None
    limit = request.args.get("limit", type=int)
    return jsonify(svc.get_graph(node_type=node_type, limit=limit))


@graph_bp.route("/query")
def query():
    svc = get_graph_service()
    op = request.args.get("op", "stats")
    arg = request.args.get("q", "")
    if op == "authors":
        return jsonify({"authors": svc.search_authors(arg)})
    if op == "similar":
        return jsonify({"researchers": svc.similar_researchers(arg)})
    if op == "topic":
        return jsonify({"publications": svc.publications_for_topic(arg)})
    if op == "collaborations":
        return jsonify({"collaborations": svc.institutional_collaborations()})
    return jsonify(svc.statistics())
