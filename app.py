"""
Expense Tracker API — Flask Backend
====================================
Endpoints:
    POST   /expenses          — add a new expense
    GET    /expenses          — list all (optional filters: category, start_date, end_date)
    GET    /expenses/summary  — totals by category
    GET    /expenses/<id>     — single expense
    DELETE /expenses/<id>     — delete an expense
    GET    /categories        — list all categories
    GET    /budgets           — monthly budget per category
    POST   /budgets           — set a monthly budget {category, monthly_limit}
    POST   /chat              — ask the AI agent {question} (+ optional image)
    GET    /insights?month=   — spending insights for a month (worked out by code)
    POST   /receipts/extract  — read a receipt photo, return a DRAFT expense (not saved)
    GET    /                  — serve the frontend
"""

import json
import os
import tempfile
from pathlib import Path

from flask import Flask, request, jsonify, send_file
from db import get_connection, init_db

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024      # reject uploads over 5 MB
ALLOWED_IMAGE_TYPES = {".jpg", ".jpeg", ".png"}


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, DELETE, OPTIONS'
    return response


# ---------------------------------------------------------------------------
# Serve frontend at /
# ---------------------------------------------------------------------------
@app.route("/")
def serve_frontend():
    return send_file("index.html")


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------
def row_to_dict(row):
    return dict(row) if row else None


# ===========================================================================
#  CATEGORIES
# ===========================================================================
@app.route("/categories", methods=["GET"])
def list_categories():
    conn = get_connection()
    rows = conn.execute("SELECT id, name FROM categories ORDER BY name").fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


# ===========================================================================
#  CREATE / LIST EXPENSES
# ===========================================================================
@app.route("/expenses", methods=["GET", "POST"])
def handle_expenses():
    if request.method == "POST":
        return _create_expense()
    return _list_expenses()


def _create_expense():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Request body must be JSON"}), 400

    amount = data.get("amount")
    category = data.get("category")
    date = data.get("date")

    errors = []
    if amount is None:
        errors.append("'amount' is required")
    elif not isinstance(amount, (int, float)) or amount <= 0:
        errors.append("'amount' must be a positive number")
    if category is None:
        errors.append("'category' is required")
    if not date:
        errors.append("'date' is required (YYYY-MM-DD)")
    if errors:
        return jsonify({"error": "Validation failed", "details": errors}), 400

    description = data.get("description", "")
    conn = get_connection()

    if isinstance(category, int):
        cat_row = conn.execute(
            "SELECT id FROM categories WHERE id = ?", (category,)
        ).fetchone()
    else:
        cat_row = conn.execute(
            "SELECT id FROM categories WHERE name = ? COLLATE NOCASE", (category,)
        ).fetchone()

    if not cat_row:
        cur = conn.execute("INSERT INTO categories (name) VALUES (?)", (str(category),))
        category_id = cur.lastrowid
    else:
        category_id = cat_row["id"]

    cur = conn.execute(
        "INSERT INTO expenses (amount, category_id, description, date) VALUES (?, ?, ?, ?)",
        (amount, category_id, description, date),
    )
    conn.commit()

    expense = conn.execute(
        """SELECT e.id, e.amount, c.name AS category, e.description,
                  e.date, e.created_at
           FROM expenses e JOIN categories c ON e.category_id = c.id
           WHERE e.id = ?""",
        (cur.lastrowid,),
    ).fetchone()
    conn.close()
    return jsonify(row_to_dict(expense)), 201


def _list_expenses():
    category = request.args.get("category")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    query = """
        SELECT e.id, e.amount, c.name AS category, e.description,
               e.date, e.created_at
        FROM expenses e JOIN categories c ON e.category_id = c.id
        WHERE 1=1
    """
    params = []
    if category:
        query += " AND c.name = ? COLLATE NOCASE"
        params.append(category)
    if start_date:
        query += " AND e.date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND e.date <= ?"
        params.append(end_date)
    query += " ORDER BY e.date DESC, e.id DESC"

    conn = get_connection()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


