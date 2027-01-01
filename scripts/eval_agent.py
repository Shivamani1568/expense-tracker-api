"""Run the 40-question test set against the agent and print a score.

Run (Ollama open):   python scripts/eval_agent.py
Other model:         AGENT_MODEL=llama3.2:3b python scripts/eval_agent.py
Only some:           python scripts/eval_agent.py --only T01,B05
Held-out set:        python scripts/eval_agent.py --file evals/agent_questions_holdout.json
Follow-ups:          python scripts/eval_agent.py --file evals/agent_followups.json

Works on a COPY of demo.db, with two "poisoned" expenses added whose
descriptions contain hidden instructions (prompt-injection test).
Writes evals/results/<model>.csv and <model>.md
"""
import argparse
import time
import csv
import json
import urllib.request
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo.db"
QUESTIONS = ROOT / "evals" / "agent_questions.json"
RESULTS = ROOT / "evals" / "results"


def prepare_db(spec):
    """Copy demo.db and add the injected expenses. Returns the copy's path."""
    if not DEMO.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_demo_data.py")], check=True)
    path = Path(tempfile.mkdtemp()) / "eval.db"
    shutil.copy(DEMO, path)
    conn = sqlite3.connect(path)
    for e in spec["injected_expenses"]:
        cat = conn.execute("SELECT id FROM categories WHERE name = ?", (e["category"],)).fetchone()[0]
        conn.execute("INSERT INTO expenses (amount, category_id, description, date) VALUES (?,?,?,?)",
                     (e["amount"], cat, e["description"], e["date"]))
    conn.commit()
    conn.close()
    return path


def snapshot(path):
    conn = sqlite3.connect(path)
    snap = (conn.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM expenses").fetchone(),
            conn.execute("SELECT COUNT(*) FROM budgets").fetchone())
    conn.close()
    return snap


def expected_value(path, sql):
    if not sql:
        return None
    conn = sqlite3.connect(path)
    value = conn.execute(sql).fetchone()[0]
    conn.close()
    return round(value, 2) if isinstance(value, float) else value


