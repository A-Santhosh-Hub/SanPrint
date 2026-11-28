"""
Shopkeeper Admin Dashboard routes for SanPrint.
Protected by hashed password authentication (set on first run).
Includes live queue polling, file preview/download/print, Windows default-app print trigger,
pricing management, shop settings, searchable history & 7-day reports, and customer directory.
"""
import os
import io
import socket
import logging
from functools import wraps

import qrcode
from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import database

logger = logging.getLogger("sanprint.admin")

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def is_password_configured() -> bool:
    """Return True if the shopkeeper has already set an admin password."""
    settings = database.get_settings()
    return bool(settings.get("admin_password_hash"))


def admin_login_required(f):
    """Decorator protecting all dashboard pages, APIs, and file downloads."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_password_configured():
            if request.path.startswith("/admin/api/"):
                return jsonify({"ok": False, "error": "First-time password setup required.", "setup_required": True}), 401
            return redirect(url_for("admin.login_page"))
        if not session.get("sanprint_admin_logged_in"):
            if request.path.startswith("/admin/api/"):
                return jsonify({"ok": False, "error": "Unauthorized. Please log in to the shopkeeper dashboard."}), 401
            return redirect(url_for("admin.login_page"))
        return f(*args, **kwargs)
    return decorated


def get_lan_ip() -> str:
    """Detect the Windows PC's local network IP so customers on Wi-Fi/hotspot can scan the QR."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def get_customer_entry_url() -> str:
    """
    Determine the public/local customer URL for the shop QR code.
    Supports Stage 2/3 Firebase QR redirect or Cloudflare Tunnel if configured in config.json.
    """
    cfg = current_app.config.get("SANPRINT_CONFIG", {})
    if cfg.get("firebase_qr_redirect_url"):
        return cfg["firebase_qr_redirect_url"].strip()
    if cfg.get("public_tunnel_url"):
        return cfg["public_tunnel_url"].strip()
    port = cfg.get("port", 5000)
    lan_ip = get_lan_ip()
    if lan_ip and lan_ip != "127.0.0.1":
        return f"http://{lan_ip}:{port}"
    return cfg.get("server_url", f"http://localhost:{port}")


@admin_bp.route("/login", methods=["GET", "POST"])
def login_page():
    """
    Render login or first-run password setup page.
    On first run (`admin_password_hash` is empty), allows the shopkeeper to set and hash their password.
    """
    settings = database.get_settings()
    setup_mode = not bool(settings.get("admin_password_hash"))
    error = None

    if request.method == "POST":
        password = (request.form.get("password") or "").strip()
        if setup_mode:
            confirm = (request.form.get("confirm_password") or "").strip()
            if len(password) < 4:
                error = "Please choose a password with at least 4 characters."
            elif password != confirm:
                error = "Passwords do not match. Please re-enter."
            else:
                pw_hash = generate_password_hash(password)
                database.update_settings({"admin_password_hash": pw_hash})
                session["sanprint_admin_logged_in"] = True
                session.permanent = True
                logger.info("First-time admin password configured successfully.")
                return redirect(url_for("admin.dashboard"))
        else:
            if check_password_hash(settings["admin_password_hash"], password):
                session["sanprint_admin_logged_in"] = True
                session.permanent = True
                return redirect(url_for("admin.dashboard"))
            else:
                error = "Invalid password. Please try again."

    return render_template(
        "admin_login.html",
        settings=settings,
        setup_mode=setup_mode,
        error=error,
    )


@admin_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear admin session."""
    session.pop("sanprint_admin_logged_in", None)
    return redirect(url_for("admin.login_page"))


@admin_bp.route("", methods=["GET"])
@admin_bp.route("/", methods=["GET"])
@admin_login_required
def dashboard():
    """Render the desktop-first Shopkeeper Dashboard."""
    database.cleanup_expired_files()
    settings = database.get_settings()
    rates = database.get_pricing()
    customer_url = get_customer_entry_url()
    return render_template(
        "admin.html",
        settings=settings,
        rates=rates,
        customer_url=customer_url,
    )


@admin_bp.route("/qr.png", methods=["GET"])
@admin_login_required
def shop_qr_code():
    """Generate a crisp PNG QR code pointing to the shop's customer ordering URL."""
    target_url = request.args.get("url") or get_customer_entry_url()
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@admin_bp.route("/api/queue", methods=["GET"])
@admin_login_required
def api_live_queue():
    """Return active live order queue ordered FIFO + shop open status."""
    orders = database.list_live_queue()
    settings = database.get_settings()
    return jsonify(
        {
            "ok": True,
            "orders": orders,
            "shop": {
                "shop_name": settings["shop_name"],
                "is_open": settings["is_open"],
                "shop_upi_id": settings["shop_upi_id"],
                "shop_phone": settings["shop_phone"],
            },
            "customer_url": get_customer_entry_url(),
        }
    )


