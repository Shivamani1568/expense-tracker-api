"""Ask the agent a question from the terminal.

Run:  python scripts/ask.py "How much did I spend on Food in November 2026?"
Uses demo.db (fake data) unless you add --real to use your own expenses.db.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:] if a != "--real"]
if "--real" not in sys.argv:
    os.environ["EXPENSES_DB"] = str(ROOT / "demo.db")
sys.path.insert(0, str(ROOT))

from agent.agent import run_agent  # noqa: E402


def main():
    if not args:
        print('Usage: python scripts/ask.py "your question"')
        sys.exit(1)
    if "--real" not in sys.argv and not (ROOT / "demo.db").exists():
        print("demo.db not found. First run: python scripts/seed_demo_data.py")
        sys.exit(1)
    out = run_agent(" ".join(args))
    for i, s in enumerate(out["steps"], 1):
        print(f"Step {i}: {s['tool']} {s['arguments']}")
        r = s["result"]
        print(f"        -> {r.get('rows', r.get('result', r.get('error')))}")
    print(f"\nAnswer ({out['seconds']} s): {out['answer']}")


if __name__ == "__main__":
    main()
