"""Web routes for the personal research library and workspace."""
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from backend.library import service as library
from backend.semantic_search import service as search_service
from utils.helpers import paginate

library_bp = Blueprint("library", __name__, url_prefix="/library")


@library_bp.route("/")
@login_required
def index():
    col_id = request.args.get("collection", "") or None
    style = request.args.get("style", "apa")
    return render_template(
        "library/index.html",
        collections=library.list_collections(current_user.id),
        bookmarks=library.list_bookmarks(current_user.id, col_id),
        bibliography=library.bibliography(current_user.id, col_id, style),
        history=search_service.get_search_history(current_user.id, 20),
        selected_collection=col_id or "", style=style,
    )


@library_bp.route("/collections", methods=["POST"])
@login_required
def create_collection():
    try:
        library.create_collection(current_user.id, request.form.get("name", ""),
                                  request.form.get("description", ""),
                                  request.form.get("topic", ""))
        flash("Collection created.", "success")
    except library.LibraryError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("library.index"))


@library_bp.route("/collections/<collection_id>/delete", methods=["POST"])
@login_required
def delete_collection(collection_id):
    library.delete_collection(current_user.id, collection_id)
    flash("Collection removed.", "info")
    return redirect(url_for("library.index"))


@library_bp.route("/add", methods=["POST"])
@login_required
def add():
    try:
        library.add_bookmark(
            current_user.id, request.form.get("doc_id", ""),
            request.form.get("collection_id", ""),
            request.form.get("note", ""), request.form.get("tags", ""),
        )
        flash("Saved to your research library.", "success")
    except library.LibraryError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("library.index"))


@library_bp.route("/<bookmark_id>/note", methods=["POST"])
@login_required
def update_note(bookmark_id):
    library.update_bookmark(current_user.id, bookmark_id,
                            request.form.get("note", ""), request.form.get("tags", ""))
    flash("Note updated.", "success")
    return redirect(url_for("library.index"))


@library_bp.route("/<bookmark_id>/delete", methods=["POST"])
@login_required
def remove(bookmark_id):
    library.remove_bookmark(current_user.id, bookmark_id)
    flash("Removed from library.", "info")
    return redirect(url_for("library.index"))


@library_bp.route("/export/<fmt>")
@login_required
def export(fmt):
    try:
        content = library.export_references(
            current_user.id, fmt, request.args.get("style", "apa"),
            request.args.get("collection") or None,
        )
    except library.LibraryError:
        return "Unsupported format", 400
    mimetype = {"json": "application/json", "csv": "text/csv", "bib": "application/x-bibtex"}.get(fmt, "text/plain")
    return Response(content, mimetype=mimetype,
                    headers={"Content-Disposition": f'attachment; filename="scholarsphere-references.{fmt}"'})
