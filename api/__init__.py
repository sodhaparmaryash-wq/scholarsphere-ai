"""REST API v1 registration."""
from flask import Blueprint, render_template
from flask_restful import Api

from api import resources as res

api_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")
api = Api(api_bp, errors={})

api.add_resource(res.StatusResource, "/status")
api.add_resource(res.TokenResource, "/token")
api.add_resource(res.DocumentListResource, "/documents")
api.add_resource(res.DocumentResource, "/documents/<string:doc_id>")
api.add_resource(res.DocumentDownloadResource, "/documents/<string:doc_id>/download")
api.add_resource(res.SearchResource, "/search")
api.add_resource(res.AskResource, "/ask")
api.add_resource(res.SummaryResource, "/summarize")
api.add_resource(res.GraphResource, "/graph")
api.add_resource(res.GraphQueryResource, "/graph/query")
api.add_resource(res.AnalyticsResource, "/analytics")
api.add_resource(res.WorkflowListResource, "/workflows")
api.add_resource(res.WorkflowResource, "/workflows/<string:workflow_id>")
api.add_resource(res.WorkflowApproveResource, "/workflows/<string:workflow_id>/approve")
api.add_resource(res.LibraryResource, "/library")
api.add_resource(res.OAIResource, "/oai")


@api_bp.route("/docs")
def api_docs():
    return render_template("api/docs.html")
