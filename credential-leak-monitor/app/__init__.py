"""credential-leak-monitor Flask application factory."""
import os
from flask import Flask

from .db import init_db, get_db_path


def create_app(db_path=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.config["DB_PATH"] = db_path or get_db_path()

    # Ensure schema exists on startup.
    init_db(app.config["DB_PATH"])

    from .routes import bp as api_bp
    app.register_blueprint(api_bp)

    return app
