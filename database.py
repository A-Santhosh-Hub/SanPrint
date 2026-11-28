"""
SQLite Database module for SanPrint.
Handles schema creation, default seeding, atomic order transactions,
daily token generation, file cleanup, and dashboard queries.
"""
import os
import sqlite3
import uuid
import datetime
import logging
from contextlib import contextmanager
from typing import Dict, Any, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "sanprint.db")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")

logger = logging.getLogger("sanprint.database")


def get_connection() -> sqlite3.Connection:
    """Create a SQLite connection with Row factory and WAL mode for concurrency."""
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def transaction():
    """Transactional context manager so orders and updates are never half-saved."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


DEFAULT_SETTINGS = {
    "shop_name": "SanPrint Digital Press",
    "shop_upi_id": "sanprint@upi",
    "shop_phone": "+91 98765 43210",
    "shop_address": "Counter 1, Main Market Road",
    "is_open": "1",
    "closed_message": "We are currently closed for new online orders. Please visit the counter during working hours (9:00 AM – 9:00 PM).",
    "retention_days": "7",
    "admin_password_hash": "",  # Empty on first run -> prompts first-time setup
}

DEFAULT_PRICING = {
    "rate_bw": "2.00",
    "rate_color": "10.00",
    "double_sided_discount": "0.50",
    "multiplier_a4": "1.00",
    "multiplier_a3": "2.00",
    "multiplier_a5": "0.75",
    "min_order_charge": "5.00",
}


def init_db() -> None:
    """Create all tables and seed default pricing and shop settings."""
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    with transaction() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pricing (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS uploaded_files (
                file_id TEXT PRIMARY KEY,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                ext TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 1,
                order_id TEXT,
                created_at TEXT NOT NULL,
                deleted_file INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                order_count INTEGER NOT NULL DEFAULT 0,
                total_spent REAL NOT NULL DEFAULT 0.0,
                first_seen_at TEXT NOT NULL,
                last_order_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                order_number TEXT UNIQUE NOT NULL,
                token_number INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                customer_mobile TEXT NOT NULL,
                subtotal REAL NOT NULL,
                min_charge_adjustment REAL NOT NULL DEFAULT 0.0,
                total_amount REAL NOT NULL,
                total_pages INTEGER NOT NULL DEFAULT 1,
                total_sheets INTEGER NOT NULL DEFAULT 1,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'Pending',
                status TEXT NOT NULL DEFAULT 'Received',
                cancel_reason TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                file_id TEXT NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                copies INTEGER NOT NULL DEFAULT 1,
                color_mode TEXT NOT NULL DEFAULT 'bw',
                sides TEXT NOT NULL DEFAULT 'single',
                paper_size TEXT NOT NULL DEFAULT 'A4',
                unit_rate REAL NOT NULL,
                total_pages INTEGER NOT NULL,
                total_sheets INTEGER NOT NULL,
                line_total REAL NOT NULL,
                note TEXT DEFAULT '',
                FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
            CREATE INDEX IF NOT EXISTS idx_orders_mobile ON orders(customer_mobile);
            CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
            """
        )

        now = datetime.datetime.now().isoformat(timespec="seconds")
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, str(v), now),
            )
        for k, v in DEFAULT_PRICING.items():
            conn.execute(
                "INSERT OR IGNORE INTO pricing (key, value, updated_at) VALUES (?, ?, ?)",
                (k, str(v), now),
            )


def get_settings() -> Dict[str, Any]:
    """Return shop settings dictionary."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        return {
            "shop_name": data.get("shop_name", DEFAULT_SETTINGS["shop_name"]),
            "shop_upi_id": data.get("shop_upi_id", DEFAULT_SETTINGS["shop_upi_id"]),
            "shop_phone": data.get("shop_phone", DEFAULT_SETTINGS["shop_phone"]),
            "shop_address": data.get("shop_address", DEFAULT_SETTINGS["shop_address"]),
            "is_open": data.get("is_open", "1") == "1",
            "closed_message": data.get("closed_message", DEFAULT_SETTINGS["closed_message"]),
            "retention_days": int(data.get("retention_days", 7) or 7),
            "admin_password_hash": data.get("admin_password_hash", ""),
        }
    finally:
        conn.close()


def update_settings(updates: Dict[str, Any]) -> None:
    """Update shop settings keys."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        for k, v in updates.items():
            if k in DEFAULT_SETTINGS:
                if k == "is_open":
                    val_str = "1" if bool(v) else "0"
                else:
                    val_str = str(v).strip()
                conn.execute(
                    "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, val_str, now),
                )


