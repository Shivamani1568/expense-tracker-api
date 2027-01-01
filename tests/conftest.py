"""Shared pytest fixtures.

Each test gets its own brand-new SQLite file inside pytest's tmp_path,
so tests never touch your real expenses.db and never depend on each other.
"""
import pytest

import app as app_module
import db


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Point the database helper at a throwaway file for this one test.
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()  # create tables + seed the 9 default categories

    app_module.app.config["TESTING"] = True
    app_module.app.config["DEMO_MODE"] = False   # demo tests switch it on themselves
    # Flask's test client calls the routes in-process: no server, no port.
    with app_module.app.test_client() as client:
        yield client


@pytest.fixture
def add_expense(client):
    """Helper: POST an expense and return the response."""
    def _add(**overrides):
        body = {"amount": 100, "category": "Food",
                "description": "test", "date": "2026-03-21"}
        body.update(overrides)
        return client.post("/expenses", json=body)
    return _add
