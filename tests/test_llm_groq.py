"""Tests for the Groq (OpenAI-compatible) connection. The network is faked."""
import io
import json
import urllib.error

import pytest

from agent import llm
from agent.agent import run_agent
from agent.llm import LLMError, OpenAICompatLLM


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


def fake_api(monkeypatch, replies, sent):
    """Each call returns the next reply; every request body is saved in `sent`."""
    replies = list(replies)
    def _urlopen(req, timeout):
        sent.append({"url": req.full_url, "headers": dict(req.headers),
                     "body": json.loads(req.data.decode("utf-8"))})
        return FakeResponse(json.dumps(replies.pop(0)).encode("utf-8"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)


def tool_reply(name, args):
    return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
        {"id": "xyz", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


def text_reply(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def test_needs_an_api_key():
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        OpenAICompatLLM("m", "https://x", "")


def test_full_agent_round_trip(monkeypatch, client, add_expense):
    add_expense(amount=300, category="Food", date="2026-11-03")
    sent = []
    fake_api(monkeypatch, [tool_reply("run_sql", {"query": "SELECT SUM(amount) FROM expenses"}),
                           text_reply("You spent ₹300.")], sent)
    out = run_agent("How much?", llm=OpenAICompatLLM("m", "https://api.test/v1", "secret"),
                    today="2026-12-31")
    assert out["answer"] == "You spent ₹300." and out["steps"][0]["result"]["rows"] == [[300.0]]
    assert sent[0]["url"] == "https://api.test/v1/chat/completions"
    assert sent[0]["headers"]["Authorization"] == "Bearer secret"
    assert sent[0]["body"]["temperature"] == 0 and sent[0]["body"]["tools"]
    # second request: the tool call has an id, its arguments are a JSON string,
    # and the tool result points back at that id
    msgs = sent[1]["body"]["messages"]
    call = [m for m in msgs if m["role"] == "assistant"][0]["tool_calls"][0]
    result = [m for m in msgs if m["role"] == "tool"][0]
    assert isinstance(call["function"]["arguments"], str)
    assert json.loads(call["function"]["arguments"]) == {"query": "SELECT SUM(amount) FROM expenses"}
    assert result["tool_call_id"] == call["id"] and result["name"] == "run_sql"


def test_two_tool_calls_get_matching_ids():
    msgs = [{"role": "user", "content": "q"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "run_sql", "arguments": {"query": "a"}}},
                {"function": {"name": "calculator", "arguments": {"expression": "1+1"}}}]},
            {"role": "tool", "tool_name": "run_sql", "content": "{}"},
            {"role": "tool", "tool_name": "calculator", "content": "{}"}]
    out = OpenAICompatLLM._to_openai(msgs)
    ids = [c["id"] for c in out[1]["tool_calls"]]
    assert [out[2]["tool_call_id"], out[3]["tool_call_id"]] == ids and len(set(ids)) == 2


@pytest.mark.parametrize("code, message", [(429, "quota is used up"), (401, "API key")])
def test_friendly_errors(monkeypatch, code, message):
    def _urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"{}"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    with pytest.raises(LLMError, match=message):
        OpenAICompatLLM("m", "https://x", "k").chat([{"role": "user", "content": "hi"}])


def test_get_llm_groq(monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setenv("GROQ_MODEL", "some-model")
    chosen = llm.get_llm()
    assert isinstance(chosen, OpenAICompatLLM) and chosen.model == "some-model"


def rate_limited(body, headers=None):
    return lambda req: urllib.error.HTTPError(req.full_url, 429, "x", headers or {},
                                              io.BytesIO(body.encode()))


def test_waits_and_retries_per_minute_limit(monkeypatch):
    waits, sent = [], []
    answers = [rate_limited('{"error":{"message":"Rate limit reached on tokens per minute '
                            '(TPM). Please try again in 3.2s."}}'),
               text_reply("Hi.")]
    def _urlopen(req, timeout):
        sent.append(req)
        nxt = answers.pop(0)
        if callable(nxt):
            raise nxt(req)
        return FakeResponse(json.dumps(nxt).encode("utf-8"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(llm, "_sleep", waits.append)
    out = OpenAICompatLLM("m", "https://x", "k").chat([{"role": "user", "content": "hi"}])
    assert out["content"] == "Hi." and len(sent) == 2 and waits == [3.7]


def test_daily_limit_does_not_wait(monkeypatch):
    waits = []
    def _urlopen(req, timeout):
        raise rate_limited('{"error":{"message":"Rate limit reached on requests per day '
                           '(RPD). Please try again in 7m12s."}}', {"retry-after": "432"})(req)
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(llm, "_sleep", waits.append)
    with pytest.raises(LLMError, match="for today is used up"):
        OpenAICompatLLM("m", "https://x", "k").chat([{"role": "user", "content": "hi"}])
    assert waits == []


def test_long_wait_is_not_worth_it(monkeypatch):
    waits = []
    def _urlopen(req, timeout):
        raise rate_limited("{}", {"retry-after": "45"})(req)
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(llm, "_sleep", waits.append)
    with pytest.raises(LLMError, match="try again in a minute"):
        OpenAICompatLLM("m", "https://x", "k").chat([{"role": "user", "content": "hi"}])
    assert waits == []
