import os
from urllib.parse import quote_plus

from flask import Flask, render_template

from auth import bp as auth_bp
from extensions import db, login_manager
from gallery import bp as gallery_bp


def _database_uri() -> str:
    return "mysql+pymysql://root:M%24p%401234@localhost/photography_gallery"


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-change-me-in-production")
    app.config["SQLALCHEMY_DATABASE_URI"] = _database_uri()
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB per request (multiple files)

    upload_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
    app.config["UPLOAD_FOLDER"] = upload_root
    os.makedirs(upload_root, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(gallery_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    with app.app_context():
        import models  # noqa: F401 — register models with SQLAlchemy

        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
