"""SQLAlchemy models for authentication, roles and password resets."""
from datetime import datetime, timedelta
import secrets
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from models.extensions import db

ROLE_ADMIN = "administrator"
ROLE_RESEARCHER = "researcher"
ROLE_STUDENT = "student"
ROLE_GUEST = "guest"

ROLE_HIERARCHY = {
    ROLE_GUEST: 0,
    ROLE_STUDENT: 1,
    ROLE_RESEARCHER: 2,
    ROLE_ADMIN: 3,
}


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default=ROLE_STUDENT, index=True)
    institution = db.Column(db.String(180), default="")
    department = db.Column(db.String(180), default="")
    orcid = db.Column(db.String(40), default="")
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)

    resets = db.relationship("PasswordResetToken", backref="user", cascade="all, delete-orphan")

    def set_password(self, plain: str) -> None:
        self.password_hash = generate_password_hash(plain, method="scrypt")

    def check_password(self, plain: str) -> bool:
        return check_password_hash(self.password_hash, plain)

    def has_role(self, *roles: str) -> bool:
        return self.role in roles

    def at_least(self, role: str) -> bool:
        return ROLE_HIERARCHY.get(self.role, -1) >= ROLE_HIERARCHY.get(role, 99)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "institution": self.institution,
            "department": self.department,
            "orcid": self.orcid,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() + "Z",
            "last_login": self.last_login.isoformat() + "Z" if self.last_login else None,
        }


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token_hash = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @staticmethod
    def issue(user: "User", ttl_minutes: int = 30) -> tuple["PasswordResetToken", str]:
        from hashlib import sha256

        token = secrets.token_urlsafe(32)
        record = PasswordResetToken(
            user_id=user.id,
            token_hash=sha256(token.encode()).hexdigest(),
            expires_at=datetime.utcnow() + timedelta(minutes=ttl_minutes),
        )
        db.session.add(record)
        db.session.commit()
        return record, token

    @staticmethod
    def verify(token: str) -> "User | None":
        from hashlib import sha256

        digest = sha256(token.encode()).hexdigest()
        record = PasswordResetToken.query.filter_by(token_hash=digest).first()
        if not record or record.used_at or record.expires_at < datetime.utcnow():
            return None
        return record.user


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    action = db.Column(db.String(80), nullable=False)
    detail = db.Column(db.String(500), default="")
    ip_address = db.Column(db.String(64), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    @staticmethod
    def record(action: str, detail: str = "", user_id=None) -> None:
        from flask import request

        entry = ActivityLog(
            user_id=user_id,
            action=action[:80],
            detail=detail[:500],
            ip_address=request.remote_addr if request else "",
        )
        db.session.add(entry)
        db.session.commit()
