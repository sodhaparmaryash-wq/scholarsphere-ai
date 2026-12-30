"""Role-based access control decorators for web routes and API resources."""
from functools import wraps
from flask import abort, jsonify
from flask_login import current_user


def roles_required(*allowed_roles: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in allowed_roles and current_user.role != "administrator":
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def login_required_api(fn):
    """JSON 401 instead of a redirect for REST API endpoints."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({"error": "Authentication required"}), 401
        return fn(*args, **kwargs)
    return wrapper


def api_roles_required(*allowed_roles: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return jsonify({"error": "Authentication required"}), 401
            if current_user.role not in allowed_roles and current_user.role != "administrator":
                return jsonify({"error": "Insufficient permissions"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator
