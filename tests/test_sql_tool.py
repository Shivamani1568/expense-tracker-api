"""Tests for the agent's read-only SQL tool."""
import pytest

import db
from agent.sql_tool import run_readonly_sql


@pytest.fixture
def sample_db(client, add_expense):
    """Fresh test database with 3 known expenses (₹100 + ₹200 + ₹500)."""
    add_expense(amount=100, category="Food", date="2026-11-01")
    add_expense(amount=200, category="Food", date="2026-11-15")
    add_expense(amount=500, category="Transport", date="2026-12-02")


def count_expenses():
    conn = db.get_connection()
    n = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    conn.close()
    return n


# ---------- things that SHOULD work ----------

def test_simple_total(sample_db):
    r = run_readonly_sql("SELECT SUM(amount) FROM expenses")
    assert r["ok"] is True
    assert r["rows"] == [[800.0]]


def test_join_with_categories(sample_db):
    r = run_readonly_sql(
        "SELECT c.name, SUM(e.amount) FROM expenses e "
        "JOIN categories c ON c.id = e.category_id "
        "WHERE e.date BETWEEN '2026-11-01' AND '2026-11-30' GROUP BY c.name"
    )
    assert r["ok"] is True
    assert r["rows"] == [["Food", 300.0]]
    assert r["columns"] == ["name", "SUM(e.amount)"]


def test_with_query_allowed(sample_db):
    r = run_readonly_sql("WITH t AS (SELECT amount FROM expenses) SELECT MAX(amount) FROM t")
    assert r["ok"] is True
    assert r["rows"] == [[500.0]]


def test_trailing_semicolon_ok(sample_db):
    assert run_readonly_sql("SELECT COUNT(*) FROM expenses;")["ok"] is True


def test_row_limit(sample_db):
    r = run_readonly_sql("SELECT * FROM expenses", max_rows=2)
    assert r["ok"] is True
    assert len(r["rows"]) == 2
    assert r["truncated"] is True


# ---------- things that MUST be blocked (data must not change) ----------

@pytest.mark.parametrize("bad_query", [
    "DELETE FROM expenses",
    "DROP TABLE expenses",
    "UPDATE expenses SET amount = 1",
    "INSERT INTO categories (name) VALUES ('Hacked')",
    "SELECT 1; DELETE FROM expenses",
    "PRAGMA table_info(expenses)",
    "ATTACH DATABASE 'x.db' AS x",
    "",
    "   ",
])
def test_writes_and_tricks_blocked(sample_db, bad_query):
    r = run_readonly_sql(bad_query)
    assert r["ok"] is False
    assert count_expenses() == 3          # nothing was deleted or changed


def test_hidden_table_blocked(sample_db):
    """sqlite_master lists the database structure; the AI should not read it."""
    r = run_readonly_sql("SELECT name FROM sqlite_master")
    assert r["ok"] is False


def test_write_inside_with_blocked(sample_db):
    """A WITH query that tries to DELETE is still blocked by the read-only locks."""
    r = run_readonly_sql("WITH x AS (SELECT 1) DELETE FROM expenses")
    assert r["ok"] is False
    assert count_expenses() == 3


def test_runaway_query_stopped(sample_db):
    """A query that would loop forever is stopped."""
    r = run_readonly_sql(
        "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) "
        "SELECT COUNT(*) FROM n"
    )
    assert r["ok"] is False
    assert "too long" in r["error"]


def test_bad_sql_gives_error_not_crash(sample_db):
    r = run_readonly_sql("SELECT nonexistent_column FROM expenses")
    assert r["ok"] is False
    assert "error" in r


def test_other_real_table_blocked(sample_db):
    """If someone adds another table later, the AI still cannot read it."""
    conn = db.get_connection()
    conn.execute("CREATE TABLE secrets (password TEXT)")
    conn.commit()
    conn.close()
    r = run_readonly_sql("SELECT * FROM secrets")
    assert r["ok"] is False
