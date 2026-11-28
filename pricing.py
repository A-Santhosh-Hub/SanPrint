"""
Pricing calculation module for SanPrint.
All order prices are computed strictly on the server so client values are never trusted.
"""
import math
from typing import Dict, List, Any


def calculate_item_price(
    pages: int,
    copies: int,
    color_mode: str,
    sides: str,
    paper_size: str,
    rates: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Calculate the price for a single file print item.

    Pricing rules:
    - Base per-page rate comes from `rate_bw` (for 'bw') or `rate_color` (for 'color').
    - Paper size multiplier (`multiplier_a4`, `multiplier_a3`, `multiplier_a5`) scales the per-page rate.
    - For double-sided ('double') printing:
      If ` total_pages_in_doc > 1 `, physical sheets used per copy = ceil(pages / 2).
      Each double-sided impression gets the `double_sided_discount` per page (or uses effective double-sided rate),
      never dropping below 0.50 INR per page.
    """
    pages = max(1, int(pages or 1))
    copies = max(1, int(copies or 1))
    color_mode = (color_mode or "bw").lower().strip()
    sides = (sides or "single").lower().strip()
    paper_size = (paper_size or "A4").upper().strip()

    rate_bw = float(rates.get("rate_bw", 2.0))
    rate_color = float(rates.get("rate_color", 10.0))
    double_discount = float(rates.get("double_sided_discount", 0.5))

    mult_map = {
        "A4": float(rates.get("multiplier_a4", 1.0)),
        "A3": float(rates.get("multiplier_a3", 2.0)),
        "A5": float(rates.get("multiplier_a5", 0.75)),
    }
    size_multiplier = mult_map.get(paper_size, 1.0)

    base_rate = rate_color if color_mode == "color" else rate_bw
    sized_rate = round(base_rate * size_multiplier, 2)

    # Apply double-sided discount when double-sided is selected and document has >= 2 pages
    if sides == "double" and pages >= 2:
        effective_rate = max(0.5, round(sized_rate - double_discount, 2))
        sheets_per_copy = math.ceil(pages / 2)
    else:
        effective_rate = sized_rate
        sheets_per_copy = pages

    total_pages = pages * copies
    total_sheets = sheets_per_copy * copies
    line_total = round(total_pages * effective_rate, 2)

    return {
        "pages": pages,
        "copies": copies,
        "color_mode": "color" if color_mode == "color" else "bw",
        "sides": "double" if sides == "double" else "single",
        "paper_size": paper_size if paper_size in mult_map else "A4",
        "base_rate": base_rate,
        "size_multiplier": size_multiplier,
        "unit_rate_per_page": effective_rate,
        "total_pages": total_pages,
        "total_sheets": total_sheets,
        "line_total": line_total,
    }


def calculate_order_pricing(items: List[Dict[str, Any]], rates: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calculate full order pricing breakdown across all uploaded items.
    Applies `min_order_charge` if the computed subtotal is lower.
    """
    calculated_items = []
    subtotal = 0.0
    total_pages = 0
    total_sheets = 0

    for item in items:
        calc = calculate_item_price(
            pages=item.get("page_count", item.get("pages", 1)),
            copies=item.get("copies", 1),
            color_mode=item.get("color_mode", "bw"),
            sides=item.get("sides", "single"),
            paper_size=item.get("paper_size", "A4"),
            rates=rates,
        )
        calc["file_id"] = item.get("file_id", "")
        calc["original_name"] = item.get("original_name", "Document")
        calc["note"] = (item.get("note") or "").strip()[:300]
        calculated_items.append(calc)

        subtotal = round(subtotal + calc["line_total"], 2)
        total_pages += calc["total_pages"]
        total_sheets += calc["total_sheets"]

    min_order_charge = float(rates.get("min_order_charge", 5.0))
    if subtotal > 0 and subtotal < min_order_charge:
        min_charge_adjustment = round(min_order_charge - subtotal, 2)
        grand_total = round(min_order_charge, 2)
    else:
        min_charge_adjustment = 0.0
        grand_total = round(subtotal, 2)

    return {
        "items": calculated_items,
        "subtotal": subtotal,
        "min_order_charge": min_order_charge,
        "min_charge_adjustment": min_charge_adjustment,
        "total_amount": grand_total,
        "total_pages": total_pages,
        "total_sheets": total_sheets,
    }
