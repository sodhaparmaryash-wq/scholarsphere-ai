"""Shared Flask extension instances and logging setup."""
import logging
from flask_login import LoginManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "info"
mail = Mail()

limiter = Limiter(
    key_func=get_remote_address,
    enabled=True,
    default_limits=["200 per hour"],
    storage_uri="memory://",
)

logger = logging.getLogger("scholarsphere")
logger.setLevel(logging.INFO)