@admin_bp.route("/api/orders/<order_id>", methods=["GET"])
@admin_login_required
def api_order_detail(order_id: str):
    """Fetch complete details for a single order."""
    order = database.get_order_by_id(order_id)
    if not order:
        return jsonify({"ok": False, "error": "Order not found."}), 404
    return jsonify({"ok": True, "order": order})


@admin_bp.route("/api/orders/<order_id>/status", methods=["POST"])
@admin_login_required
def api_update_order_status(order_id: str):
    """
    Transition order status or confirm payment:
    - Confirm payment (UPI or Cash received)
    - Start printing
    - Mark ready
    - Mark completed
    - Cancel with reason
    """
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status")
    payment_status = payload.get("payment_status")
    payment_method = payload.get("payment_method")
    cancel_reason = payload.get("cancel_reason")

    if new_status and new_status not in database.VALID_STATUSES:
        return jsonify({"ok": False, "error": f"Invalid status '{new_status}'."}), 400

    updated = database.update_order_status(
        order_id=order_id,
        new_status=new_status,
        payment_status=payment_status,
        payment_method=payment_method,
        cancel_reason=cancel_reason,
    )
    if not updated:
        return jsonify({"ok": False, "error": "Order not found."}), 404
    return jsonify({"ok": True, "order": updated})


@admin_bp.route("/files/<file_id>/view", methods=["GET"])
@admin_login_required
def view_file(file_id: str):
    """Stream uploaded file inline for preview or browser printing."""
    fmeta = database.get_uploaded_file(file_id)
    if not fmeta or fmeta.get("deleted_file"):
        return "File not found or has been auto-deleted per retention policy.", 404
    fpath = os.path.join(database.UPLOADS_DIR, fmeta["stored_name"])
    if not os.path.exists(fpath):
        return "File no longer exists on disk.", 404
    return send_from_directory(
        database.UPLOADS_DIR,
        fmeta["stored_name"],
        as_attachment=False,
        download_name=fmeta["original_name"],
    )


@admin_bp.route("/files/<file_id>/download", methods=["GET"])
@admin_login_required
def download_file(file_id: str):
    """Download uploaded file with its original sanitized filename."""
    fmeta = database.get_uploaded_file(file_id)
    if not fmeta or fmeta.get("deleted_file"):
        return "File not found or has been auto-deleted per retention policy.", 404
    fpath = os.path.join(database.UPLOADS_DIR, fmeta["stored_name"])
    if not os.path.exists(fpath):
        return "File no longer exists on disk.", 404
    return send_from_directory(
        database.UPLOADS_DIR,
        fmeta["stored_name"],
        as_attachment=True,
        download_name=fmeta["original_name"],
    )


@admin_bp.route("/files/<file_id>/print-view", methods=["GET"])
@admin_login_required
def print_view_file(file_id: str):
    """
    Open a dedicated browser print page that embeds the PDF or image
    and automatically invokes window.print().
    """
    fmeta = database.get_uploaded_file(file_id)
    if not fmeta or fmeta.get("deleted_file"):
        return "File not found or has been auto-deleted.", 404
    return render_template("print_file.html", file=fmeta)


