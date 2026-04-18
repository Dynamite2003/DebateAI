import os
from flask import Flask
from flask_cors import CORS

from .config import Config
from .models.debate import db


def create_app(config_class=Config):
    app = Flask(
        __name__,
        static_folder=os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "..", "frontend"
        ),
        static_url_path="",
    )
    app.config.from_object(config_class)

    CORS(app, resources={r"/api/*": {"origins": "*"}})
    db.init_app(app)

    from .routes.debate import debate_bp

    app.register_blueprint(debate_bp, url_prefix="/api")

    with app.app_context():
        db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "data")
        os.makedirs(db_path, exist_ok=True)
        db.create_all()

    @app.route("/")
    def index():
        return app.send_static_file("index.html")

    return app
