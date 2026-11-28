"""
Customer-facing routes for SanPrint.
Handles mobile-first ordering flow, file upload with PDF page counting,
server-side live price calculation, UPI deep-link generation, and live order confirmation.
"""
import os
import re
import time
import uuid
import urllib.parse
import logging
from collections import defaultdict
from typing import Dict, List

from flask import (
    Blueprint,
    current_app,
    jsonify,
    render_template,
    request,
    abort,
)
from werkzeug.utils import secure_filename
from pypdf import PdfReader

import database
import pricing

logger = logging.getLogger("sanprint.customer")

customer_bp = Blueprint("customer", __name__)

# Simple in-memory sliding-window rate limiter per IP
_upload_timestamps: Dict[str, List[float]] = defaultdict(list)
_order_timestamps: Dict[str, List[float]] = defaultdict(list)


def _check_rate_limit(bucket: Dict[str, List[float]], ip: str, limit_per_minute: int) -> bool:
    """Return True if request is within limit, False if rate-limited."""
    now = time.time()
    window_start = now - 60.0
    timestamps = [t for t in bucket[ip] if t > window_start]
    bucket[ip] = timestamps
    if len(timestamps) >= limit_per_minute:
        return False
    bucket[ip].append(now)
    return True


def _count_file_pages(file_path: str, ext: str) -> int:
    """
    Detect page count for uploaded files:
    - PDF: exact page count via pypdf.PdfReader
    - Images (JPG, JPEG, PNG): 1 page
    - Word documents (DOC, DOCX): inspect docProps/app.xml if DOCX zip, else default 1
    """
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        try:
            reader = PdfReader(file_path)
            return max(1, len(reader.pages))
        except Exception as exc:
            logger.warning("Failed to count PDF pages for %s: %s", file_path, exc)
            return 1
    elif ext == "docx":
        try:
            import zipfile
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(file_path, "r") as zf:
                if "docProps/app.xml" in zf.namelist():
                    xml_content = zf.read("docProps/app.xml")
                    root = ET.fromstring(xml_content)
                    for elem in root.iter():
                        if elem.tag.endswith("Pages") and elem.text and elem.text.isdigit():
                            return max(1, int(elem.text))
        except Exception:
            pass
        return 1
    return 1


def build_upi_deep_link(upi_id: str, shop_name: str, amount: float, order_number: str) -> str:
    """Build standard UPI deep link (upi://pay) compatible with GPay, PhonePe, Paytm, BHIM."""
    params = {
        "pa": (upi_id or "sanprint@upi").strip(),
        "pn": (shop_name or "SanPrint").strip(),
        "am": f"{float(amount):.2f}",
        "cu": "INR",
        "tn": f"Order {order_number}",
        "tr": order_number,
    }
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    return f"upi://pay?{query}"


@customer_bp.route("/", methods=["GET"])
def index():
    """Render the mobile-first customer ordering page."""
    settings = database.get_settings()
    rates = database.get_pricing()
    cfg = current_app.config.get("SANPRINT_CONFIG", {})
    return render_template(
        "customer.html",
        settings=settings,
        rates=rates,
        max_file_size_mb=cfg.get("max_file_size_mb", 25),
        max_files_per_order=cfg.get("max_files_per_order", 15),
    )


@customer_bp.route("/order/<order_id>", methods=["GET"])
def order_confirmation_page(order_id: str):
    """
    Order confirmation and live status tracking page.
    Unguessable `order_id` ensures customers can only view their own order.
    """
    order = database.get_order_by_id(order_id)
    if not order:
        abort(404)
    settings = database.get_settings()
    upi_link = build_upi_deep_link(
        upi_id=settings["shop_upi_id"],
        shop_name=settings["shop_name"],
        amount=order["total_amount"],
        order_number=order["order_number"],
    )
    return render_template(
        "order_status.html",
        order=order,
        settings=settings,
        upi_link=upi_link,
    )


@customer_bp.route("/api/public/config", methods=["GET"])
def api_public_config():
    """Return public shop status and pricing rates for instant live calculation."""
    settings = database.get_settings()
    rates = database.get_pricing()
    cfg = current_app.config.get("SANPRINT_CONFIG", {})
    return jsonify(
        {
            "ok": True,
            "shop": {
                "shop_name": settings["shop_name"],
                "shop_upi_id": settings["shop_upi_id"],
                "shop_phone": settings["shop_phone"],
                "shop_address": settings["shop_address"],
                "is_open": settings["is_open"],
                "closed_message": settings["closed_message"],
            },
            "rates": rates,
            "limits": {
                "max_file_size_mb": cfg.get("max_file_size_mb", 25),
                "max_files_per_order": cfg.get("max_files_per_order", 15),
                "allowed_extensions": cfg.get(
                    "allowed_extensions", ["pdf", "jpg", "jpeg", "png", "doc", "docx"]
                ),
            },
        }
    )


