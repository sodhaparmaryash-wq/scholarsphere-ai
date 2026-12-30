"""Web routes for registration, login, logout, profile and password management."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from models.extensions import limiter
from models.user import ActivityLog, User, db
from backend.auth.service import (
    AuthError, authenticate, change_password, register_user,
    request_password_reset, reset_password,
)
from utils.helpers import valid_email

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("20 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        user = authenticate(email, password)
        if user:
            login_user(user, remember=bool(request.form.get("remember")))
            flash(f"Welcome back, {user.full_name.split()[0]}.", "success")
            next_url = request.args.get("next")
            return redirect(next_url if next_url and next_url.startswith("/") else url_for("main.dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("15 per minute")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        form = request.form
        try:
            user = register_user(
                full_name=form.get("full_name", ""),
                email=form.get("email", ""),
                password=form.get("password", ""),
                role=form.get("role", "student"),
                institution=form.get("institution", ""),
                department=form.get("department", ""),
                orcid=form.get("orcid", ""),
            )
            login_user(user)
            flash("Account created. Welcome to ScholarSphere AI.", "success")
            return redirect(url_for("main.dashboard"))
        except AuthError as exc:
            flash(str(exc), "danger")
    return render_template("auth/register.html")


@auth_bp.route("/logout")
@login_required
def logout():
    ActivityLog.record("user_logout", current_user.email, current_user.id)
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.landing"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def forgot_password():
    local_link = None
    if request.method == "POST":
        email = request.form.get("email", "")
        if not valid_email(email):
            flash("Enter a valid email address.", "danger")
        else:
            token, note = request_password_reset(email)
            flash(note, "info")
            if token and not current_app.config.get("MAIL_SERVER"):
                local_link = url_for("auth.reset_password", token=token, _external=True)
    return render_template("auth/forgot_password.html", local_link=local_link)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    from backend.auth.service import PasswordResetToken
    if not PasswordResetToken.verify(token):
        flash("This reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        try:
            reset_password(token, request.form.get("new_password", ""))
            flash("Password updated. You can now sign in.", "success")
            return redirect(url_for("auth.login"))
        except AuthError as exc:
            flash(str(exc), "danger")
    return render_template("auth/reset_password.html", token=token)


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        form = request.form
        if "update_profile" in form:
            current_user.full_name = form.get("full_name", "").strip()[:120]
            current_user.institution = form.get("institution", "").strip()[:180]
            current_user.department = form.get("department", "").strip()[:180]
            current_user.orcid = form.get("orcid", "").strip()[:40]
            db.session.commit()
            ActivityLog.record("profile_updated", current_user.email, current_user.id)
            flash("Profile updated.", "success")
        elif "change_password" in form:
            try:
                change_password(current_user, form.get("current_password", ""), form.get("new_password", ""))
                flash("Password changed successfully.", "success")
            except AuthError as exc:
                flash(str(exc), "danger")
        return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html", user=current_user)
