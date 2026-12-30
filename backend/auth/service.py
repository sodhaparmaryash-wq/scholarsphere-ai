"""Authentication business logic, kept separate from Flask routes."""
from datetime import datetime
from models.extensions import db, mail, logger
from models.user import (
    ActivityLog, PasswordResetToken, ROLE_ADMIN, ROLE_GUEST,
    ROLE_RESEARCHER, ROLE_STUDENT, User,
)
from utils.helpers import valid_email


class AuthError(Exception):
    pass


def register_user(full_name: str, email: str, password: str, role: str = ROLE_STUDENT,
                  institution: str = "", department: str = "", orcid: str = "") -> User:
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    if len(full_name) < 2 or len(full_name) > 120:
        raise AuthError("Full name must be between 2 and 120 characters.")
    if not valid_email(email):
        raise AuthError("A valid email address is required.")
    if len(password or "") < 8:
        raise AuthError("Password must be at least 8 characters long.")
    if role not in {ROLE_STUDENT, ROLE_RESEARCHER, ROLE_GUEST}:
        role = ROLE_STUDENT  # Administrator cannot self-assign.
    if User.query.filter_by(email=email).first():
        raise AuthError("An account with this email already exists.")
    user = User(
        full_name=full_name, email=email, role=role,
        institution=(institution or "").strip()[:180],
        department=(department or "").strip()[:180],
        orcid=(orcid or "").strip()[:40],
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    ActivityLog.record("user_registered", email, user.id)
    return user


def authenticate(email: str, password: str) -> User | None:
    email = (email or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and user.is_active and user.check_password(password or ""):
        user.last_login = datetime.utcnow()
        db.session.commit()
        ActivityLog.record("user_login", email, user.id)
        return user
    return None


def change_password(user: User, current_password: str, new_password: str) -> None:
    if not user.check_password(current_password or ""):
        raise AuthError("Current password is incorrect.")
    if len(new_password or "") < 8:
        raise AuthError("New password must be at least 8 characters long.")
    user.set_password(new_password)
    db.session.commit()
    ActivityLog.record("password_changed", user.email, user.id)


def request_password_reset(email: str) -> tuple[str | None, str]:
    """Returns (raw_token, delivery_note). Token is emailed only if SMTP is configured."""
    user = User.query.filter_by(email=(email or "").strip().lower()).first()
    if not user:
        return None, "If an account exists, a reset link has been prepared."
    record, token = PasswordResetToken.issue(user)
    if mail and getattr(mail, "state", None) and _smtp_configured():
        from flask_mail import Message
        from flask import current_app, url_for

        link = current_app.config["APP_BASE_URL"].rstrip("/") + url_for(
            "auth.reset_password", token=token
        )
        try:
            mail.send(Message(
                subject="ScholarSphere AI - Password Reset",
                recipients=[user.email],
                body=f"Use this link within 30 minutes to reset your password:\n{link}",
            ))
            return token, "Password reset instructions were sent to your email."
        except Exception as exc:  # noqa: BLE001
            logger.warning("SMTP delivery failed: %s", exc)
    return token, "SMTP is not configured; use the local reset link shown below."


def _smtp_configured() -> bool:
    from flask import current_app
    return bool(current_app.config.get("MAIL_SERVER"))


def reset_password(token: str, new_password: str) -> None:
    user = PasswordResetToken.verify(token or "")
    if not user:
        raise AuthError("Reset link is invalid or has expired.")
    if len(new_password or "") < 8:
        raise AuthError("New password must be at least 8 characters long.")
    user.set_password(new_password)
    from hashlib import sha256
    digest = sha256(token.encode()).hexdigest()
    record = PasswordResetToken.query.filter_by(token_hash=digest).first()
    if record:
        record.used_at = datetime.utcnow()
    db.session.commit()
    ActivityLog.record("password_reset", user.email, user.id)


def ensure_default_admin() -> None:
    """Create a default admin account from env (or local dev default) if none exists."""
    import os
    admin = User.query.filter_by(role=ROLE_ADMIN).first()
    if admin:
        return
    email = os.getenv("ADMIN_EMAIL", "admin@scholarsphere.local").lower()
    password = os.getenv("ADMIN_PASSWORD", "Admin@12345")
    if User.query.filter_by(email=email).first():
        return
    user = User(full_name="Platform Administrator", email=email, role=ROLE_ADMIN,
                institution="ScholarSphere AI")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    if os.getenv("ADMIN_PASSWORD") is None:
        logger.warning("Default admin created: %s / Admin@12345 (change via profile or .env)", email)
