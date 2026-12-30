"""Connection to the AI model (LLM).

Default: Ollama running on your own Mac (free, no API key).
Settings can be changed with environment variables in .env:
    AGENT_MODEL  (default qwen3:4b-instruct)
    OLLAMA_URL   (default http://localhost:11434)

Every model client returns the SAME simple shape, so the rest of the agent
never cares which model is behind it:
    {"content": "text reply", "tool_calls": [{"name": "...", "arguments": {...}}]}
"""
import json
import os
import socket
import urllib.error
import urllib.request

DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "qwen3:4b-instruct")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
TIMEOUT_SECONDS = 120


class LLMError(Exception):
    """Something went wrong talking to the model. The message says what to do."""


def _clean_tool_calls(raw_calls):
    """Turn the model's tool calls into [{"name": str, "arguments": dict}]."""
    calls = []
    for call in raw_calls or []:
        fn = call.get("function", {})
        args = fn.get("arguments") or {}
        if isinstance(args, str):            # some models send arguments as a JSON string
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        calls.append({"name": fn.get("name", ""), "arguments": args})
    return calls


class OllamaLLM:
    """Talks to Ollama's /api/chat endpoint on this computer."""

    def __init__(self, model=DEFAULT_MODEL, url=OLLAMA_URL, timeout=TIMEOUT_SECONDS):
        self.model = model
        self.url = url.rstrip("/")
        self.timeout = timeout

    def chat(self, messages, tools=None):
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,                  # wait for the full answer
            "options": {"temperature": 0},    # same question -> same answer (easier to test)
        }
        if tools:
            body["tools"] = tools
        data = self._post("/api/chat", body)
        msg = data.get("message", {})
        return {
            "content": msg.get("content", "") or "",
            "tool_calls": _clean_tool_calls(msg.get("tool_calls")),
        }

    def _post(self, path, body):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"Ollama returned an error ({e.code}): {detail}") from e
        except (socket.timeout, TimeoutError) as e:
            raise LLMError(f"Ollama took longer than {self.timeout} s to answer.") from e
        except urllib.error.URLError as e:
            raise LLMError(
                "Cannot reach Ollama. Is it running? On a Mac run: open -a Ollama"
            ) from e


class FakeLLM:
    """A pretend model for tests: it returns replies you script in advance.

    Example:
        llm = FakeLLM([{"content": "Hi", "tool_calls": []}])
    """

    def __init__(self, replies):
        self.replies = list(replies)
        self.received = []                   # every message list it was given

    def chat(self, messages, tools=None):
        self.received.append({"messages": list(messages), "tools": tools})
        if not self.replies:
            raise LLMError("FakeLLM has no more scripted replies.")
        reply = self.replies.pop(0)
        return {"content": reply.get("content", ""),
                "tool_calls": reply.get("tool_calls", [])}


def get_llm():
    """The model the app should use, based on AGENT_PROVIDER (default: ollama)."""
    provider = os.environ.get("AGENT_PROVIDER", "ollama").lower()
    if provider == "ollama":
        return OllamaLLM()
    raise LLMError(f"Unknown AGENT_PROVIDER: {provider!r}. Use 'ollama'.")
