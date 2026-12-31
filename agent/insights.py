"""Spending insights worked out with plain maths, not by the AI.

For one month it compares each category with the user's USUAL spending
(the average of the previous 3 months that have any data) and also checks
budgets and the biggest one-off expense. Every sentence is written by code
from real numbers, so the AI only has to repeat or explain it.
"""
import calendar
import re
from datetime import date

import db

LOOKBACK_MONTHS = 3
MIN_USUAL = 300        # ignore categories that are usually tiny (₹199 -> ₹713 is not news)
MIN_CHANGE_PCT = 25    # a change must be at least 25% ...
MIN_CHANGE_RS = 500    # ... and at least ₹500 to count as an insight
NEAR_BUDGET_PCT = 90
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

PRIORITY = {"over_budget": 0, "above_usual": 1, "new_spending": 2, "near_budget": 3,
            "below_usual": 4, "biggest_one_off": 5, "month_total": 6}


def _rs(x):
    return f"₹{round(x):,}"


def _previous_months(month, n):
    year, mon = int(month[:4]), int(month[5:7])
    out = []
    for _ in range(n):
        year, mon = (year - 1, 12) if mon == 1 else (year, mon - 1)
        out.append(f"{year:04d}-{mon:02d}")
    return out


def _month_name(month):
    return f"{calendar.month_abbr[int(month[5:7])]} {month[:4]}"


def get_insights(month=None, today=None):
    today = today or date.today().isoformat()
    month = month or today[:7]
    if not isinstance(month, str) or not MONTH_PATTERN.match(month):
        return {"ok": False, "error": "Month must look like 2026-12."}

    conn = db.get_connection()
    try:
        prev = _previous_months(month, LOOKBACK_MONTHS)
        months_with_data = {r[0] for r in conn.execute(
            "SELECT DISTINCT substr(date, 1, 7) FROM expenses")}
        past = [m for m in prev if m in months_with_data]

        totals = {}                                   # category -> {month: amount}
        for name, m, amount in conn.execute(
                "SELECT c.name, substr(e.date, 1, 7), SUM(e.amount) FROM expenses e "
                "JOIN categories c ON c.id = e.category_id "
                "WHERE substr(e.date, 1, 7) IN (%s) GROUP BY c.name, substr(e.date, 1, 7)"
                % ",".join("?" * (len(past) + 1)), [month] + past):
            totals.setdefault(name, {})[m] = amount

        budgets = {name: limit for name, limit in conn.execute(
            "SELECT c.name, b.monthly_limit FROM budgets b JOIN categories c ON c.id = b.category_id")}

        expenses = conn.execute(
            "SELECT e.description, e.amount, e.date, c.name FROM expenses e "
            "JOIN categories c ON c.id = e.category_id WHERE e.date LIKE ? "
            "ORDER BY e.amount DESC", (f"{month}-%",)).fetchall()
        past_items = conn.execute(
            "SELECT description, amount, substr(date, 1, 7) FROM expenses "
            "WHERE substr(date, 1, 7) IN (%s)" % ",".join("?" * len(past)), past).fetchall() \
            if past else []
    finally:
        conn.close()

    partial = month == today[:7]
    so_far = " so far" if partial else ""
    insights = []

    # 1) categories compared with their usual spending
    if past:
        span = f"{_month_name(past[-1])}–{_month_name(past[0])}" if len(past) > 1 else _month_name(past[0])
        for cat, by_month in sorted(totals.items()):
            this = by_month.get(month, 0)
            usual = sum(by_month.get(m, 0) for m in past) / len(past)
            diff = this - usual
            if usual >= MIN_USUAL and abs(diff) >= MIN_CHANGE_RS:
                pct = diff / usual * 100
                if pct >= MIN_CHANGE_PCT:
                    kind, word = "above_usual", "above"
                elif pct <= -MIN_CHANGE_PCT and not partial:   # "less so far" is not news mid-month
                    kind, word = "below_usual", "below"
                else:
                    continue
                insights.append({"type": kind, "category": cat, "this_month": round(this, 2),
                                 "usual": round(usual, 2), "change_pct": round(pct),
                                 "text": f"{cat}: {_rs(this)}{so_far}, {abs(round(pct))}% {word} your "
                                         f"usual {_rs(usual)} (average of {span})."})
            elif usual == 0 and this >= MIN_CHANGE_RS:
                insights.append({"type": "new_spending", "category": cat, "this_month": round(this, 2),
                                 "text": f"{cat}: {_rs(this)}{so_far}. You had no {cat} spending "
                                         f"in the {len(past)} months before."})

    # 2) budgets
    for cat, limit in sorted(budgets.items()):
        spent = totals.get(cat, {}).get(month, 0)
        pct = spent / limit * 100
        if spent > limit:
            insights.append({"type": "over_budget", "category": cat, "spent": round(spent, 2),
                             "limit": limit, "text": f"{cat} is over budget: {_rs(spent)} of "
                                                    f"{_rs(limit)}, {_rs(spent - limit)} over."})
        elif pct >= NEAR_BUDGET_PCT:
            insights.append({"type": "near_budget", "category": cat, "spent": round(spent, 2),
                             "limit": limit, "text": f"{cat} is close to its budget: {_rs(spent)} of "
                                                    f"{_rs(limit)} ({round(pct)}% used)."})

    # 3) biggest one-off expense (skip regular bills like rent that repeat every month)
    def is_regular(desc, amount):
        months = {m for d, a, m in past_items if d == desc and abs(a - amount) <= amount * 0.15}
        return len(past) >= 2 and len(months) == len(past)

    one_off = next((e for e in expenses if not is_regular(e[0], e[1])), None)
    if one_off:
        desc, amount, day, cat = one_off
        insights.append({"type": "biggest_one_off", "category": cat, "amount": amount,
                         "text": f"Biggest one-off expense: {desc} ({cat}), {_rs(amount)} on {day}."})

    # 4) month total
    this_total = sum(by.get(month, 0) for by in totals.values())
    if past:
        usual_total = sum(by.get(m, 0) for by in totals.values() for m in past) / len(past)
        pct = (this_total - usual_total) / usual_total * 100 if usual_total else 0
        trend = "about the same as" if abs(pct) < 10 else (f"{abs(round(pct))}% above"
                                                          if pct > 0 else f"{abs(round(pct))}% below")
        insights.append({"type": "month_total", "this_month": round(this_total, 2),
                         "usual": round(usual_total, 2),
                         "text": f"Total{so_far}: {_rs(this_total)}, {trend} your usual {_rs(usual_total)}."})

    insights.sort(key=lambda i: PRIORITY[i["type"]])
    result = {"ok": True, "month": month, "compared_with": past, "partial": partial,
              "insights": insights}
    if partial:
        result["day"] = int(today[8:10])
        result["days_in_month"] = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
    if not past:
        result["note"] = "Not enough history yet: insights need at least one earlier month of data."
    return result
