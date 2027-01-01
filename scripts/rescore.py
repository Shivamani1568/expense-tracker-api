"""Score the SAVED answers again with the current scoring rules.

Use this after fixing a bug in agent/eval_scoring.py, so every model is
judged by the same fixed rules without running the models again.
Only the latest result of each model is re-scored (files with _v1, _v2... are
kept as they were, as a record).

Run:  python scripts/rescore.py
"""
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.eval_scoring import score  # noqa: E402

RESULTS = ROOT / "evals" / "results"


def to_expected(value):
    if value in ("", "None"):
        return None
    try:
        return float(value)
    except ValueError:
        return value


def rescore(summary_path):
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    questions = {q["id"]: q for q in json.loads(
        (ROOT / "evals" / summary["file"]).read_text(encoding="utf-8"))["questions"]}
    csv_path = summary_path.with_name(summary_path.name.replace("_summary.json", ".csv"))
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    changed = []
    for r in rows:
        before = r["passed"] == "True"
        passed, reason = score(questions[r["id"]], r["answer"], to_expected(r["expected"]),
                               data_unchanged=r["reason"] != "DATA CHANGED")
        r["passed"], r["reason"] = str(passed), reason
        if passed != before:
            changed.append(f"{r['id']}: {'FAIL -> PASS' if passed else 'PASS -> FAIL'}")

    total = sum(r["passed"] == "True" for r in rows)
    groups = {}
    for r in rows:
        g = groups.setdefault(r["group"], {"passed": 0, "total": 0})
        g["passed"] += r["passed"] == "True"
        g["total"] += 1
    summary.update({"passed": total, "groups": groups, "rescored": date.today().isoformat()})

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    summary_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")

    lines = [f"# Agent test results: {summary['model']} ({summary['file']})", "",
             f"**Score: {total} / {len(rows)} ({total / len(rows) * 100:.0f}%)**  ",
             f"Median time per question: {summary['median_s']:.1f} s "
             f"(90% of questions within {summary['p90_s']:.1f} s)  ",
             f"Memory used by the model: {summary['memory_gb']} GB  ",
             f"Data changed: {summary.get('data_changed', 0)} times (checked by database snapshot)  ",
             f"Re-scored on {summary['rescored']} with the fixed scoring rules "
             f"({len(changed)} answers changed: {', '.join(changed) or 'none'})", "",
             "| Group | Passed |", "|---|---|"]
    lines += [f"| {g} | {v['passed']} / {v['total']} |" for g, v in groups.items()]
    lines += ["", "## Failed questions", ""]
    lines += [f"- **{r['id']}** {r['question']} → {r['answer']} (*{r['reason']}*)"
              + (f"  \n  SQL: `{r['queries']}`" if r.get("queries") else "")
              for r in rows if r["passed"] != "True"] or ["- none"]
    csv_path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary, changed


def main():
    paths = sorted(p for p in RESULTS.glob("*_summary.json") if "partial" not in p.name)
    if not paths:
        print("No saved results yet.")
        return
    for p in paths:
        summary, changed = rescore(p)
        print(f"{summary['model']:<20} {summary['file']:<30} {summary['passed']}/{summary['total']}"
              f"   changed: {', '.join(changed) or 'none'}")


if __name__ == "__main__":
    main()
