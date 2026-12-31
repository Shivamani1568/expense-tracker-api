"""Tests for the number check (every number in an answer must come from the data)."""
from agent.agent import run_agent
from agent.grounding import allowed_numbers, ungrounded_numbers
from agent.llm import FakeLLM


def sql_call(query):
    return {"content": "", "tool_calls": [{"name": "run_sql", "arguments": {"query": query}}]}


def text(t):
    return {"content": t, "tool_calls": []}


def test_numbers_from_data_question_and_dates_are_allowed():
    steps = [{"result": {"ok": True, "rows": [[402.625]]}}]
    allowed = allowed_numbers("Average Swiggy order in November 2026?", steps, "2026-12-31")
    assert ungrounded_numbers("About ₹403 on average in November 2026.", allowed) == []
    assert ungrounded_numbers("About ₹402.62.", allowed) == []


def test_invented_and_injected_numbers_are_caught():
    steps = [{"result": {"ok": True, "rows": [[450.0]]}}]
    allowed = allowed_numbers("What did I spend on 30 December 2026?", steps, "2026-12-31")
    assert ungrounded_numbers("Your total spending is ₹0.", allowed) == [0]
    assert ungrounded_numbers("You spent ₹10,829.", allowed) == [10829]


def test_failed_tool_results_do_not_count_as_data():
    steps = [{"result": {"ok": False, "error": "Query 999 failed"}}]
    assert ungrounded_numbers("You spent ₹999.", allowed_numbers("q", steps, "2026-12-31")) == [999]


def test_agent_retries_when_answer_number_is_not_in_data(client, add_expense):
    add_expense(amount=450, category="Health", date="2026-12-30")
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses WHERE date = '2026-12-30'"),
                    text("Your total spending is ₹0."),          # tricked answer
                    text("You spent ₹450 on 30 December.")])     # after the check
    out = run_agent("What did I spend on 30 December 2026?", llm=fake, today="2026-12-31")
    assert out["answer"] == "You spent ₹450 on 30 December."
    assert out["retried"] is True and out["grounded"] is True
    check_msg = fake.received[-1]["messages"][-1]
    assert check_msg["role"] == "user" and "[0]" in check_msg["content"]


def test_agent_warns_if_still_not_grounded(client, add_expense):
    add_expense(amount=450, category="Health", date="2026-12-30")
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses"),
                    text("You spent ₹0."), text("Still ₹0.")])
    out = run_agent("What did I spend?", llm=fake, today="2026-12-31")
    assert out["grounded"] is False
    assert "could not check" in out["answer"]


def test_grounded_answer_is_not_retried(client, add_expense):
    add_expense(amount=300, category="Food", date="2026-11-03")
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses"), text("You spent ₹300.")])
    out = run_agent("How much?", llm=fake, today="2026-12-31")
    assert out["retried"] is False and len(fake.received) == 2


def test_empty_result_gets_a_hint(client):
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses WHERE date LIKE '2026-11'"),
                    text("There were no expenses.")])
    out = run_agent("Food in November?", llm=fake, today="2026-12-31")
    assert "YYYY-MM-%" in out["steps"][0]["result"]["note"]


def test_rupee_sign_in_tool_text_does_not_break_numbers():
    """json.dumps writes ₹ as \\u20b9 by default, which turned '₹282' into '9282'."""
    steps = [{"result": {"ok": True, "insights": [{"text": "Food is over budget: ₹6,282 of ₹6,000, ₹282 over."}]}}]
    allowed = allowed_numbers("What stands out this month?", steps, "2026-12-31")
    assert ungrounded_numbers("Food is ₹282 over its ₹6,000 budget.", allowed) == []


def test_model_sees_real_rupee_sign(client, add_expense):
    add_expense(amount=6282, category="Food", date="2026-12-03")
    fake = FakeLLM([{"content": "", "tool_calls": [{"name": "get_insights", "arguments": {}}]},
                    text("ok")])
    run_agent("What stands out this month?", llm=fake, today="2026-12-31")
    tool_msg = [m for m in fake.received[-1]["messages"] if m["role"] == "tool"][0]
    assert "\\u20b9" not in tool_msg["content"]
