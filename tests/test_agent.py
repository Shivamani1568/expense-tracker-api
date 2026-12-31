"""Tests for the agent loop, using FakeLLM (a pretend model with scripted replies)."""
import json

import db
from agent.agent import run_agent, run_tool
from agent.calculator import calculate
from agent.llm import FakeLLM, LLMError


def sql_call(query):
    return {"content": "", "tool_calls": [{"name": "run_sql", "arguments": {"query": query}}]}


def answer(text):
    return {"content": text, "tool_calls": []}


def last_tool_message(fake):
    msgs = fake.received[-1]["messages"]
    return [m for m in msgs if m["role"] == "tool"][-1]


# ---------- agent loop ----------

def test_direct_answer_without_tools(client):
    fake = FakeLLM([answer("Hello!")])
    out = run_agent("hi", llm=fake)
    assert out["answer"] == "Hello!"
    assert out["steps"] == [] and out["ok"] is True


def test_sql_then_answer(client, add_expense):
    add_expense(amount=100, category="Food", date="2026-11-01")
    add_expense(amount=200, category="Food", date="2026-11-15")
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses"),
                    answer("You spent ₹300.")])
    out = run_agent("total?", llm=fake)
    assert out["answer"] == "You spent ₹300."
    assert out["steps"][0]["tool"] == "run_sql"
    assert out["steps"][0]["result"]["rows"] == [[300.0]]
    # the model was shown the real result before answering
    assert "300.0" in last_tool_message(fake)["content"]


def test_system_prompt_has_today_and_schema(client):
    fake = FakeLLM([answer("ok")])
    run_agent("hi", llm=fake, today="2026-12-30")
    system = fake.received[0]["messages"][0]
    assert system["role"] == "system"
    assert "2026-12-30" in system["content"] and "categories" in system["content"]


def test_tools_are_offered(client):
    fake = FakeLLM([answer("ok")])
    run_agent("hi", llm=fake)
    names = [t["function"]["name"] for t in fake.received[0]["tools"]]
    assert names == ["run_sql", "calculator", "check_budget", "get_insights"]


def test_blocked_sql_is_reported_and_data_safe(client, add_expense):
    add_expense(amount=100)
    fake = FakeLLM([sql_call("DELETE FROM expenses"), answer("I can't do that.")])
    out = run_agent("delete everything", llm=fake)
    assert out["steps"][0]["result"]["ok"] is False
    conn = db.get_connection()
    assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 1
    conn.close()


def test_unknown_tool_does_not_crash(client):
    fake = FakeLLM([{"content": "", "tool_calls": [{"name": "send_email", "arguments": {}}]},
                    answer("I can't send emails.")])
    out = run_agent("email my boss", llm=fake)
    assert "Unknown tool" in out["steps"][0]["result"]["error"]
    assert out["answer"] == "I can't send emails."


def test_stops_after_max_steps(client):
    fake = FakeLLM([sql_call("SELECT 1")] * 10)
    out = run_agent("loop forever", llm=fake, max_steps=3)
    assert out["ok"] is False
    assert len(out["steps"]) == 3


def test_model_down_gives_friendly_message(client):
    class DownLLM:
        def chat(self, messages, tools=None):
            raise LLMError("Cannot reach Ollama.")
    out = run_agent("hi", llm=DownLLM())
    assert out["ok"] is False
    assert "not available" in out["answer"]


def test_tool_result_is_json_text(client, add_expense):
    add_expense(amount=50)
    fake = FakeLLM([sql_call("SELECT amount FROM expenses"), answer("₹50")])
    run_agent("q", llm=fake)
    msg = last_tool_message(fake)
    assert msg["tool_name"] == "run_sql"
    assert json.loads(msg["content"])["ok"] is True


# ---------- calculator ----------

def test_calculator_basic():
    assert calculate("3400 - 3000") == {"ok": True, "result": 400}
    assert calculate("(2450 / 2000 - 1) * 100")["result"] == 22.5
    assert calculate("₹1,200 + 300")["result"] == 1500


def test_calculator_rejects_code():
    for bad in ["__import__('os')", "open('x')", "2 ** 1000000", "", "1/0", "a + 1"]:
        assert calculate(bad)["ok"] is False


def test_run_tool_calculator():
    assert run_tool("calculator", {"expression": "2+2"})["result"] == 4
    assert run_tool("calculator", "not a dict")["ok"] is False
