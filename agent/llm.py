"""Connection to the AI model (LLM).

Default: Ollama running on your own Mac (free, no API key).
Settings can be changed with environment variables in .env:
    AGENT_PROVIDER  ollama (default) or groq
    AGENT_MODEL     Ollama model (default qwen3:4b-instruct)
    OLLAMA_URL      (default http://localhost:11434)
    GROQ_API_KEY    your key from console.groq.com (never put it in code or git)
    GROQ_MODEL      Groq model (default qwen/qwen3.8-27b)

Every model client returns the SAME simple shape, so the rest of the agent
never cares which model is behind it:
    {"content": "text reply", "tool_calls": [{"name": "...", "arguments": {...}}]}
"""
import json
import os
import socket
import urllib.error
import urllib.request
from collections import deque

try:                                   # read .env (if there is one) before the settings below
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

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


GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "qwen/qwen3.8-27b"


class OpenAICompatLLM:
    """Talks to an OpenAI-compatible API such as Groq.

    The agent keeps its messages in Ollama's shape. This class translates them:
    OpenAI-style APIs need an id on every tool call, the arguments as a JSON
    string, and a tool_call_id on every tool result.
    """

    def __init__(self, model, base_url, api_key, timeout=60):
        if not api_key:
            raise LLMError("No API key found. Put GROQ_API_KEY=... in your .env file "
                           "(or in Render's environment settings).")
        self.model, self.url, self.api_key, self.timeout = model, base_url.rstrip("/"), api_key, timeout

    @staticmethod
    def _to_openai(messages):
        out, waiting, n = [], deque(), 0
        for m in messages:
            if m["role"] == "assistant" and m.get("tool_calls"):
                calls = []
                for c in m["tool_calls"]:
                    n += 1
                    fn = c.get("function", c)
                    calls.append({"id": f"call_{n}", "type": "function",
                                  "function": {"name": fn["name"],
                                               "arguments": json.dumps(fn.get("arguments") or {})}})
                    waiting.append(f"call_{n}")
                out.append({"role": "assistant", "content": m.get("content") or "",
                            "tool_calls": calls})
            elif m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": waiting.popleft() if waiting else "call_0",
                            "name": m.get("tool_name", ""), "content": m["content"]})
            else:
                out.append({"role": m["role"], "content": m["content"]})
        return out

    def chat(self, messages, tools=None):
        body = {"model": self.model, "messages": self._to_openai(messages), "temperature": 0}
        if tools:
            body["tools"] = tools
        req = urllib.request.Request(
            self.url + "/chat/completions", data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}",
                     "User-Agent": "expense-tracker-api/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise LLMError("The free AI quota is used up for now. Please try again later.") from e
            if e.code == 401:
                raise LLMError("The API key is missing or wrong (check GROQ_API_KEY).") from e
            detail = e.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"The AI service returned an error ({e.code}): {detail}") from e
        except (socket.timeout, TimeoutError) as e:
            raise LLMError(f"The AI service took longer than {self.timeout} s to answer.") from e
        except urllib.error.URLError as e:
            raise LLMError("Cannot reach the AI service. Check the internet connection.") from e
        msg = (data.get("choices") or [{}])[0].get("message", {})
        return {"content": msg.get("content") or "",
                "tool_calls": _clean_tool_calls(msg.get("tool_calls"))}


def get_llm():
    """The model the app should use, based on AGENT_PROVIDER (default: ollama)."""
    provider = os.environ.get("AGENT_PROVIDER", "ollama").lower()
    if provider == "ollama":
        return OllamaLLM()
    if provider == "groq":
        return OpenAICompatLLM(os.environ.get("GROQ_MODEL", GROQ_DEFAULT_MODEL), GROQ_URL,
                               os.environ.get("GROQ_API_KEY", ""))
    raise LLMError(f"Unknown AGENT_PROVIDER: {provider!r}. Use 'ollama' or 'groq'.")
