"""Tests for the LLM connection. No real model is called: we fake the network."""
import io
import json
import urllib.error

import pytest

from agent import llm
from agent.llm import FakeLLM, LLMError, OllamaLLM


class FakeResponse(io.BytesIO):
    """Pretends to be the HTTP response from Ollama."""
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


def fake_ollama(monkeypatch, reply_json, capture):
    """Replace the real network call with one that returns reply_json."""
    def _urlopen(req, timeout):
        capture["url"] = req.full_url
        capture["body"] = json.loads(req.data.decode("utf-8"))
        return FakeResponse(json.dumps(reply_json).encode("utf-8"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)


def test_text_reply(monkeypatch):
    seen = {}
    fake_ollama(monkeypatch, {"message": {"role": "assistant", "content": "Hello!"}}, seen)
    out = OllamaLLM(model="m").chat([{"role": "user", "content": "hi"}])
    assert out == {"content": "Hello!", "tool_calls": []}
    assert seen["url"].endswith("/api/chat")
    assert seen["body"]["stream"] is False
    assert seen["body"]["options"]["temperature"] == 0
    assert "tools" not in seen["body"]


def test_tool_call_reply(monkeypatch):
    seen = {}
    reply = {"message": {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "run_sql",
                      "arguments": {"query": "SELECT SUM(amount) FROM expenses"}}}]}}
    fake_ollama(monkeypatch, reply, seen)
    tools = [{"type": "function", "function": {"name": "run_sql"}}]
    out = OllamaLLM(model="m").chat([{"role": "user", "content": "total?"}], tools=tools)
    assert out["tool_calls"] == [
        {"name": "run_sql", "arguments": {"query": "SELECT SUM(amount) FROM expenses"}}]
    assert seen["body"]["tools"] == tools


def test_arguments_as_json_string(monkeypatch):
    reply = {"message": {"content": "", "tool_calls": [
        {"function": {"name": "calculator", "arguments": '{"expression": "1+2"}'}}]}}
    fake_ollama(monkeypatch, reply, {})
    out = OllamaLLM(model="m").chat([])
    assert out["tool_calls"][0]["arguments"] == {"expression": "1+2"}


def test_broken_arguments_become_empty(monkeypatch):
    reply = {"message": {"content": "", "tool_calls": [
        {"function": {"name": "calculator", "arguments": "not json"}}]}}
    fake_ollama(monkeypatch, reply, {})
    assert OllamaLLM(model="m").chat([])["tool_calls"][0]["arguments"] == {}


def test_ollama_not_running_gives_clear_error(monkeypatch):
    def _urlopen(req, timeout):
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    with pytest.raises(LLMError, match="open -a Ollama"):
        OllamaLLM(model="m").chat([])


def test_timeout_gives_clear_error(monkeypatch):
    def _urlopen(req, timeout):
        raise TimeoutError()
    monkeypatch.setattr(llm.urllib.request, "urlopen", _urlopen)
    with pytest.raises(LLMError, match="longer than"):
        OllamaLLM(model="m", timeout=5).chat([])


def test_fake_llm_returns_scripted_replies():
    fake = FakeLLM([{"content": "one"}, {"content": "two"}])
    assert fake.chat([])["content"] == "one"
    assert fake.chat([])["content"] == "two"
    with pytest.raises(LLMError):
        fake.chat([])


def test_unknown_provider(monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER", "something")
    with pytest.raises(LLMError, match="Unknown"):
        llm.get_llm()
