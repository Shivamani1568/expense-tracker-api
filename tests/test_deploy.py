"""Checks for the live-demo files (Dockerfile, .dockerignore, render.yaml, requirements-demo.txt)."""
from pathlib import Path

import app as app_module

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_secrets_and_personal_data_stay_out_of_the_image():
    ignored = read(".dockerignore").split()
    for name in (".env", "expenses.db", "demo.db", ".git/", "venv/"):
        assert name in ignored


def test_no_key_written_into_deploy_files():
    for name in ("Dockerfile", "render.yaml"):
        text = read(name)
        assert "gsk_" not in text and "GROQ_API_KEY=" not in text
    assert "sync: false" in read("render.yaml")          # Render asks for the key instead


def test_dockerfile_runs_the_read_only_demo():
    docker = read("Dockerfile")
    for part in ("DEMO_MODE=1", "AGENT_PROVIDER=groq", "requirements-demo.txt",
                 "seed_demo_data.py", "USER app", "--workers 1", "${PORT:-8080}"):
        assert part in docker


def test_demo_requirements_are_pinned_like_the_full_list():
    full = {line.split("==")[0]: line for line in read("requirements.txt").splitlines() if "==" in line}
    demo = [line for line in read("requirements-demo.txt").splitlines() if "==" in line]
    assert demo and all(full.get(line.split("==")[0]) == line for line in demo)


def test_missing_key_gives_a_friendly_answer(client, monkeypatch):
    app_module.app.config.pop("AGENT_LLM", None)
    monkeypatch.setenv("AGENT_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    body = client.post("/chat", json={"question": "hi"}).get_json()
    assert body["ok"] is False and "GROQ_API_KEY" in body["answer"]