# ===========================================================================
#  EXPENSE SUMMARY
# ===========================================================================
@app.route("/expenses/summary", methods=["GET"])
def expense_summary():
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    query = """
        SELECT c.name AS category, COUNT(e.id) AS count,
               ROUND(SUM(e.amount), 2) AS total
        FROM expenses e JOIN categories c ON e.category_id = c.id
        WHERE 1=1
    """
    params = []
    if start_date:
        query += " AND e.date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND e.date <= ?"
        params.append(end_date)
    query += " GROUP BY c.name ORDER BY total DESC"

    conn = get_connection()
    rows = conn.execute(query, params).fetchall()
    grand_query = "SELECT ROUND(SUM(amount), 2) AS grand_total, COUNT(*) AS total_count FROM expenses WHERE 1=1"
    grand_params = []
    if start_date:
        grand_query += " AND date >= ?"
        grand_params.append(start_date)
    if end_date:
        grand_query += " AND date <= ?"
        grand_params.append(end_date)
    grand = conn.execute(grand_query, grand_params).fetchone()
    conn.close()

    return jsonify({
        "by_category": [row_to_dict(r) for r in rows],
        "grand_total": grand["grand_total"] or 0,
        "total_count": grand["total_count"] or 0,
    })


# ===========================================================================
#  GET / DELETE SINGLE EXPENSE
# ===========================================================================
@app.route("/expenses/<int:expense_id>", methods=["GET"])
def get_expense(expense_id):
    conn = get_connection()
    row = conn.execute(
        """SELECT e.id, e.amount, c.name AS category, e.description,
                  e.date, e.created_at
           FROM expenses e JOIN categories c ON e.category_id = c.id
           WHERE e.id = ?""",
        (expense_id,),
    ).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": f"Expense {expense_id} not found"}), 404
    return jsonify(row_to_dict(row))


@app.route("/expenses/<int:expense_id>", methods=["DELETE"])
def delete_expense(expense_id):
    conn = get_connection()
    row = conn.execute("SELECT id FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": f"Expense {expense_id} not found"}), 404
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": f"Expense {expense_id} deleted"}), 200


# ===========================================================================
#  BUDGETS (one monthly limit per category)
# ===========================================================================
@app.route("/budgets", methods=["GET", "POST"])
def handle_budgets():
    conn = get_connection()
    try:
        if request.method == "GET":
            rows = conn.execute(
                "SELECT c.name AS category, b.monthly_limit FROM budgets b "
                "JOIN categories c ON c.id = b.category_id ORDER BY c.name").fetchall()
            return jsonify([row_to_dict(r) for r in rows])

        data = request.get_json(silent=True) or {}
        category, limit = data.get("category"), data.get("monthly_limit")
        if not isinstance(limit, (int, float)) or isinstance(limit, bool) or limit <= 0:
            return jsonify({"error": "'monthly_limit' must be a positive number"}), 400
        cat = conn.execute("SELECT id FROM categories WHERE name = ? COLLATE NOCASE",
                           (str(category or ""),)).fetchone()
        if not cat:
            return jsonify({"error": f"Unknown category: {category!r}"}), 400
        conn.execute("INSERT INTO budgets (category_id, monthly_limit) VALUES (?, ?) "
                     "ON CONFLICT(category_id) DO UPDATE SET monthly_limit = excluded.monthly_limit",
                     (cat["id"], float(limit)))
        conn.commit()
        return jsonify({"category": category, "monthly_limit": float(limit)}), 201
    finally:
        conn.close()


# ===========================================================================
#  RECEIPT SCAN (draft only — the user reviews it and saves via POST /expenses)
# ===========================================================================
def get_receipt_reader():
    """Created on first use (loading OCR takes a few seconds). Tests can put a
    fake reader in app.config["RECEIPT_READER"]."""
    if "RECEIPT_READER" not in app.config:
        from receipts.pipeline import ReceiptReader
        app.config["RECEIPT_READER"] = ReceiptReader()
    return app.config["RECEIPT_READER"]