@customer_bp.route("/api/upload", methods=["POST"])
def api_upload_file():
    """
    Upload a single file, validate type and size, store under a random UUID filename,
    count pages for PDFs/DOCX, and return metadata.
    """
    cfg = current_app.config.get("SANPRINT_CONFIG", {})
    client_ip = request.remote_addr or "127.0.0.1"
    upload_limit = int(cfg.get("rate_limit_upload_per_minute", 30))

    if not _check_rate_limit(_upload_timestamps, client_ip, upload_limit):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Too many file uploads in a short time. Please wait a minute and try again.",
                }
            ),
            429,
        )

    settings = database.get_settings()
    if not settings["is_open"]:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": settings["closed_message"] or "The print shop is currently closed.",
                }
            ),
            403,
        )

    if "file" not in request.files:
        return jsonify({"ok": False, "error": "No file found in the upload request."}), 400

    uploaded = request.files["file"]
    if not uploaded or not uploaded.filename:
        return jsonify({"ok": False, "error": "Please select a valid file to upload."}), 400

    raw_filename = uploaded.filename.strip()
    clean_name = secure_filename(raw_filename)
    if not clean_name:
        clean_name = "document"

    ext = os.path.splitext(raw_filename)[1].lower().lstrip(".")
    allowed_exts = [
        e.lower()
        for e in cfg.get("allowed_extensions", ["pdf", "jpg", "jpeg", "png", "doc", "docx"])
    ]
    if ext not in allowed_exts:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"Unsupported file type '.{ext}'. Allowed formats: PDF, JPG, PNG, DOC, DOCX.",
                }
            ),
            400,
        )

    max_mb = float(cfg.get("max_file_size_mb", 25))
    max_bytes = int(max_mb * 1024 * 1024)

    file_id = uuid.uuid4().hex
    stored_name = f"{file_id}.{ext}"
    save_path = os.path.join(database.UPLOADS_DIR, stored_name)

    try:
        uploaded.save(save_path)
        size_bytes = os.path.getsize(save_path)
        if size_bytes <= 0:
            os.remove(save_path)
            return jsonify({"ok": False, "error": "The uploaded file is empty (0 bytes)."}), 400
        if size_bytes > max_bytes:
            os.remove(save_path)
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"File exceeds the {max_mb:.0f} MB maximum limit.",
                    }
                ),
                400,
            )

        page_count = _count_file_pages(save_path, ext)
        mime_type = uploaded.mimetype or "application/octet-stream"

        # Preserve readable display name while sanitizing dangerous characters
        display_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(raw_filename))[:140]
        database.register_uploaded_file(
            file_id=file_id,
            original_name=display_name,
            stored_name=stored_name,
            ext=ext,
            mime_type=mime_type,
            size_bytes=size_bytes,
            page_count=page_count,
        )

        return jsonify(
            {
                "ok": True,
                "file": {
                    "file_id": file_id,
                    "original_name": display_name,
                    "ext": ext,
                    "size_bytes": size_bytes,
                    "page_count": page_count,
                },
            }
        )
    except Exception as exc:
        logger.exception("Error saving uploaded file: %s", exc)
        if os.path.exists(save_path):
            try:
                os.remove(save_path)
            except OSError:
                pass
        return jsonify({"ok": False, "error": "Could not process the uploaded file."}), 500


@customer_bp.route("/api/calculate-price", methods=["POST"])
def api_calculate_price():
    """Server-side price calculation verification endpoint."""
    payload = request.get_json(silent=True) or {}
    raw_items = payload.get("items") or []
    rates = database.get_pricing()

    verified_items = []
    for item in raw_items:
        fid = (item.get("file_id") or "").strip()
        frecord = database.get_uploaded_file(fid) if fid else None
        pages = frecord["page_count"] if frecord else max(1, int(item.get("page_count", 1) or 1))
        name = frecord["original_name"] if frecord else item.get("original_name", "Document")
        verified_items.append(
            {
                "file_id": fid,
                "original_name": name,
                "page_count": pages,
                "copies": item.get("copies", 1),
                "color_mode": item.get("color_mode", "bw"),
                "sides": item.get("sides", "single"),
                "paper_size": item.get("paper_size", "A4"),
                "note": item.get("note", ""),
            }
        )

    result = pricing.calculate_order_pricing(verified_items, rates)
    return jsonify({"ok": True, "pricing": result, "rates": rates})