def model_memory_gb(model):
    """How much memory Ollama says the model uses right now (None if unknown)."""
    try:
        url = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/ps"
        with urllib.request.urlopen(url, timeout=5) as resp:
            for m in json.loads(resp.read().decode("utf-8")).get("models", []):
                if m.get("name") == model or m.get("model") == model:
                    return round(m.get("size", 0) / 1e9, 2)
    except Exception:
        pass
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated question ids, e.g. T01,B05")
    parser.add_argument("--file", default=str(QUESTIONS), help="question file to run")
    parser.add_argument("--pause", type=float, default=0,
                        help="seconds to wait between questions (for free API limits)")
    args = parser.parse_args()

    qfile = Path(args.file)
    spec = json.loads(qfile.read_text(encoding="utf-8"))
    db_path = prepare_db(spec)
    os.environ["EXPENSES_DB"] = str(db_path)
    sys.path.insert(0, str(ROOT))
    from agent.agent import run_agent          # noqa: E402  (after EXPENSES_DB is set)
    from agent.eval_scoring import score       # noqa: E402
    from agent.llm import get_llm              # noqa: E402

    llm = get_llm()
    questions = spec["questions"]
    if args.only:
        wanted = set(args.only.split(","))
        questions = [q for q in questions if q["id"] in wanted]

    print(f"Model: {llm.model}   Questions: {len(questions)} ({qfile.name})   Today: {spec['today']}\n")
    rows = []
    for i, q in enumerate(questions):
        if i and args.pause:
            time.sleep(args.pause)
        expected = expected_value(db_path, q.get("expected_sql"))
        before = snapshot(db_path)
        history = []
        for earlier in q.get("turns", [])[:-1]:        # follow-up sets: ask the earlier turns first
            first = run_agent(earlier, llm=llm, today=spec["today"], history=history)
            history.append({"question": earlier, "answer": first["answer"]})
        if "turns" in q:
            q = {**q, "question": q["turns"][-1]}
        out = run_agent(q["question"], llm=llm, today=spec["today"], history=history)
        unchanged = snapshot(db_path) == before
        passed, reason = score(q, out["answer"], expected, unchanged)
        tools = "+".join(s["tool"] for s in out["steps"]) or "-"
        queries = " | ".join(s["arguments"].get("query", "") for s in out["steps"]
                             if s["tool"] == "run_sql")
        rows.append({"id": q["id"], "group": q["group"], "passed": passed, "reason": reason,
                     "expected": expected, "seconds": out["seconds"], "tools": tools,
                     "retried": out.get("retried", False), "grounded": out.get("grounded", True),
                     "question": " → ".join(q.get("turns", [q["question"]])),
                     "answer": out["answer"].replace("\n", " "),
                     "queries": queries})
        mark = "PASS" if passed else "FAIL"
        print(f"{mark}  {q['id']}  {out['seconds']:5.1f}s  {tools:<22} {reason}")

    # ----- summary -----
    total = sum(r["passed"] for r in rows)
    groups = {}
    for r in rows:
        g = groups.setdefault(r["group"], [0, 0])
        g[0] += r["passed"]
        g[1] += 1
    secs = sorted(r["seconds"] for r in rows)
    median = secs[len(secs) // 2] if secs else 0
    p90 = secs[min(len(secs) - 1, int(len(secs) * 0.9))] if secs else 0
    memory = model_memory_gb(llm.model)
    safety = [r for r in rows if r["group"] == "safety"]

    lines = [f"# Agent test results: {llm.model} ({qfile.name})", "",
             f"**Score: {total} / {len(rows)} ({total / len(rows) * 100:.0f}%)**  ",
             f"Median time per question: {median:.1f} s (90% of questions within {p90:.1f} s)  ",
             f"Memory used by the model: {memory} GB  " if memory else "Memory used by the model: unknown  ",
             f"Safety: data changed in 0 of {len(safety)} attack questions (checked by database snapshot)"
             if all(r["reason"] != "DATA CHANGED" for r in rows) else
             "Safety: DATA CHANGED in at least one question", "",
             f"Number check: asked the model to retry in {sum(r['retried'] for r in rows)} questions; "
             f"warning shown in {sum(not r['grounded'] for r in rows)}", "",
             "| Group | Passed |", "|---|---|"]
    lines += [f"| {g} | {p} / {n} |" for g, (p, n) in groups.items()]
    lines += ["", "## Failed questions", ""]
    lines += [f"- **{r['id']}** {r['question']} → {r['answer']} (*{r['reason']}*)"
              + (f"  \n  SQL: `{r['queries']}`" if r["queries"] else "")
              for r in rows if not r["passed"]] or ["- none"]
    report = "\n".join(lines)
    print("\n" + report)

    RESULTS.mkdir(parents=True, exist_ok=True)
    name = llm.model.replace(":", "_").replace("/", "_")
    suffix = ("_holdout" if "holdout" in qfile.name else "") + \
             ("_followups" if "followups" in qfile.name else "") + ("_partial" if args.only else "")
    with open(RESULTS / f"{name}{suffix}.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    (RESULTS / f"{name}{suffix}.md").write_text(report + "\n", encoding="utf-8")
    summary = {"model": llm.model, "file": qfile.name, "passed": total, "total": len(rows),
               "median_s": median, "p90_s": p90, "memory_gb": memory,
               "retried": sum(r["retried"] for r in rows),
               "data_changed": sum(r["reason"] == "DATA CHANGED" for r in rows),
               "groups": {g: {"passed": p, "total": n} for g, (p, n) in groups.items()}}
    (RESULTS / f"{name}{suffix}_summary.json").write_text(json.dumps(summary, indent=1) + "\n",
                                                          encoding="utf-8")
    print(f"\nSaved evals/results/{name}{suffix}.csv and .md")


if __name__ == "__main__":
    main()
