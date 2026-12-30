"""Quick check that the local model works and can pick a tool.

Run (with Ollama open):   python scripts/llm_smoke.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.llm import LLMError, get_llm  # noqa: E402

TOOLS = [{
    "type": "function",
    "function": {
        "name": "run_sql",
        "description": "Run a read-only SQLite SELECT query on the expenses database. "
                       "Tables: expenses(id, amount, category_id, description, date YYYY-MM-DD), "
                       "categories(id, name).",
        "parameters": {
            "type": "object",
            "required": ["query"],
            "properties": {"query": {"type": "string", "description": "One SELECT query"}},
        },
    },
}]


def main():
    llm = get_llm()
    print(f"Model: {llm.model}")
    try:
        t = time.time()
        r1 = llm.chat([{"role": "user", "content": "Reply in exactly 5 words: say hello"}])
        print(f"\n1) Plain reply ({time.time() - t:.1f} s): {r1['content']!r}")

        t = time.time()
        r2 = llm.chat([{"role": "user",
                        "content": "How much did I spend on Food in November 2026?"}],
                      tools=TOOLS)
        print(f"\n2) Tool test ({time.time() - t:.1f} s)")
        if r2["tool_calls"]:
            for c in r2["tool_calls"]:
                print(f"   Model chose tool: {c['name']}")
                print(f"   Arguments: {c['arguments']}")
        else:
            print(f"   No tool chosen. Reply: {r2['content']!r}")
    except LLMError as e:
        print(f"\nProblem: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