@app.route("/receipts/extract", methods=["POST"])
def extract_receipt():
    upload = request.files.get("image")
    if upload is None or not upload.filename:
        return jsonify({"error": "Send the photo as form field 'image'"}), 400
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in ALLOWED_IMAGE_TYPES:
        return jsonify({"error": "Only .jpg, .jpeg or .png images are supported"}), 400

    # Save to a temporary file, read it, and always delete it afterwards:
    # receipt photos are personal data, so we don't keep them.
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        upload.save(tmp.name)
        tmp.close()
        draft = get_receipt_reader().extract(tmp.name)
    except Exception as e:
        app.logger.exception("receipt extraction failed")
        return jsonify({"error": "Could not read this receipt", "details": [str(e)[:200]]}), 422
    finally:
        tmp.close()
        os.remove(tmp.name)
    return jsonify(draft), 200


# ===========================================================================
#  AI CHAT ("Ask My Money"): read-only agent, optional receipt photo
# ===========================================================================
MAX_QUESTION_CHARS = 500


@app.route("/chat", methods=["POST"])
def chat():
    upload = None
    if request.files:                                   # sent with a photo (form data)
        question = (request.form.get("question") or "").strip()
        upload = request.files.get("image")
        try:
            history = json.loads(request.form.get("history") or "[]")
        except ValueError:
            history = []
    else:                                               # sent as JSON
        data = request.get_json(silent=True) or {}
        question = str(data.get("question") or "").strip()
        history = data.get("history") or []

    if not question:
        return jsonify({"error": "Type a question first"}), 400
    if not isinstance(history, list):
        return jsonify({"error": "'history' must be a list"}), 400
    if len(question) > MAX_QUESTION_CHARS:
        return jsonify({"error": f"Question is too long (max {MAX_QUESTION_CHARS} characters)"}), 400

    tmp_path = None
    if upload is not None and upload.filename:
        suffix = Path(upload.filename).suffix.lower()
        if suffix not in ALLOWED_IMAGE_TYPES:
            return jsonify({"error": "Only .jpg, .jpeg or .png images are supported"}), 400
        tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        tmp.close()
        upload.save(tmp.name)
        tmp_path = tmp.name

    try:
        from agent.agent import run_agent
        out = run_agent(
            question,
            llm=app.config.get("AGENT_LLM"),            # tests put a FakeLLM here
            image_path=tmp_path,
            receipt_reader=get_receipt_reader() if tmp_path else None,
            history=history,
        )
    finally:
        if tmp_path:
            os.remove(tmp_path)                         # receipt photos are never kept

    steps = [{"tool": s["tool"], "arguments": s["arguments"], "ok": bool(s["result"].get("ok"))}
             for s in out["steps"]]
    app.logger.info("chat: %.1f s, tools=%s, ok=%s",
                    out["seconds"], [s["tool"] for s in steps], out["ok"])
    budget = next((s["result"] for s in reversed(out["steps"])
                   if s["tool"] == "check_budget" and s["result"].get("ok")), None)
    insights = next((s["result"]["insights"] for s in reversed(out["steps"])
                     if s["tool"] == "get_insights" and s["result"].get("ok")), None)
    return jsonify({"answer": out["answer"], "steps": steps, "seconds": out["seconds"],
                    "draft": out["draft"], "budget": budget, "insights": insights,
                    "ok": out["ok"]}), 200


@app.route("/insights", methods=["GET"])
def insights_api():
    from agent.insights import get_insights
    result = get_insights(request.args.get("month"))
    return jsonify(result), (200 if result["ok"] else 400)


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "Image too large (max 5 MB)"}), 413


# ===========================================================================
#  BOOT
# ===========================================================================
# Initialize DB at import time (needed for gunicorn)
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"\n🚀  Expense Tracker API running on http://localhost:{port}\n")
    app.run(debug=True, port=port)
