"""Analytics web routes; every chart is populated from database aggregations."""
from flask import Blueprint, jsonify, render_template
from flask_login import login_required

from backend.analytics import service as analytics

analytics_bp = Blueprint("analytics", __name__, url_prefix="/analytics")


@analytics_bp.route("/")
@login_required
def index():
    return render_template("analytics/index.html", data=analytics.all_analytics())


@analytics_bp.route("/data")
@login_required
def data():
    return jsonify(analytics.all_analytics())
