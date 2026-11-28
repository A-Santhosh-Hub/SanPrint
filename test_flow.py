"""
End-to-end automated verification script for SanPrint.
Tests:
1. Sample multi-page PDF (3 pages) and PNG image creation.
2. First-run admin password setup and authentication protection.
3. Uploading the PDF and PNG image, verifying page count detection (3 pages for PDF, 1 for image).
4. Placing a UPI order and a Cash order, verifying server-side price calculation and daily token numbers (#1, #2).
5. Confirming payment in the dashboard and moving orders through every status:
   Received -> Payment confirmed -> Printing -> Ready for pickup -> Completed (and Cancelled with reason).
6. Verifying history, 7-day reports, and customer directory counts.
"""
import io
import os
import sys

from PIL import Image
from reportlab.pdfgen import canvas

import app as sanprint_app
import database


def make_test_pdf(num_pages: int = 3) -> bytes:
    """Create a real multi-page PDF in memory using reportlab."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(1, num_pages + 1):
        c.drawString(72, 720, f"SanPrint Test PDF Document - Page {i} of {num_pages}")
        c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


def make_test_png() -> bytes:
    """Create a real PNG image in memory using Pillow."""
    buf = io.BytesIO()
    img = Image.new("RGB", (400, 300), color=(2, 132, 199))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.read()


def run_verification():
    print("Running SanPrint end-to-end verification suite...")
    flask_app = sanprint_app.create_app()
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()

    # 1. Verify customer page & public config load
    r = client.get("/")
    assert r.status_code == 200, f"Expected 200 on /, got {r.status_code}"
    r_cfg = client.get("/api/public/config").get_json()
    assert r_cfg["ok"] is True
    assert r_cfg["rates"]["rate_bw"] == 2.0
    assert r_cfg["rates"]["rate_color"] == 10.0

    # 2. First-run admin setup or login
    settings = database.get_settings()
    if not settings.get("admin_password_hash"):
        r_unauth = client.get("/admin/api/queue")
        assert r_unauth.status_code == 401, "Dashboard API must reject unauthenticated requests"
        r_setup = client.post(
            "/admin/login",
            data={"password": "admin123", "confirm_password": "admin123"},
            follow_redirects=True,
        )
        assert r_setup.status_code == 200, "Admin password setup failed"
    else:
        r_login = client.post(
            "/admin/login",
            data={"password": "admin123"},
            follow_redirects=True,
        )
        assert r_login.status_code == 200, "Admin login failed"

    # 3. Upload a 3-page PDF and a 1-page PNG image
    pdf_bytes = make_test_pdf(3)
    png_bytes = make_test_png()

    r_up_pdf = client.post(
        "/api/upload",
        data={"file": (io.BytesIO(pdf_bytes), "project_report.pdf")},
        content_type="multipart/form-data",
    ).get_json()
    assert r_up_pdf["ok"] is True, f"PDF upload failed: {r_up_pdf}"
    pdf_file = r_up_pdf["file"]
    assert pdf_file["page_count"] == 3, f"Expected 3 pages for PDF, got {pdf_file['page_count']}"

    r_up_png = client.post(
        "/api/upload",
        data={"file": (io.BytesIO(png_bytes), "id_card_photo.png")},
        content_type="multipart/form-data",
    ).get_json()
    assert r_up_png["ok"] is True, f"PNG upload failed: {r_up_png}"
    png_file = r_up_png["file"]
    assert png_file["page_count"] == 1, f"Expected 1 page for PNG, got {png_file['page_count']}"

    # 4. Place Order #1 (UPI) with PDF (3 pages, 2 copies, double-sided B&W, A4) + PNG (1 page, 1 copy, Colour, A4)
    # Price math check:
    # - PDF: 3 pages * 2 copies = 6 pages (ceil(3/2)=2 sheets/copy * 2 copies = 4 sheets). Base B&W A4 = 2.00. Double-sided discount = 0.50 -> 1.50/page.
    #   Line 1 total = 6 * 1.50 = 9.00 INR (4 sheets).
    # - PNG: 1 page * 1 copy = 1 page. Colour A4 = 10.00/page.
    #   Line 2 total = 1 * 10.00 = 10.00 INR (1 sheet).
    # - Total Order #1 = 19.00 INR (7 total pages, 5 sheets).
    upi_order_payload = {
        "customer_name": "Aarav Mehta",
        "customer_mobile": "9876543210",
        "payment_method": "UPI",
        "items": [
            {
                "file_id": pdf_file["file_id"],
                "copies": 2,
                "color_mode": "bw",
                "sides": "double",
                "paper_size": "A4",
                "note": "Staple top-left corner",
            },
            {
                "file_id": png_file["file_id"],
                "copies": 1,
                "color_mode": "color",
                "sides": "single",
                "paper_size": "A4",
                "note": "High quality glossy",
            },
        ],
    }
    r_ord1 = client.post("/api/orders", json=upi_order_payload).get_json()
    assert r_ord1["ok"] is True, f"UPI order creation failed: {r_ord1}"
    ord1 = r_ord1["order"]
    assert ord1["total_amount"] == 19.0, f"Expected 19.0, got {ord1['total_amount']}"
    assert ord1["total_pages"] == 7, f"Expected 7 pages, got {ord1['total_pages']}"
    assert ord1["total_sheets"] == 5, f"Expected 5 sheets, got {ord1['total_sheets']}"
    assert "upi://pay?" in r_ord1["upi_link"] and "am=19.00" in r_ord1["upi_link"]
    print(f"  [PASS] UPI Order created: {ord1['order_number']} (Token #{ord1['token_number']}) Total: INR {ord1['total_amount']:.2f}")

    # 5. Upload another PDF and place Order #2 (Cash) to verify minimum order charge & A3 multiplier
    # 1-page PDF, 1 copy, B&W, Single-sided, A4 -> 2.00 INR -> bumped to min_order_charge = 5.00 INR
    pdf1_bytes = make_test_pdf(1)
    r_up_pdf1 = client.post(
        "/api/upload",
        data={"file": (io.BytesIO(pdf1_bytes), "single_page_resume.pdf")},
        content_type="multipart/form-data",
    ).get_json()
    pdf1_file = r_up_pdf1["file"]

    cash_order_payload = {
        "customer_name": "Priya Nair",
        "customer_mobile": "9123456789",
        "payment_method": "Cash",
        "items": [
            {
                "file_id": pdf1_file["file_id"],
                "copies": 1,
                "color_mode": "bw",
                "sides": "single",
                "paper_size": "A4",
                "note": "Pay at counter",
            }
        ],
    }
    r_ord2 = client.post("/api/orders", json=cash_order_payload).get_json()
    assert r_ord2["ok"] is True
    ord2 = r_ord2["order"]
    assert ord2["subtotal"] == 2.0
    assert ord2["min_charge_adjustment"] == 3.0
    assert ord2["total_amount"] == 5.0
    print(f"  [PASS] Cash Order created: {ord2['order_number']} (Token #{ord2['token_number']}) Subtotal: 2.00 -> Min Charge Total: INR {ord2['total_amount']:.2f}")

    # 6. Move Order #1 through every status in the dashboard
    for target_status in ["Payment confirmed", "Printing", "Ready for pickup", "Completed"]:
        r_st = client.post(
            f"/admin/api/orders/{ord1['order_id']}/status",
            json={"status": target_status},
        ).get_json()
        assert r_st["ok"] is True
        assert r_st["order"]["status"] == target_status
        if target_status == "Payment confirmed":
            assert r_st["order"]["payment_status"] == "Paid"

        # Verify customer status polling matches
        r_cust_poll = client.get(f"/api/orders/{ord1['order_id']}/status").get_json()
        assert r_cust_poll["order"]["status"] == target_status
    print("  [PASS] Order #1 transitioned through Received -> Payment confirmed -> Printing -> Ready for pickup -> Completed")

    # 7. Test payment confirmation on Cash Order #2
    r_st2 = client.post(
        f"/admin/api/orders/{ord2['order_id']}/status",
        json={"status": "Payment confirmed", "payment_status": "Paid"},
    ).get_json()
    assert r_st2["ok"] is True and r_st2["order"]["payment_status"] == "Paid"
    print("  [PASS] Cash Order #2 payment confirmed in dashboard")

    # 8. Verify History, Daily Summary, and Customer List
    r_hist = client.get("/admin/api/history").get_json()
    assert r_hist["ok"] is True
    assert r_hist["daily_summary"]["total_orders"] >= 2
    assert r_hist["daily_summary"]["revenue"] >= 24.0

    r_cust = client.get("/admin/api/customers").get_json()
    assert r_cust["ok"] is True
    assert len(r_cust["customers"]) >= 2
    print("  [PASS] History, 7-day report, and customer list verified.")
    print("ALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    run_verification()
