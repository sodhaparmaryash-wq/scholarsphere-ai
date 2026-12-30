"""Stateless bearer tokens for the REST API (no additional DB schema required)."""
from functools import wraps
from flask import abort, current_app, g, request
from flask_login import current_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

TOKEN_MAX_AGE = 24 * 3600


def issue_api_token(user) -> str:
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="scholarsphere-api")
    return serializer.dumps({"uid": user.id, "role": user.role})


def verify_api_token(token: str, max_age: int = TOKEN_MAX_AGE):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="scholarsphere-api")
    from models.extensions import db
    from models.user import User

    try:
        data = serializer.loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("uid"))
    if not user or not user.is_active or user.role != data.get("role"):
        return None
    return user


def _authenticate():
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        user = verify_api_token(header[7:].strip())
        if not user:
            abort(401, description="Invalid or expired API token.")
        g.current_api_user = user
        g.api_auth = "bearer"
        return user
    if current_user.is_authenticated:
        g.current_api_user = current_user._get_current_object()
        g.api_auth = "session"
        return g.current_api_user
    abort(401, description="Authentication required (Bearer token or browser session).")


def api_login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate()
        return fn(*args, **kwargs)
    return wrapper


def api_roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = _authenticate()
            if not any(user.at_least(r) for r in roles) and user.role not in roles:
                abort(403, description=f"Requires one of roles: {', '.join(roles)}")
            return fn(*args, **kwargs)
        return wrapper
    return decorator
