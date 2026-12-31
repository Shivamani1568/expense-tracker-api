"""Tests for POST /chat. A FakeLLM stands in for the real model."""
import io
import os

import pytest

import app as app_module
from agent.llm import FakeLLM, LLMError


@pytest.fixture
def fake_llm():
    """Put a FakeLLM into the app; the test sets its scripted replies."""
    def _set(replies):
        llm = FakeLLM(replies)
        app_module.app.config["AGENT_LLM"] = llm
        return llm
    yield _set
    app_module.app.config.pop("AGENT_LLM", None)
    app_module.app.config.pop("RECEIPT_READER", None)


def call(name, **arguments):
    return {"content": "", "tool_calls": [{"name": name, "arguments": arguments}]}


def text(t):
    return {"content": t, "tool_calls": []}


def test_chat_answers_with_tool(client, add_expense, fake_llm):
    add_expense(amount=300, category="Food", date="2026-11-03")
    fake_llm([call("run_sql", query="SELECT SUM(amount) FROM expenses"), text("You spent ₹300.")])
    res = client.post("/chat", json={"question": "How much did I spend?"})
    body = res.get_json()
    assert res.status_code == 200 and body["ok"] is True
    assert body["answer"] == "You spent ₹300."
    assert body["steps"] == [{"tool": "run_sql",
                              "arguments": {"query": "SELECT SUM(amount) FROM expenses"},
                              "ok": True}]
    assert body["draft"] is None


def test_chat_rejects_empty_and_long_questions(client, fake_llm):
    fake_llm([])
    assert client.post("/chat", json={"question": "   "}).status_code == 400
    assert client.post("/chat", json={}).status_code == 400
    assert client.post("/chat", json={"question": "x" * 501}).status_code == 400


def test_chat_blocked_step_marked_not_ok(client, fake_llm):
    fake_llm([call("run_sql", query="DELETE FROM expenses"), text("I can only read.")])
    body = client.post("/chat", json={"question": "delete all"}).get_json()
    assert body["steps"][0]["ok"] is False


def test_chat_model_down(client):
    class Down:
        def chat(self, messages, tools=None):
            raise LLMError("Cannot reach Ollama.")
    app_module.app.config["AGENT_LLM"] = Down()
    try:
        body = client.post("/chat", json={"question": "hi"}).get_json()
    finally:
        app_module.app.config.pop("AGENT_LLM", None)
    assert body["ok"] is False and "not available" in body["answer"]


def test_chat_with_photo_returns_draft_and_deletes_photo(client, fake_llm):
    seen = {}

    class FakeReader:
        def extract(self, image_path):
            seen["path"] = image_path
            assert os.path.exists(image_path)
            return {"amount": 371.0, "date": "2026-12-01", "description": "TSSPDCL",
                    "category": "Utilities", "needs_review": []}

    fake_llm([call("scan_receipt"), text("Draft ready. Please check and press Add.")])
    app_module.app.config["RECEIPT_READER"] = FakeReader()
    res = client.post("/chat", data={"question": "add this receipt",
                                     "image": (io.BytesIO(b"fake image"), "bill.jpg")},
                      content_type="multipart/form-data")
    body = res.get_json()
    assert res.status_code == 200
    assert body["draft"]["amount"] == 371.0
    assert not os.path.exists(seen["path"])        # photo deleted after reading


def test_chat_rejects_wrong_file_type(client, fake_llm):
    fake_llm([])
    res = client.post("/chat", data={"question": "read it",
                                     "image": (io.BytesIO(b"x"), "notes.pdf")},
                      content_type="multipart/form-data")
    assert res.status_code == 400


def test_chat_returns_budget_for_progress_bar(client, add_expense, fake_llm):
    add_expense(amount=1500, category="Transport", date="2026-12-05")
    fake_llm([call("check_budget", category="Transport", month="2026-12", limit=3000),
              text("You have ₹1,500 left.")])
    body = client.post("/chat", json={"question": "Am I over my 3000 travel budget?"}).get_json()
    assert body["budget"]["percent_used"] == 50.0
    assert body["budget"]["remaining"] == 1500


def test_chat_page_has_chat_panel(client):
    html = client.get("/").get_data(as_text=True)
    assert 'id="chatPanel"' in html and 'id="chatInput"' in html
