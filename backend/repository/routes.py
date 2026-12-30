"""Web routes for the academic repository."""
from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from backend.auth.decorators import roles_required
from backend.repository import service as repo
from services.runtime import services
from utils.helpers import paginate

repository_bp = Blueprint("repository", __name__, url_prefix="/repository")


@repository_bp.route("/")
def index():
    filters = {
        "q": request.args.get("q", ""),
        "author": request.args.get("author", ""),
        "institution": request.args.get("institution", ""),
        "subject": request.args.get("subject", ""),
        "year": request.args.get("year", ""),
        "sort": request.args.get("sort", "newest"),
    }
    docs = repo.query_documents(filters, current_user if current_user.is_authenticated else None, filters["sort"])
    page_data = paginate(docs, request.args.get("page", 1), 12)
    return render_template(
        "repository/index.html",
        results=page_data, filters=filters, options=repo.filter_options(),
        params=request.args.to_dict(),
    )


@repository_bp.route("/upload", methods=["GET", "POST"])
@login_required
@roles_required("administrator", "researcher", "student")
def upload():
    if request.method == "POST":
        pdf = request.files.get("pdf")
        if not pdf or not pdf.filename:
            flash("Please choose a PDF file.", "danger")
            return render_template("repository/upload.html", options=repo.filter_options())
        overrides = {
            "title": request.form.get("title", ""),
            "authors": request.form.get("authors", ""),
            "abstract": request.form.get("abstract", ""),
            "keywords": request.form.get("keywords", ""),
            "subjects": request.form.get("subjects", ""),
            "institution": request.form.get("institution", ""),
            "department": request.form.get("department", ""),
            "year": request.form.get("year", ""),
            "doi": request.form.get("doi", ""),
        }
        try:
            doc = repo.upload_document(
                pdf, current_user, overrides=overrides,
                access=request.form.get("access", "public"),
            )
            flash("Document uploaded and indexed successfully.", "success")
            return redirect(url_for("repository.detail", doc_id=doc["_id"]))
        except (repo.RepositoryError, ValueError) as exc:
            flash(str(exc), "danger")
    return render_template("repository/upload.html", options=repo.filter_options())


@repository_bp.route("/<doc_id>")
def detail(doc_id):
    doc = repo.get_document(doc_id, current_user if current_user.is_authenticated else None)
    if not doc or not repo.can_access(doc, current_user if current_user.is_authenticated else None):
        abort(404)
    chunks = services.store["document_chunks"].find({"document_id": doc_id}, sort=[("chunk_index", 1)])
    versions = services.store["documents"].find({"_id": {"$in": list(doc.get("version_chain", []))}})
    if doc.get("superseded_by"):
        newer = services.store["documents"].find_one({"_id": doc["superseded_by"]})
        if newer:
            versions.insert(0, newer)
    return render_template("repository/detail.html", doc=doc, chunks=chunks, versions=versions)


@repository_bp.route("/<doc_id>/preview")
def preview(doc_id):
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc or not repo.can_access(doc, current_user if current_user.is_authenticated else None):
        abort(404)
    path = repo.resolve_file_path(doc)
    if not path.is_file():
        abort(404)
    return send_file(path, mimetype="application/pdf", as_attachment=False,
                     download_name=doc.get("original_filename") or doc.get("filename", "document.pdf"))


@repository_bp.route("/<doc_id>/download")
def download(doc_id):
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc or not repo.can_access(doc, current_user if current_user.is_authenticated else None):
        abort(404)
    path = repo.resolve_file_path(doc)
    if not path.is_file():
        abort(404)
    services.store["documents"].update_one({"_id": doc_id}, {"$inc": {"downloads": 1}})
    return send_file(path, mimetype="application/pdf", as_attachment=True,
                     download_name=doc.get("original_filename") or doc.get("filename", "document.pdf"))


@repository_bp.route("/<doc_id>/edit", methods=["GET", "POST"])
@login_required
def edit(doc_id):
    doc = services.store["documents"].find_one({"_id": doc_id})
    if not doc:
        abort(404)
    if current_user.role != "administrator" and str(doc.get("uploader_id")) != str(current_user.id):
        abort(403)
    if request.method == "POST":
        try:
            repo.update_metadata(doc_id, request.form.to_dict(), current_user)
            flash("Metadata saved and search index refreshed.", "success")
            return redirect(url_for("repository.detail", doc_id=doc_id))
        except repo.RepositoryError as exc:
            flash(str(exc), "danger")
    return render_template("repository/edit.html", doc=doc, options=repo.filter_options())


@repository_bp.route("/<doc_id>/version", methods=["POST"])
@login_required
def new_version(doc_id):
    pdf = request.files.get("pdf")
    if not pdf or not pdf.filename:
        flash("Select a PDF for the new version.", "danger")
        return redirect(url_for("repository.detail", doc_id=doc_id))
    try:
        new_doc = repo.create_new_version(doc_id, pdf, current_user)
        flash(f"Version {new_doc['version']} created.", "success")
        return redirect(url_for("repository.detail", doc_id=new_doc["_id"]))
    except repo.RepositoryError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("repository.detail", doc_id=doc_id))


@repository_bp.route("/<doc_id>/delete", methods=["POST"])
@login_required
def delete(doc_id):
    try:
        repo.delete_document(doc_id, current_user)
        flash("Document deleted.", "info")
    except repo.RepositoryError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("repository.index"))
