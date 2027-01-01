"""Tests for the model comparison table."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_module(tmp_path):
    spec = importlib.util.spec_from_file_location("compare_models", ROOT / "scripts" / "compare_models.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.RESULTS = tmp_path
    return mod


def write(tmp_path, name, **kw):
    base = {"median_s": 4.0, "p90_s": 9.0, "memory_gb": 3.1, "retried": 0, "data_changed": 0,
            "groups": {"totals": {"passed": 8, "total": 8}}}
    (tmp_path / name).write_text(json.dumps({**base, **kw}), encoding="utf-8")


def test_table_ranks_models_and_skips_partial_runs(tmp_path, capsys):
    write(tmp_path, "a_summary.json", model="model-a", file="agent_questions.json", passed=30, total=40)
    write(tmp_path, "a_holdout_summary.json", model="model-a", file="agent_questions_holdout.json",
          passed=7, total=10)
    write(tmp_path, "b_summary.json", model="model-b", file="agent_questions.json", passed=38, total=40)
    write(tmp_path, "b_partial_summary.json", model="model-b", file="agent_questions.json", passed=1, total=1)
    mod = load_module(tmp_path)
    mod.main()
    table = (tmp_path / "model_comparison.md").read_text(encoding="utf-8")
    rows = [l for l in table.splitlines() if l.startswith("| model-")]
    assert rows[0].startswith("| model-b | 38 / 40 (95%) | not run")
    assert rows[1].startswith("| model-a | 30 / 40 (75%) | 7 / 10 (70%)")
    assert "3.1 GB" in rows[0]


def test_no_summaries(tmp_path, capsys):
    load_module(tmp_path).main()
    assert "No summaries yet" in capsys.readouterr().out
