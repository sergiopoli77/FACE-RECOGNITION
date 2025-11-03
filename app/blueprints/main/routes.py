from flask import current_app, jsonify, render_template, redirect, url_for
from . import bp


@bp.get("/")
def index():
    return redirect(url_for("dataset.dashboard"))


@bp.get("/health")
def health():
    return jsonify(
        status="ok",
        env=current_app.config.get("ENV", "development"),
    )
