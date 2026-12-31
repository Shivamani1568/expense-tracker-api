"""Tests for follow-up questions (conversation history)."""
import io
import json

import app as app_module
from agent.agent import clean_history, run_agent
from agent.grounding import allowed_numbers, ungrounded_numbers
from agent.llm import FakeLLM


def text(t):
    return {"content": t, "tool_calls": []}


def sql_call(query):
    return {"content": "", "tool_calls": [{"name": "run_sql", "arguments": {"query": query}}]}


HISTORY = [{"question": "How much on Food in November 2026?", "answer": "You spent ₹6,021."}]


def test_history_goes_before_the_new_question(client):
    fake = FakeLLM([text("ok")])
    run_agent("And October?", llm=fake, history=HISTORY, today="2026-12-31")
    msgs = fake.received[0]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[1]["content"] == HISTORY[0]["question"]
    assert msgs[2]["content"] == HISTORY[0]["answer"]
    assert msgs[3]["content"] == "And October?"


def test_clean_history_keeps_last_four_and_drops_bad_items():
    turns = [{"question": f"q{i}", "answer": f"a{i}"} for i in range(6)]
    turns += ["not a dict", {"question": "no answer"}, {"question": "x" * 900, "answer": "y"}]
    out = clean_history(turns)
    assert len(out) == 4
    assert out[-1]["question"] == "x" * 500                 # cut to 500 characters
    assert all(isinstance(t, dict) and t["answer"] for t in out)


def test_numbers_from_earlier_answers_are_allowed():
    allowed = allowed_numbers("What is the difference?", [], "2026-12-31",
                              history=[{"question": "q", "answer": "₹6,021 in Nov"},
                                       {"question": "q", "answer": "₹4,808 in Oct"}])
    assert ungrounded_numbers("Nov ₹6,021 vs Oct ₹4,808.", allowed) == []


def test_followup_runs_a_new_query(client, add_expense):
    add_expense(amount=500, category="Food", date="2026-10-05")
    fake = FakeLLM([sql_call("SELECT SUM(amount) FROM expenses WHERE date LIKE '2026-10-%'"),
                    text("In October you spent ₹500 on Food.")])
    out = run_agent("And October?", llm=fake, history=HISTORY, today="2026-12-31")
    assert out["answer"] == "In October you spent ₹500 on Food." and out["grounded"]


def test_chat_api_passes_history(client):
    fake = FakeLLM([text("ok")])
    app_module.app.config["AGENT_LLM"] = fake
    try:
        res = client.post("/chat", json={"question": "And October?", "history": HISTORY})
    finally:
        app_module.app.config.pop("AGENT_LLM", None)
    assert res.status_code == 200
    assert fake.received[0]["messages"][2]["content"] == "You spent ₹6,021."


def test_chat_api_rejects_bad_history(client):
    app_module.app.config["AGENT_LLM"] = FakeLLM([])
    try:
        res = client.post("/chat", json={"question": "hi", "history": "not a list"})
    finally:
        app_module.app.config.pop("AGENT_LLM", None)
    assert res.status_code == 400


def test_chat_api_history_with_photo_form(client):
    fake = FakeLLM([text("ok")])
    app_module.app.config["AGENT_LLM"] = fake

    class Reader:
        def extract(self, path):
            return {"amount": 1.0, "date": None, "description": None, "category": None,
                    "needs_review": []}
    app_module.app.config["RECEIPT_READER"] = Reader()
    try:
        client.post("/chat", data={"question": "and this one?", "history": json.dumps(HISTORY),
                                   "image": (io.BytesIO(b"x"), "r.jpg")},
                    content_type="multipart/form-data")
    finally:
        app_module.app.config.pop("AGENT_LLM", None)
        app_module.app.config.pop("RECEIPT_READER", None)
    assert fake.received[0]["messages"][1]["content"] == HISTORY[0]["question"]


def test_followup_file_is_valid():
    import importlib.util, sqlite3
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    spec_json = json.loads((root / "evals" / "agent_followups.json").read_text(encoding="utf-8"))
    qs = spec_json["questions"]
    assert len(qs) == 6 and all(len(q["turns"]) == 2 for q in qs)
    spec = importlib.util.spec_from_file_location("eval_agent", root / "scripts" / "eval_agent.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    conn = sqlite3.connect(ev.prepare_db(spec_json))
    for q in qs:
        assert conn.execute(q["expected_sql"]).fetchone()[0] is not None, q["id"]
    conn.close()
