"""Tests for spending insights (worked out by code, not by the AI)."""
import app as app_module
from agent.agent import run_agent
from agent.insights import get_insights
from agent.llm import FakeLLM


def add_months(add_expense, category, amounts, day="10"):
    """amounts: {"2026-09": 1000, ...} -> one expense per month."""
    for month, amount in amounts.items():
        add_expense(amount=amount, category=category, date=f"{month}-{day}")


def types(result):
    return [i["type"] for i in result["insights"]]


def test_category_above_usual(client, add_expense):
    add_months(add_expense, "Shopping", {"2026-09": 1500, "2026-10": 1700, "2026-11": 1900,
                                         "2026-12": 3400})
    r = get_insights("2026-12", today="2027-01-15")
    above = [i for i in r["insights"] if i["type"] == "above_usual"][0]
    assert above["category"] == "Shopping" and above["usual"] == 1700 and above["change_pct"] == 100
    assert "100% above your usual ₹1,700" in above["text"]
    assert r["compared_with"] == ["2026-11", "2026-10", "2026-09"] and r["partial"] is False


def test_small_changes_are_not_news(client, add_expense):
    add_months(add_expense, "Health", {"2026-09": 200, "2026-10": 250, "2026-11": 300,
                                       "2026-12": 700})      # big %, but usual < ₹300
    add_months(add_expense, "Food", {"2026-09": 5000, "2026-10": 5000, "2026-11": 5000,
                                     "2026-12": 5400})       # +8% only
    r = get_insights("2026-12", today="2027-01-15")
    assert "above_usual" not in types(r)


def test_below_usual_only_for_finished_months(client, add_expense):
    add_months(add_expense, "Food", {"2026-09": 5000, "2026-10": 5000, "2026-11": 5000,
                                     "2026-12": 2000})
    assert "below_usual" in types(get_insights("2026-12", today="2027-01-15"))
    assert "below_usual" not in types(get_insights("2026-12", today="2026-12-12"))   # mid-month


def test_new_spending(client, add_expense):
    add_months(add_expense, "Food", {"2026-10": 3000, "2026-11": 3000, "2026-12": 3000})
    add_expense(amount=1200, category="Education", date="2026-12-05")
    r = get_insights("2026-12", today="2027-01-15")
    assert any(i["type"] == "new_spending" and i["category"] == "Education" for i in r["insights"])


def test_budgets_over_and_near(client, add_expense):
    client.post("/budgets", json={"category": "Food", "monthly_limit": 5000})
    client.post("/budgets", json={"category": "Transport", "monthly_limit": 1000})
    add_expense(amount=5300, category="Food", date="2026-12-03")
    add_expense(amount=950, category="Transport", date="2026-12-04")
    r = get_insights("2026-12", today="2026-12-31")
    assert r["insights"][0]["type"] == "over_budget"           # most important first
    assert "₹300 over" in r["insights"][0]["text"]
    assert any(i["type"] == "near_budget" and "95% used" in i["text"] for i in r["insights"])


def test_rent_is_not_a_one_off(client, add_expense):
    add_months(add_expense, "Housing", {"2026-09": 9000, "2026-10": 9000, "2026-11": 9000,
                                        "2026-12": 9000})
    add_expense(amount=2400, category="Shopping", description="Amazon order", date="2026-12-18")
    r = get_insights("2026-12", today="2027-01-15")
    one_off = [i for i in r["insights"] if i["type"] == "biggest_one_off"][0]
    assert one_off["amount"] == 2400 and "Amazon order" in one_off["text"]


def test_not_enough_history(client, add_expense):
    add_expense(amount=500, category="Food", date="2026-12-03")
    r = get_insights("2026-12", today="2026-12-31")
    assert r["ok"] and r["compared_with"] == [] and "Not enough history" in r["note"]


def test_bad_month():
    assert get_insights("December", today="2026-12-31")["ok"] is False


def test_insights_api(client, add_expense):
    add_months(add_expense, "Food", {"2026-11": 3000, "2026-12": 3000})
    res = client.get("/insights?month=2026-12")
    assert res.status_code == 200 and res.get_json()["month"] == "2026-12"
    assert client.get("/insights?month=bad").status_code == 400


def test_agent_tool_uses_the_month_in_the_question(client, add_expense):
    add_months(add_expense, "Food", {"2026-10": 3000, "2026-11": 3000})
    fake = FakeLLM([{"content": "", "tool_calls": [{"name": "get_insights",
                                                    "arguments": {"month": "2026-12"}}]},
                    {"content": "ok", "tool_calls": []}])
    out = run_agent("What stood out in November 2026?", llm=fake, today="2026-12-31")
    assert out["steps"][0]["result"]["month"] == "2026-11"


def test_chat_returns_insights_for_the_page(client, add_expense):
    add_months(add_expense, "Food", {"2026-11": 3000, "2026-12": 3000})
    app_module.app.config["AGENT_LLM"] = FakeLLM([
        {"content": "", "tool_calls": [{"name": "get_insights", "arguments": {}}]},
        {"content": "Here is what stands out.", "tool_calls": []}])
    try:
        body = client.post("/chat", json={"question": "What stands out this month?"}).get_json()
    finally:
        app_module.app.config.pop("AGENT_LLM", None)
    assert body["insights"] and body["insights"][-1]["type"] == "month_total"
