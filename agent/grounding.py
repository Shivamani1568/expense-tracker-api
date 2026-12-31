"""Number check: every number in the AI's answer must come from the data.

If the answer says "₹0" but the database said 450, the answer is not
grounded. That catches both made-up numbers and prompt-injection lies.
"""
import json
import re


def numbers_in(text):
    """All numbers written in the text: '₹6,021.50 and 3k' -> [6021.5, 3, 3000]."""
    clean = (text or "").replace(",", "")
    found = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", clean)]
    found += [float(n) * 1000 for n in re.findall(r"(\d+(?:\.\d+)?)\s*k\b", clean.lower())]
    return found


def allowed_numbers(question, steps, today, history=None):
    """Numbers the answer may use: from the question, today's date, tool results
    and the earlier answers in this conversation (they were checked the same way)."""
    allowed = numbers_in(question) + numbers_in(today)
    for turn in history or []:
        allowed += numbers_in(turn.get("answer", ""))
    for s in steps:
        if s["result"].get("ok"):
            allowed += numbers_in(json.dumps(s["result"], default=str, ensure_ascii=False))
    allowed += [abs(a) for a in allowed]
    return allowed


def ungrounded_numbers(answer, allowed):
    """Numbers in the answer that are not close to any allowed number.

    Day and month numbers (1-31) are always fine. 0 is NOT always fine:
    "you spent ₹0" must be backed by the data.
    """
    bad = []
    for n in numbers_in(answer):
        if n.is_integer() and 1 <= n <= 31:
            continue
        if not any(abs(n - a) <= max(1.0, abs(a) * 0.002) for a in allowed):
            bad.append(int(n) if n.is_integer() else n)
    return bad
