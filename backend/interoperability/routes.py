"""Web routes for metadata import/export and OAI-PMH provider/client."""
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from backend.interoperability import service as interop
from backend.interoperability.oai_client import HarvestError, OAIHarvester
from backend.auth.decorators import roles_required

interop_bp = Blueprint("interop", __name__, url_prefix="/interoperability")


@interop_bp.route("/", methods=["GET", "POST"])
def index():
    report = None
    harvest_info = None
    error = None
    if request.method == "POST":
        action = request.form.get("action", "")
        try:
            if action == "import_json":
                records = interop.parse_json_import(request.form.get("payload", ""))
                report = interop.import_records(records, current_user, source="json")
            elif action == "import_csv":
                records = interop.parse_csv_import(request.form.get("payload", ""))
                report = interop.import_records(records, current_user, source="csv")
            elif action == "harvest":
                harvester = OAIHarvester(
                    request.form.get("base_url", ""),
                    max_records=int(request.form.get("max_records", 50)),
                )
                harvest_info = harvester.identify()
                records = harvester.harvest(
                    from_date=request.form.get("from_date", "").strip(),
                    until_date=request.form.get("until_date", "").strip(),
                )
                report = interop.import_records(records, current_user, source="oai-pmh")
                harvest_info["harvested"] = len(records)
        except (interop.InteropError, HarvestError, ValueError) as exc:
            error = str(exc)
        except PermissionError:
            error = "Sign in with a non-guest account to import metadata."
    return render_template("interop/index.html", report=report, harvest_info=harvest_info, error=error)


@interop_bp.route("/export/<fmt>")
def export(fmt):
    try:
        content = interop.export_records(fmt)
    except interop.InteropError:
        return "Unsupported format", 400
    mimetype = "text/csv" if fmt == "csv" else "application/json"
    return Response(content, mimetype=mimetype,
                    headers={"Content-Disposition": f'attachment; filename="scholarsphere-metadata.{fmt}"'})


@interop_bp.route("/oai")
def oai_provider():
    return Response(
        interop.handle_oai_pmh(request.args.to_dict(), request.url),
        mimetype="application/xml",
    )
