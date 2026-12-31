"""Create demo.db: a separate database full of FAKE sample expenses.

Your real expenses.db is never touched.
Run:  python scripts/seed_demo_data.py
"""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_PATH = ROOT / "demo.db"
os.environ["EXPENSES_DB"] = str(DEMO_PATH)
sys.path.insert(0, str(ROOT))

import db  # noqa: E402  (must import after setting EXPENSES_DB)

# (category, description, low ₹, high ₹, how many per month)
PLAN = [
    ("Food", "Swiggy order", 150, 600, 8),
    ("Food", "Groceries", 400, 1500, 3),
    ("Transport", "Metro card recharge", 200, 500, 2),
    ("Transport", "Uber ride", 120, 450, 4),
    ("Utilities", "TSSPDCL electricity bill", 350, 900, 1),
    ("Utilities", "Jio recharge", 299, 299, 1),
    ("Housing", "Rent", 9000, 9000, 1),
    ("Entertainment", "Movie tickets", 250, 700, 1),
    ("Shopping", "Amazon order", 300, 2500, 2),
    ("Health", "Pharmacy", 100, 800, 1),
    ("Education", "Online course", 499, 1999, 1),
]
MONTHS = ["2026-09", "2026-10", "2026-11", "2026-12"]
BUDGETS = {"Food": 6000, "Transport": 1500, "Shopping": 3000, "Entertainment": 500}


def main():
    if DEMO_PATH.exists():
        DEMO_PATH.unlink()
    db.init_db()
    rng = random.Random(42)                    # fixed seed: same data every time
    conn = db.get_connection()
    cat_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM categories")}
    count = 0
    for month in MONTHS:
        for cat, desc, low, high, n in PLAN:
            for _ in range(n):
                day = rng.randint(1, 28)
                amount = rng.randint(low, high)
                conn.execute(
                    "INSERT INTO expenses (amount, category_id, description, date) "
                    "VALUES (?, ?, ?, ?)",
                    (amount, cat_ids[cat], desc, f"{month}-{day:02d}"),
                )
                count += 1
    for cat, limit in BUDGETS.items():
        conn.execute("INSERT INTO budgets (category_id, monthly_limit) VALUES (?, ?)",
                     (cat_ids[cat], limit))
    conn.commit()
    total = conn.execute("SELECT SUM(amount) FROM expenses").fetchone()[0]
    conn.close()
    print(f"Created {DEMO_PATH.name}: {count} fake expenses, total ₹{total:,.0f}, "
          f"{len(BUDGETS)} budgets")


if __name__ == "__main__":
    main()
