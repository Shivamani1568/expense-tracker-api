"""Ask the agent a question from the terminal.

Run:  python scripts/ask.py "How much did I spend on Food in November 2026?"
Uses demo.db (fake data) unless you add --real to use your own expenses.db.
Add a receipt photo with --image path/to/photo.jpg
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
argv = sys.argv[1:]
image = None
if "--image" in argv:
    i = argv.index("--image")
    image = argv[i + 1] if i + 1 < len(argv) else None
    del argv[i:i + 2]
args = [a for a in argv if a != "--real"]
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
    if image and not Path(image).exists():
        print(f"Photo not found: {image}")
        sys.exit(1)
    out = run_agent(" ".join(args), image_path=image)
    for i, s in enumerate(out["steps"], 1):
        print(f"Step {i}: {s['tool']} {s['arguments']}")
        r = s["result"]
        print(f"        -> {r.get('rows', r.get('result', r.get('error', r)))}")
    print(f"\nAnswer ({out['seconds']} s): {out['answer']}")
    if out["draft"]:
        print(f"Draft for the Add Expense form (NOT saved): {out['draft']}")


if __name__ == "__main__":
    main()
