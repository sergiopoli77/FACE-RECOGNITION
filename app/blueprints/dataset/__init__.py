from flask import Blueprint

bp = Blueprint("dataset", __name__, url_prefix="/dataset")

from . import routes  # noqa: E402,F401

