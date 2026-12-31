"""Tests for this/last month and for reading the month out of a question."""
from agent.agent import _month_from_question, _this_and_last_month, run_agent
from agent.llm import FakeLLM


def test_this_and_last_month():
    assert _this_and_last_month("2026-12-31") == ("2026-12", "2026-11")
    assert _this_and_last_month("2027-01-05") == ("2027-01", "2026-12")


def test_month_from_question():
    today = "2026-12-31"
    assert _month_from_question("Am I within my Shopping budget for November 2026?", today) == "2026-11"
    assert _month_from_question("Food budget last month?", today) == "2026-11"
    assert _month_from_question("Food budget this month?", today) == "2026-12"
    assert _month_from_question("Was I over in Oct?", today) == "2026-10"
    assert _month_from_question("Am I over my Food budget?", today) is None
    assert _month_from_question("November vs October?", today) is None      # two months: unclear
    assert _month_from_question("I may be over budget", today) is None      # 'may' the word


def test_budget_uses_the_month_the_user_asked_about(client, add_expense):
    add_expense(amount=1164, category="Shopping", date="2026-11-10")
    add_expense(amount=3433, category="Shopping", date="2026-12-10")
    fake = FakeLLM([{"content": "", "tool_calls": [{"name": "check_budget", "arguments":
                     {"category": "Shopping", "month": "2026-12", "limit": 3000}}]},   # wrong month
                    {"content": "ok", "tool_calls": []}])
    out = run_agent("Am I within my 3000 Shopping budget for November 2026?", llm=fake,
                    today="2026-12-31")
    assert out["steps"][0]["result"]["month"] == "2026-11"
    assert out["steps"][0]["result"]["spent"] == 1164


def test_prompt_states_this_and_last_month(client):
    fake = FakeLLM([{"content": "ok", "tool_calls": []}])
    run_agent("hi", llm=fake, today="2026-12-31")
    system = fake.received[0]["messages"][0]["content"]
    assert "This month is 2026-12. Last month is 2026-11." in system
