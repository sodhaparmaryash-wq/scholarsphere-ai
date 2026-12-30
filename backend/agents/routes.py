"""Web routes for the agentic research workspace."""
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from backend.agents.orchestrator import WorkflowError, WorkflowOrchestrator

agents_bp = Blueprint("agents", __name__, url_prefix="/agents")
orchestrator = WorkflowOrchestrator()


@agents_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    error = None
    if request.method == "POST":
        topic = request.form.get("topic", "").strip()
        try:
            wf = orchestrator.create(topic, current_user, request.form.get("max_papers", 5))
            wf = orchestrator.execute_discovery(wf["_id"], current_user)
            if wf.get("error"):
                error = wf["error"]
            else:
                return redirect(url_for("agents.detail", workflow_id=wf["_id"]))
        except WorkflowError as exc:
            error = str(exc)
        except ValueError as exc:
            error = str(exc)
    return render_template(
        "agents/index.html", workflows=orchestrator.list_for_user(current_user), error=error
    )


@agents_bp.route("/<workflow_id>", methods=["GET", "POST"])
@login_required
def detail(workflow_id):
    error = None
    try:
        wf = orchestrator._get(workflow_id, current_user)
        if request.method == "POST" and wf["status"] == "awaiting_approval":
            approved = bool(request.form.get("approve"))
            wf = orchestrator.approve_and_generate_report(workflow_id, current_user, approved)
            flash("Report approved and generated." if approved else "Report generation declined.", "info")
    except WorkflowError as exc:
        error = str(exc)
        wf = None
    return render_template("agents/detail.html", wf=wf, error=error)


@agents_bp.route("/<workflow_id>/report")
@login_required
def download_report(workflow_id):
    try:
        wf = orchestrator._get(workflow_id, current_user)
    except WorkflowError:
        return "Report not found", 404
    if not wf.get("report_markdown"):
        return "Report not yet approved", 403
    return Response(
        wf["report_markdown"], mimetype="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="scholarsphere-report.md"'},
    )
