from flask import Flask
from .config import get_config


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(get_config(config_name))

    # Register blueprints
    from .blueprints.main import bp as main_bp
    app.register_blueprint(main_bp)

    from .blueprints.dataset import bp as dataset_bp
    app.register_blueprint(dataset_bp)

    return app
