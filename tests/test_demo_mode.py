"""Tests for demo mode (the public live link): read-only, no scanning, fixed today,
saved answers for repeated questions, and a per-visitor question limit."""
import io

import pytest

import app as app_module
from agent.llm import FakeLLM


@pytest.fixture
def demo(client):
    cfg = app_module.app.config
    cfg.update(DEMO_MODE=True, DEMO_TODAY="2026-12-31", DEMO_QUESTIONS_PER_HOUR=10)
    app_module.saved_answers.clear()
    app_module.limiter.hits.clear()
    yield cfg
    cfg["DEMO_MODE"] = False
    cfg.pop("AGENT_LLM", None)
    app_module.saved_answers.clear()
    app_module.limiter.hits.clear()


def answer(text):
    return {"content": text, "tool_calls": []}


def use_llm(replies):
    llm = FakeLLM(replies)
    app_module.app.config["AGENT_LLM"] = llm
    return llm


def test_config_off_by_default(client, monkeypatch):
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    assert client.get("/config").get_json() == {"demo": False, "ai": "Local AI"}


def test_config_in_demo(client, demo, monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER", "groq")
    assert client.get("/config").get_json() == {"demo": True, "ai": "Cloud AI",
                                                "today": "2026-12-31", "questions_per_hour": 10}


def test_demo_blocks_every_change(client, add_expense, demo):
    demo["DEMO_MODE"] = False
    assert add_expense().status_code == 201          # one expense added before the demo starts
    demo["DEMO_MODE"] = True
    for res in (add_expense(),
                client.delete("/expenses/1"),
                client.post("/budgets", json={"category": "Food", "monthly_limit": 100})):
        assert res.status_code == 403 and "read-only demo" in res.get_json()["error"]
    assert len(client.get("/expenses").get_json()) == 1     # reading still works, nothing changed
    assert client.get("/budgets").get_json() == []


def test_demo_turns_scanning_off(client, demo):
    photo = {"image": (io.BytesIO(b"x"), "r.jpg")}
    res = client.post("/receipts/extract", data=photo, content_type="multipart/form-data")
    assert res.status_code == 403 and "scanning is turned off" in res.get_json()["error"]
    res = client.post("/chat", data={"question": "scan", "image": (io.BytesIO(b"x"), "r.jpg")},
                      content_type="multipart/form-data")
    assert res.status_code == 403 and "scanning is turned off" in res.get_json()["error"]


def test_demo_uses_fixed_today(client, demo):
    llm = use_llm([answer("Hi.")])
    client.post("/chat", json={"question": "hello"})
    system = llm.received[0]["messages"][0]["content"]
    assert "Today's date is 2026-12-31" in system
    assert client.get("/insights").get_json()["month"] == "2026-12"


def test_repeated_question_gets_saved_answer(client, demo):
    llm = use_llm([answer("First answer.")])
    first = client.post("/chat", json={"question": "What stands out this month?"}).get_json()
    again = client.post("/chat", json={"question": "  what stands OUT this month "}).get_json()
    assert first["answer"] == again["answer"] == "First answer."
    assert "cached" not in first and again["cached"] is True
    assert len(llm.received) == 1                    # the model was called only once


def test_no_saved_answer_with_history_or_failure(client, demo):
    use_llm([answer("A1."), answer("A2.")])
    history = [{"question": "q", "answer": "a"}]
    client.post("/chat", json={"question": "And October?", "history": history})
    res = client.post("/chat", json={"question": "And October?", "history": history}).get_json()
    assert res["answer"] == "A2." and "cached" not in res     # follow-ups always ask the model
    use_llm([])                                               # no replies: the model "fails"
    bad = client.post("/chat", json={"question": "broken"}).get_json()
    assert bad["ok"] is False and app_module.saved_answers.get("broken") is None


def test_per_visitor_limit(client, demo):
    demo["DEMO_QUESTIONS_PER_HOUR"] = 2
    use_llm([answer("1."), answer("2."), answer("3.")])
    me = {"X-Forwarded-For": "1.2.3.4, 10.0.0.1"}
    assert client.post("/chat", json={"question": "q1"}, headers=me).status_code == 200
    assert client.post("/chat", json={"question": "q2"}, headers=me).status_code == 200
    blocked = client.post("/chat", json={"question": "q3"}, headers=me)
    assert blocked.status_code == 429 and "2 questions" in blocked.get_json()["error"]
    # a saved answer still works and doesn't count
    assert client.post("/chat", json={"question": "q1"}, headers=me).get_json()["cached"] is True
    # another visitor has their own limit
    other = client.post("/chat", json={"question": "q3"}, headers={"X-Forwarded-For": "5.6.7.8"})
    assert other.status_code == 200


def test_rate_limiter_window():
    lim = app_module.RateLimiter()
    assert lim.allow("a", 1, window=3600, now=0)
    assert not lim.allow("a", 1, window=3600, now=10)
    assert lim.allow("a", 1, window=3600, now=3600)          # an hour later it's allowed again


def test_frontend_has_demo_banner():
    html = open("index.html", encoding="utf-8").read()
    assert 'id="demoBanner"' in html and "/config" in html and "textContent" in html