def get_pricing() -> Dict[str, float]:
    """Return current pricing configuration as floats."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT key, value FROM pricing").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        result = {}
        for k, default_val in DEFAULT_PRICING.items():
            try:
                result[k] = round(float(data.get(k, default_val)), 2)
            except (TypeError, ValueError):
                result[k] = round(float(default_val), 2)
        return result
    finally:
        conn.close()


def update_pricing(updates: Dict[str, Any]) -> Dict[str, float]:
    """Validate and update per-page rates and multipliers."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        for k in DEFAULT_PRICING:
            if k in updates:
                val = max(0.0, round(float(updates[k]), 2))
                conn.execute(
                    "INSERT INTO pricing (key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, f"{val:.2f}", now),
                )
    return get_pricing()


def register_uploaded_file(
    file_id: str,
    original_name: str,
    stored_name: str,
    ext: str,
    mime_type: str,
    size_bytes: int,
    page_count: int,
) -> None:
    """Save metadata for a newly uploaded temporary file."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO uploaded_files
            (file_id, original_name, stored_name, ext, mime_type, size_bytes, page_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (file_id, original_name, stored_name, ext, mime_type, size_bytes, page_count, now),
        )


def get_uploaded_file(file_id: str) -> Optional[Dict[str, Any]]:
    """Lookup an uploaded file by its random UUID."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM uploaded_files WHERE file_id = ?", (file_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_order_atomic(
    customer_name: str,
    customer_mobile: str,
    payment_method: str,
    pricing_result: Dict[str, Any],
    file_records: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Create a new order inside an atomic SQLite transaction.
    - Generates an unguessable `order_id` for customer status tracking.
    - Generates a readable `order_number` (e.g. SP-20261127-001) and daily resetting `token_number` (#1, #2...).
    - Links all uploaded files and updates customer statistics.
    """
    now_dt = datetime.datetime.now()
    now_iso = now_dt.isoformat(timespec="seconds")
    today_str = now_dt.strftime("%Y-%m-%d")
    compact_date = now_dt.strftime("%Y%m%d")

    order_id = uuid.uuid4().hex
    payment_method_clean = "UPI" if str(payment_method).upper() == "UPI" else "Cash"

    with transaction() as conn:
        # Compute daily token number (resets every day starting at 1)
        row = conn.execute(
            "SELECT COALESCE(MAX(token_number), 0) AS max_token FROM orders WHERE order_date = ?",
            (today_str,),
        ).fetchone()
        token_number = int(row["max_token"]) + 1
        order_number = f"SP-{compact_date}-{token_number:03d}"

        # Handle collision if any manual rows exist
        while conn.execute(
            "SELECT 1 FROM orders WHERE order_number = ?", (order_number,)
        ).fetchone():
            token_number += 1
            order_number = f"SP-{compact_date}-{token_number:03d}"

        conn.execute(
            """
            INSERT INTO orders (
                order_id, order_number, token_number, order_date,
                customer_name, customer_mobile,
                subtotal, min_charge_adjustment, total_amount,
                total_pages, total_sheets,
                payment_method, payment_status, status, cancel_reason,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', 'Received', '', ?, ?)
            """,
            (
                order_id,
                order_number,
                token_number,
                today_str,
                customer_name,
                customer_mobile,
                pricing_result["subtotal"],
                pricing_result["min_charge_adjustment"],
                pricing_result["total_amount"],
                pricing_result["total_pages"],
                pricing_result["total_sheets"],
                payment_method_clean,
                now_iso,
                now_iso,
            ),
        )

        for calc_item in pricing_result["items"]:
            fid = calc_item["file_id"]
            fmeta = file_records[fid]
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, file_id, original_name, stored_name,
                    size_bytes, page_count, copies, color_mode, sides,
                    paper_size, unit_rate, total_pages, total_sheets,
                    line_total, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    fid,
                    fmeta["original_name"],
                    fmeta["stored_name"],
                    fmeta["size_bytes"],
                    fmeta["page_count"],
                    calc_item["copies"],
                    calc_item["color_mode"],
                    calc_item["sides"],
                    calc_item["paper_size"],
                    calc_item["unit_rate_per_page"],
                    calc_item["total_pages"],
                    calc_item["total_sheets"],
                    calc_item["line_total"],
                    calc_item.get("note", ""),
                ),
            )
            conn.execute(
                "UPDATE uploaded_files SET order_id = ? WHERE file_id = ?",
                (order_id, fid),
            )

        # Upsert into customers directory
        existing_cust = conn.execute(
            "SELECT id FROM customers WHERE mobile = ?", (customer_mobile,)
        ).fetchone()
        if existing_cust:
            conn.execute(
                """
                UPDATE customers
                SET name = ?,
                    order_count = order_count + 1,
                    total_spent = ROUND(total_spent + ?, 2),
                    last_order_at = ?
                WHERE mobile = ?
                """,
                (customer_name, pricing_result["total_amount"], now_iso, customer_mobile),
            )
        else:
            conn.execute(
                """
                INSERT INTO customers (mobile, name, order_count, total_spent, first_seen_at, last_order_at)
                VALUES (?, ?, 1, ?, ?, ?)
                """,
                (customer_mobile, customer_name, pricing_result["total_amount"], now_iso, now_iso),
            )

    return get_order_by_id(order_id)


def get_order_by_id(order_id: str) -> Optional[Dict[str, Any]]:
    """Fetch complete order with its items by `order_id`."""
    conn = get_connection()
    try:
        order_row = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        if not order_row:
            return None
        order = dict(order_row)
        items_rows = conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (order_id,),
        ).fetchall()
        order["items"] = [dict(r) for r in items_rows]
        return order
    finally:
        conn.close()


def list_live_queue() -> List[Dict[str, Any]]:
    """
    Fetch active orders for the live queue ordered by arrival (FIFO: created_at ASC).
    Includes orders from today or any active/in-progress orders.
    """
    conn = get_connection()
    try:
        today_str = datetime.datetime.now().strftime("%Y-%m-%d")
        rows = conn.execute(
            """
            SELECT * FROM orders
            WHERE status IN ('Received', 'Payment confirmed', 'Printing', 'Ready for pickup')
               OR order_date = ?
            ORDER BY
                CASE WHEN status IN ('Completed', 'Cancelled') THEN 1 ELSE 0 END ASC,
                created_at ASC
            """,
            (today_str,),
        ).fetchall()

        orders = []
        for r in rows:
            o = dict(r)
            item_rows = conn.execute(
                "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
                (o["order_id"],),
            ).fetchall()
            o["items"] = [dict(ir) for ir in item_rows]
            orders.append(o)
        return orders
    finally:
        conn.close()


VALID_STATUSES = [
    "Received",
    "Payment confirmed",
    "Printing",
    "Ready for pickup",
    "Completed",
    "Cancelled",
]


def update_order_status(
    order_id: str,
    new_status: Optional[str] = None,
    payment_status: Optional[str] = None,
    payment_method: Optional[str] = None,
    cancel_reason: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update order workflow status and/or payment confirmation."""
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        if not row:
            return None

        curr_status = row["status"]
        curr_pay_status = row["payment_status"]
        curr_pay_method = row["payment_method"]
        curr_cancel = row["cancel_reason"] or ""

        if new_status and new_status in VALID_STATUSES:
            curr_status = new_status
            if new_status == "Payment confirmed":
                curr_pay_status = "Paid"
        if payment_status in ("Pending", "Paid"):
            curr_pay_status = payment_status
            if payment_status == "Paid" and curr_status == "Received":
                curr_status = "Payment confirmed"
        if payment_method in ("UPI", "Cash"):
            curr_pay_method = payment_method
        if cancel_reason is not None:
            curr_cancel = cancel_reason.strip()[:300]

        conn.execute(
            """
            UPDATE orders
            SET status = ?, payment_status = ?, payment_method = ?, cancel_reason = ?, updated_at = ?
            WHERE order_id = ?
            """,
            (curr_status, curr_pay_status, curr_pay_method, curr_cancel, now_iso, order_id),
        )
    return get_order_by_id(order_id)


def query_history_and_reports(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
    payment_method: Optional[str] = None,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Searchable, filterable order history + daily summary + 7-day trend chart data.
    """
    conn = get_connection()
    try:
        clauses = ["1=1"]
        params: List[Any] = []

        if date_from:
            clauses.append("order_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("order_date <= ?")
            params.append(date_to)
        if status and status != "ALL":
            clauses.append("status = ?")
            params.append(status)
        if payment_method and payment_method != "ALL":
            clauses.append("payment_method = ?")
            params.append(payment_method)
        if search:
            q = f"%{search.strip()}%"
            clauses.append(
                "(customer_name LIKE ? OR customer_mobile LIKE ? OR order_number LIKE ? OR CAST(token_number AS TEXT) LIKE ?)"
            )
            params.extend([q, q, q, q])

        where_sql = " AND ".join(clauses)
        rows = conn.execute(
            f"SELECT * FROM orders WHERE {where_sql} ORDER BY created_at DESC LIMIT 300",
            params,
        ).fetchall()

        orders = []
        for r in rows:
            o = dict(r)
            item_rows = conn.execute(
                "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
                (o["order_id"],),
            ).fetchall()
            o["items"] = [dict(ir) for ir in item_rows]
            orders.append(o)

        # Daily summary for today (or selected date_to / date_from if single day)
        summary_date = date_from if (date_from and date_from == date_to) else datetime.datetime.now().strftime("%Y-%m-%d")
        day_rows = conn.execute(
            "SELECT * FROM orders WHERE order_date = ?", (summary_date,)
        ).fetchall()

        total_orders = len(day_rows)
        valid_day_rows = [r for r in day_rows if r["status"] != "Cancelled"]
        pages_printed = sum(int(r["total_pages"]) for r in valid_day_rows)
        revenue = round(sum(float(r["total_amount"]) for r in valid_day_rows), 2)
        cash_revenue = round(
            sum(float(r["total_amount"]) for r in valid_day_rows if r["payment_method"] == "Cash"), 2
        )
        upi_revenue = round(
            sum(float(r["total_amount"]) for r in valid_day_rows if r["payment_method"] == "UPI"), 2
        )
        cash_count = sum(1 for r in valid_day_rows if r["payment_method"] == "Cash")
        upi_count = sum(1 for r in valid_day_rows if r["payment_method"] == "UPI")

        # Last 7 days chart
        today_dt = datetime.date.today()
        chart_days = []
        for i in range(6, -1, -1):
            d_str = (today_dt - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
            label = (today_dt - datetime.timedelta(days=i)).strftime("%d %b")
            d_stat = conn.execute(
                """
                SELECT
                    COUNT(*) AS order_count,
                    COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END), 0) AS revenue,
                    COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN total_pages ELSE 0 END), 0) AS pages
                FROM orders
                WHERE order_date = ?
                """,
                (d_str,),
            ).fetchone()
            chart_days.append(
                {
                    "date": d_str,
                    "label": label,
                    "order_count": int(d_stat["order_count"]),
                    "revenue": round(float(d_stat["revenue"]), 2),
                    "pages": int(d_stat["pages"]),
                }
            )

        return {
            "orders": orders,
            "summary_date": summary_date,
            "daily_summary": {
                "total_orders": total_orders,
                "active_or_completed_orders": len(valid_day_rows),
                "pages_printed": pages_printed,
                "revenue": revenue,
                "cash_revenue": cash_revenue,
                "upi_revenue": upi_revenue,
                "cash_count": cash_count,
                "upi_count": upi_count,
            },
            "last_7_days": chart_days,
        }
    finally:
        conn.close()


def list_customers(search: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return customer list with order counts and total spent."""
    conn = get_connection()
    try:
        if search and search.strip():
            q = f"%{search.strip()}%"
            rows = conn.execute(
                """
                SELECT * FROM customers
                WHERE name LIKE ? OR mobile LIKE ?
                ORDER BY order_count DESC, last_order_at DESC
                """,
                (q, q),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM customers ORDER BY order_count DESC, last_order_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def cleanup_expired_files() -> int:
    """
    Auto-delete uploaded physical files older than `retention_days` from the `uploads` directory
    while preserving order history records in SQLite.
    """
    settings = get_settings()
    retention_days = max(1, int(settings.get("retention_days", 7)))
    cutoff_dt = datetime.datetime.now() - datetime.timedelta(days=retention_days)
    cutoff_iso = cutoff_dt.isoformat(timespec="seconds")

    deleted_count = 0
    conn = get_connection()
    try:
        old_files = conn.execute(
            "SELECT file_id, stored_name FROM uploaded_files WHERE created_at < ? AND deleted_file = 0",
            (cutoff_iso,),
        ).fetchall()
    finally:
        conn.close()

    for f in old_files:
        fpath = os.path.join(UPLOADS_DIR, f["stored_name"])
        try:
            if os.path.exists(fpath):
                os.remove(fpath)
            with transaction() as conn:
                conn.execute(
                    "UPDATE uploaded_files SET deleted_file = 1 WHERE file_id = ?",
                    (f["file_id"],),
                )
            deleted_count += 1
        except Exception as exc:
            logger.error("Failed to remove expired file %s: %s", fpath, exc)

    return deleted_count