@customer_bp.route("/api/orders", methods=["POST"])
def api_create_order():
    """
    Validate customer details, recalculate all prices strictly on the server from stored file page counts,
    and atomically create the order in SQLite.
    """
    cfg = current_app.config.get("SANPRINT_CONFIG", {})
    client_ip = request.remote_addr or "127.0.0.1"
    order_limit = int(cfg.get("rate_limit_order_per_minute", 10))

    if not _check_rate_limit(_order_timestamps, client_ip, order_limit):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Too many order submissions. Please wait a minute before placing another order.",
                }
            ),
            429,
        )

    settings = database.get_settings()
    if not settings["is_open"]:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": settings["closed_message"] or "The shop is currently closed for online orders.",
                }
            ),
            403,
        )

    payload = request.get_json(silent=True) or {}
    customer_name = (payload.get("customer_name") or "").strip()
    customer_mobile = re.sub(r"[\s\-()]", "", (payload.get("customer_mobile") or "").strip())
    payment_method = (payload.get("payment_method") or "UPI").strip()
    raw_items = payload.get("items") or []

    if len(customer_name) < 2 or len(customer_name) > 80:
        return jsonify({"ok": False, "error": "Please enter your name (2 to 80 characters)."}), 400

    if not re.match(r"^\+?\d{10,15}$", customer_mobile):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Please enter a valid 10-digit mobile number.",
                }
            ),
            400,
        )

    max_files = int(cfg.get("max_files_per_order", 15))
    if not raw_items or not isinstance(raw_items, list):
        return jsonify({"ok": False, "error": "Please upload at least one file to print."}), 400
    if len(raw_items) > max_files:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"You can include at most {max_files} files in a single order.",
                }
            ),
            400,
        )

    file_records = {}
    verified_items = []
    for idx, item in enumerate(raw_items, start=1):
        fid = (item.get("file_id") or "").strip()
        if not fid:
            return jsonify({"ok": False, "error": f"Item #{idx} is missing a valid file ID."}), 400
        fmeta = database.get_uploaded_file(fid)
        if not fmeta or fmeta.get("deleted_file"):
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"Uploaded file for item #{idx} was not found or expired. Please re-upload.",
                    }
                ),
                400,
            )

        try:
            copies = int(item.get("copies", 1))
        except (TypeError, ValueError):
            copies = 1
        if copies < 1 or copies > 500:
            return (
                jsonify({"ok": False, "error": f"Copies for '{fmeta['original_name']}' must be between 1 and 500."}),
                400,
            )

        file_records[fid] = fmeta
        verified_items.append(
            {
                "file_id": fid,
                "original_name": fmeta["original_name"],
                "page_count": fmeta["page_count"],
                "copies": copies,
                "color_mode": item.get("color_mode", "bw"),
                "sides": item.get("sides", "single"),
                "paper_size": item.get("paper_size", "A4"),
                "note": item.get("note", ""),
            }
        )

    rates = database.get_pricing()
    pricing_result = pricing.calculate_order_pricing(verified_items, rates)

    try:
        order = database.create_order_atomic(
            customer_name=customer_name,
            customer_mobile=customer_mobile,
            payment_method=payment_method,
            pricing_result=pricing_result,
            file_records=file_records,
        )
        upi_link = build_upi_deep_link(
            upi_id=settings["shop_upi_id"],
            shop_name=settings["shop_name"],
            amount=order["total_amount"],
            order_number=order["order_number"],
        )
        return jsonify(
            {
                "ok": True,
                "order": order,
                "upi_link": upi_link,
                "redirect_url": f"/order/{order['order_id']}",
            }
        )
    except Exception as exc:
        logger.exception("Failed to create order: %s", exc)
        return jsonify({"ok": False, "error": "Could not save your order. Please try again."}), 500


@customer_bp.route("/api/orders/<order_id>/status", methods=["GET"])
def api_order_status(order_id: str):
    """Live order polling endpoint for the customer confirmation page."""
    order = database.get_order_by_id(order_id)
    if not order:
        return jsonify({"ok": False, "error": "Order not found."}), 404
    settings = database.get_settings()
    upi_link = build_upi_deep_link(
        upi_id=settings["shop_upi_id"],
        shop_name=settings["shop_name"],
        amount=order["total_amount"],
        order_number=order["order_number"],
    )
    return jsonify(
        {
            "ok": True,
            "order": {
                "order_id": order["order_id"],
                "order_number": order["order_number"],
                "token_number": order["token_number"],
                "customer_name": order["customer_name"],
                "status": order["status"],
                "payment_method": order["payment_method"],
                "payment_status": order["payment_status"],
                "total_amount": order["total_amount"],
                "total_pages": order["total_pages"],
                "cancel_reason": order["cancel_reason"],
                "created_at": order["created_at"],
                "updated_at": order["updated_at"],
                "items": [
                    {
                        "original_name": it["original_name"],
                        "page_count": it["page_count"],
                        "copies": it["copies"],
                        "color_mode": it["color_mode"],
                        "sides": it["sides"],
                        "paper_size": it["paper_size"],
                        "line_total": it["line_total"],
                    }
                    for it in order["items"]
                ],
            },
            "upi_link": upi_link,
            "shop_name": settings["shop_name"],
            "shop_phone": settings["shop_phone"],
        }
    )
