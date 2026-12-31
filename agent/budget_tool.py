"""Budget tool: "Am I over my budget?" answered with real numbers.

check_budget("Transport", "2026-12")          -> uses the saved budget
check_budget("Transport", "2026-12", 3000)    -> uses the limit the user just said
"""
import re

import db

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def check_budget(category, month, limit=None):
    if not isinstance(month, str) or not MONTH_PATTERN.match(month):
        return {"ok": False, "error": "Month must look like 2026-12."}
    conn = db.get_connection()
    try:
        cat = conn.execute("SELECT id, name FROM categories WHERE name = ? COLLATE NOCASE",
                           (str(category or ""),)).fetchone()
        if not cat:
            return {"ok": False, "error": f"Unknown category: {category!r}."}

        if limit is None:
            row = conn.execute("SELECT monthly_limit FROM budgets WHERE category_id = ?",
                               (cat["id"],)).fetchone()
            if not row:
                return {"ok": False,
                        "error": f"No budget is set for {cat['name']}. Ask the user for the amount."}
            limit = row["monthly_limit"]
        try:
            limit = float(limit)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Limit must be a number."}
        if limit <= 0:
            return {"ok": False, "error": "Limit must be more than 0."}

        spent = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM expenses "
            "WHERE category_id = ? AND date LIKE ?", (cat["id"], f"{month}-%")).fetchone()[0]
    finally:
        conn.close()

    return {
        "ok": True,
        "category": cat["name"],
        "month": month,
        "spent": round(spent, 2),
        "limit": round(limit, 2),
        "remaining": round(limit - spent, 2),      # negative = over budget
        "over_budget": spent > limit,
        "percent_used": round(spent / limit * 100, 1),
    }
