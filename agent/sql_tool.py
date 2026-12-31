"""Read-only SQL tool for the AI agent.

The AI writes a SQL query; this file runs it SAFELY.
Four locks, so even a bad or tricked query cannot change your data:

  Lock 1  Only ONE statement, and it must start with SELECT or WITH.
  Lock 2  The database file is opened in read-only mode (SQLite itself refuses writes).
  Lock 3  An "authorizer" lets the query read only the expenses, categories and budgets tables.
  Lock 4  Limits: at most 50 rows back, and long-running queries are stopped.
"""
import sqlite3

import db

ALLOWED_TABLES = {"expenses", "categories", "budgets"}
MAX_ROWS = 50
MAX_STEPS = 200_000          # SQLite work units before we stop a runaway query


def _check_query_text(query):
    """Lock 1: return an error message, or None if the text looks OK."""
    if not isinstance(query, str) or not query.strip():
        return "Query is empty."
    q = query.strip().rstrip(";").strip()
    if ";" in q:
        return "Only one SQL statement is allowed."
    first_word = q.split(None, 1)[0].upper()
    if first_word not in ("SELECT", "WITH"):
        return "Only SELECT queries are allowed."
    return None


def _make_authorizer(real_tables):
    """Lock 3: SQLite calls this function for every step of the query.

    real_tables = the actual tables in the database file. A WITH query also
    "reads" its own temporary names (like n or t), so those are allowed;
    real tables are allowed only if they are in ALLOWED_TABLES.
    """
    def _authorizer(action, arg1, arg2, db_name, trigger):
        if action == sqlite3.SQLITE_READ:
            table = (arg1 or "").lower()            # arg1 = table name being read
            if table.startswith("sqlite_"):
                return sqlite3.SQLITE_DENY          # hidden system tables
            if table in real_tables and table not in ALLOWED_TABLES:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION,
                      sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY    # anything else (INSERT, DELETE, PRAGMA...) is blocked
    return _authorizer


def run_readonly_sql(query, max_rows=MAX_ROWS):
    """Run one SELECT query and return a dict the AI can read.

    Success: {"ok": True, "columns": [...], "rows": [[...], ...], "truncated": False}
    Failure: {"ok": False, "error": "reason"}
    """
    problem = _check_query_text(query)
    if problem:
        return {"ok": False, "error": problem}

    # Lock 2: mode=ro means read-only at the file level.
    conn = sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True)
    try:
        real_tables = {r[0].lower() for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        conn.set_authorizer(_make_authorizer(real_tables))

        # Lock 4a: count work steps; returning 1 aborts the query.
        steps = {"n": 0}
        def _progress():
            steps["n"] += 1
            return 1 if steps["n"] > MAX_STEPS // 1000 else 0
        conn.set_progress_handler(_progress, 1000)

        cur = conn.execute(query.strip().rstrip(";"))
        columns = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchmany(max_rows + 1)          # Lock 4b: one extra to detect "too many"
        truncated = len(rows) > max_rows
        return {
            "ok": True,
            "columns": columns,
            "rows": [list(r) for r in rows[:max_rows]],
            "truncated": truncated,
        }
    except sqlite3.DatabaseError as e:
        msg = str(e)
        if "interrupted" in msg:
            msg = "Query took too long and was stopped."
        elif "not authorized" in msg or "prohibited" in msg:
            msg = "Query tried to use something that is not allowed."
        return {"ok": False, "error": msg}
    finally:
        conn.close()
