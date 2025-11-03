import os


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DEBUG = False
    TESTING = False
    DATA_DIR = os.getenv("DATA_DIR", os.path.join(os.getcwd(), "data"))


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class ProductionConfig(BaseConfig):
    pass


class TestingConfig(BaseConfig):
    TESTING = True


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config(name: str | None = None):
    if not name:
        name = os.getenv("FLASK_ENV") or os.getenv("ENV") or "development"
    return config_by_name.get(str(name).lower(), DevelopmentConfig)
