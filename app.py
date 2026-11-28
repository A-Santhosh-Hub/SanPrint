"""
SanPrint - Main Application Entry Point
Local print-shop order digitalisation web app (Flask + SQLite + Vanilla JS).
"""
import os
import json
import logging
from logging.handlers import RotatingFileHandler
from datetime import timedelta

from flask import Flask, jsonify, request

import database
from routes.customer import customer_bp
from routes.admin import admin_bp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_PATH = os.path.join(BASE_DIR, "sanprint_error.log")


def load_config() -> dict:
    """Load server and stage configuration from config.json."""
    default_cfg = {
        "host": "0.0.0.0",
        "port": 5000,
        "server_url": "http://localhost:5000",
        "public_tunnel_url": "",
        "firebase_qr_redirect_url": "",
        "max_file_size_mb": 25,
        "max_files_per_order": 15,
        "allowed_extensions": ["pdf", "jpg", "jpeg", "png", "doc", "docx"],
        "rate_limit_upload_per_minute": 30,
        "rate_limit_order_per_minute": 10,
        "secret_key": "sanprint-local-secret-key-change-in-production",
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
                default_cfg.update(user_cfg)
        except Exception as exc:
            print(f"[Warning] Failed to parse config.json, using defaults: {exc}")
    return default_cfg


def configure_logging(app: Flask) -> None:
    """Configure rotating file logger for errors and application events."""
    file_handler = RotatingFileHandler(
        LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "[%(asctime)s] %(levelname)s in %(name)s (%(module)s:%(lineno)d): %(message)s"
    )
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger("sanprint")
    root_logger.setLevel(logging.INFO)
    if not root_logger.handlers:
        root_logger.addHandler(file_handler)

    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)


def create_app() -> Flask:
    """Application factory for SanPrint."""
    cfg = load_config()
    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.config["SANPRINT_CONFIG"] = cfg
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.config["SECRET_KEY"] = cfg.get("secret_key", "sanprint-local-secret-key")
    app.config["MAX_CONTENT_LENGTH"] = int(float(cfg.get("max_file_size_mb", 25)) * 1024 * 1024 + 1024 * 1024)
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=14)

    configure_logging(app)
    database.init_db()
    database.cleanup_expired_files()

    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)

    @app.errorhandler(413)
    def request_entity_too_large(error):
        max_mb = cfg.get("max_file_size_mb", 25)
        app.logger.warning("File upload rejected (413 Request Entity Too Large) from %s", request.remote_addr)
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"Uploaded file is too large. Maximum allowed file size is {max_mb} MB.",
                }
            ),
            413,
        )

    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith("/api/") or request.path.startswith("/admin/api/"):
            return jsonify({"ok": False, "error": "Requested resource not found."}), 404
        return (
            "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Not Found - SanPrint</title>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<link rel='stylesheet' href='/static/css/style.css'></head>"
            "<body class='center-screen'><div class='card' style='max-width:440px;text-align:center;'>"
            "<h2>Page Not Found</h2><p class='muted'>The order or page you are looking for could not be found.</p>"
            "<a href='/' class='btn btn-primary' style='margin-top:1rem;display:inline-block;'>Go to Customer Page</a>"
            "</div></body></html>",
            404,
        )

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.exception("Unhandled server exception on %s: %s", request.path, error)
        if request.path.startswith("/api/") or request.path.startswith("/admin/api/"):
            return jsonify({"ok": False, "error": "An internal server error occurred. It has been logged."}), 500
        return "Internal Server Error. Please check sanprint_error.log.", 500

    return app


app = create_app()

if __name__ == "__main__":
    cfg = app.config["SANPRINT_CONFIG"]
    host = cfg.get("host", "0.0.0.0")
    port = int(cfg.get("port", 5000))
    print("=" * 62)
    print("  SanPrint - Local Print-Shop Order Server")
    print(f"  Customer Order Page : http://localhost:{port}/")
    print(f"  Shopkeeper Dashboard: http://localhost:{port}/admin")
    print("=" * 62)
    app.run(host=host, port=port, debug=False, threaded=True)