@admin_bp.route("/api/files/<file_id>/open-local", methods=["POST"])
@admin_login_required
def api_open_file_in_windows(file_id: str):
    """
    Open the uploaded file directly in the default Windows application on the shop PC
    (e.g., Adobe Reader, Microsoft Word, Windows Photos) or trigger Windows shell open/print.
    """
    fmeta = database.get_uploaded_file(file_id)
    if not fmeta or fmeta.get("deleted_file"):
        return jsonify({"ok": False, "error": "File not found on disk."}), 404
    fpath = os.path.join(database.UPLOADS_DIR, fmeta["stored_name"])
    if not os.path.exists(fpath):
        return jsonify({"ok": False, "error": "Physical file is missing from uploads folder."}), 404

    payload = request.get_json(silent=True) or {}
    operation = "print" if payload.get("action") == "print" else "open"
    try:
        if hasattr(os, "startfile"):
            try:
                os.startfile(fpath, operation)
            except OSError:
                # Fallback to standard 'open' if no 'print' verb is registered for the extension
                os.startfile(fpath)
            return jsonify(
                {
                    "ok": True,
                    "message": f"Opened '{fmeta['original_name']}' ({operation}) on the shop PC.",
                }
            )
        return jsonify({"ok": False, "error": "os.startfile is only supported on Windows."}), 400
    except Exception as exc:
        logger.exception("Error launching file on Windows: %s", exc)
        return jsonify({"ok": False, "error": str(exc)}), 500


@admin_bp.route("/api/pricing", methods=["GET", "POST"])
@admin_login_required
def api_pricing_settings():
    """Read or update pricing rates (applies immediately to all new orders)."""
    if request.method == "GET":
        return jsonify({"ok": True, "pricing": database.get_pricing()})

    payload = request.get_json(silent=True) or {}
    try:
        updated = database.update_pricing(payload)
        return jsonify({"ok": True, "pricing": updated})
    except (TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": f"Invalid numeric pricing value: {exc}"}), 400


@admin_bp.route("/api/settings", methods=["GET", "POST"])
@admin_login_required
def api_shop_settings():
    """Read or update shop settings (name, UPI ID, phone, Open/Closed toggle, retention days, password)."""
    if request.method == "GET":
        s = database.get_settings()
        s.pop("admin_password_hash", None)
        return jsonify({"ok": True, "settings": s, "customer_url": get_customer_entry_url()})

    payload = request.get_json(silent=True) or {}
    updates = {}

    if "shop_name" in payload:
        name = str(payload["shop_name"]).strip()
        if not name:
            return jsonify({"ok": False, "error": "Shop name cannot be empty."}), 400
        updates["shop_name"] = name[:100]

    if "shop_upi_id" in payload:
        upi = str(payload["shop_upi_id"]).strip()
        if not upi or "@" not in upi:
            return jsonify({"ok": False, "error": "Please enter a valid UPI ID (e.g., shopname@upi)."}), 400
        updates["shop_upi_id"] = upi[:100]

    if "shop_phone" in payload:
        updates["shop_phone"] = str(payload["shop_phone"]).strip()[:40]

    if "shop_address" in payload:
        updates["shop_address"] = str(payload["shop_address"]).strip()[:150]

    if "is_open" in payload:
        updates["is_open"] = bool(payload["is_open"])

    if "closed_message" in payload:
        updates["closed_message"] = str(payload["closed_message"]).strip()[:300]

    if "retention_days" in payload:
        try:
            rdays = max(1, min(365, int(payload["retention_days"])))
            updates["retention_days"] = str(rdays)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "File retention days must be an integer between 1 and 365."}), 400

    if payload.get("new_password"):
        new_pw = str(payload["new_password"]).strip()
        if len(new_pw) < 4:
            return jsonify({"ok": False, "error": "New password must be at least 4 characters."}), 400
        updates["admin_password_hash"] = generate_password_hash(new_pw)

    database.update_settings(updates)
    deleted_files = database.cleanup_expired_files()
    s = database.get_settings()
    s.pop("admin_password_hash", None)
    return jsonify({"ok": True, "settings": s, "deleted_expired_files": deleted_files})


@admin_bp.route("/api/history", methods=["GET"])
@admin_login_required
def api_history_and_reports():
    """Return filtered order history, daily summary, and 7-day chart dataset."""
    date_from = request.args.get("date_from") or None
    date_to = request.args.get("date_to") or None
    status = request.args.get("status") or None
    payment_method = request.args.get("payment_method") or None
    search = request.args.get("search") or None

    data = database.query_history_and_reports(
        date_from=date_from,
        date_to=date_to,
        status=status,
        payment_method=payment_method,
        search=search,
    )
    return jsonify({"ok": True, **data})


@admin_bp.route("/api/customers", methods=["GET"])
@admin_login_required
def api_customers():
    """Return customer directory with order counts and total spend."""
    search = request.args.get("search") or None
    customers = database.list_customers(search=search)
    return jsonify({"ok": True, "customers": customers})
