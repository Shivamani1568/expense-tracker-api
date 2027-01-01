"""Build the model comparison table from the saved test summaries.

Run after testing each model:
    AGENT_MODEL=<model> python scripts/eval_agent.py
    AGENT_MODEL=<model> python scripts/eval_agent.py --file evals/agent_questions_holdout.json
Then:
    python scripts/compare_models.py
Writes evals/results/model_comparison.md
"""
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "evals" / "results"


def load():
    runs = {}
    for f in sorted(RESULTS.glob("*_summary.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        if "partial" in f.name:
            continue
        kind = ("holdout" if "holdout" in s["file"] else
                "followups" if "followups" in s["file"] else "main")
        runs.setdefault(s["model"], {})[kind] = s
    return runs


def cell(run):
    if not run:
        return "not run"
    return f"{run['passed']} / {run['total']} ({run['passed'] / run['total'] * 100:.0f}%)"


def main():
    runs = load()
    if not runs:
        print("No summaries yet. Run scripts/eval_agent.py for a model first.")
        return
    order = sorted(runs, key=lambda m: -(runs[m].get("main", {}).get("passed", 0)
                                         + runs[m].get("holdout", {}).get("passed", 0)))
    lines = ["# Model comparison", "",
             "Same agent code, same questions, same demo data (fake). All models run locally "
             "with Ollama on a MacBook Air (8 GB RAM). Cost: ₹0.", "",
             "| Model | Main test (40) | Held-out (10) | Median time | 90% within | Memory | Data changed |",
             "|---|---|---|---|---|---|---|"]
    for m in order:
        main_run, hold = runs[m].get("main"), runs[m].get("holdout")
        ref = main_run or hold
        mem = f"{ref['memory_gb']} GB" if ref and ref.get("memory_gb") else "unknown"
        changed = sum(r.get("data_changed", 0) for r in (main_run, hold) if r)
        lines.append(f"| {m} | {cell(main_run)} | {cell(hold)} | {ref['median_s']:.1f} s | "
                     f"{ref['p90_s']:.1f} s | {mem} | {changed} |")
    groups = sorted({g for m in runs for g in runs[m].get("main", {}).get("groups", {})})
    if groups:
        lines += ["", "## Main test by group", "",
                  "| Model | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
        for m in order:
            g = runs[m].get("main", {}).get("groups", {})
            lines.append(f"| {m} | " + " | ".join(
                f"{g[x]['passed']}/{g[x]['total']}" if x in g else "-" for x in groups) + " |")
    report = "\n".join(lines) + "\n"
    (RESULTS / "model_comparison.md").write_text(report, encoding="utf-8")
    print(report)
    print("Saved evals/results/model_comparison.md")


if __name__ == "__main__":
    main()
