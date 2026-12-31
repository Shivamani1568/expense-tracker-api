"""Tests for the budget tool, the /budgets API and the receipt tool."""
import db
from agent.agent import run_agent
from agent.budget_tool import check_budget
from agent.llm import FakeLLM
from agent.receipt_tool import scan_receipt
from agent.sql_tool import run_readonly_sql


def count_expenses():
    conn = db.get_connection()
    n = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    conn.close()
    return n


class FakeReader:
    """Pretends to be the OCR receipt reader."""
    def __init__(self, draft=None, error=None):
        self.draft, self.error = draft, error
    def extract(self, image_path):
        if self.error:
            raise RuntimeError(self.error)
        return self.draft


DRAFT = {"amount": 371.0, "date": "2026-12-01", "description": "TSSPDCL",
         "category": "Utilities", "needs_review": []}


# ---------- check_budget ----------

def test_budget_with_limit_given(client, add_expense):
    add_expense(amount=2000, category="Transport", date="2026-12-05")
    add_expense(amount=1400, category="Transport", date="2026-12-20")
    add_expense(amount=999, category="Transport", date="2026-11-30")   # other month
    r = check_budget("Transport", "2026-12", 3000)
    assert r["ok"] is True
    assert r["spent"] == 3400 and r["remaining"] == -400
    assert r["over_budget"] is True and r["percent_used"] == 113.3


def test_budget_uses_saved_limit(client, add_expense):
    client.post("/budgets", json={"category": "Food", "monthly_limit": 5000})
    add_expense(amount=1200, category="Food", date="2026-12-02")
    r = check_budget("food", "2026-12")            # any letter case works
    assert r["limit"] == 5000 and r["remaining"] == 3800 and r["over_budget"] is False


def test_budget_no_spending_is_zero(client):
    r = check_budget("Health", "2026-12", 1000)
    assert r["spent"] == 0 and r["over_budget"] is False


def test_budget_errors(client):
    assert check_budget("Food", "2026-12")["ok"] is False          # no budget saved
    assert check_budget("Pets", "2026-12", 100)["ok"] is False     # unknown category
    assert check_budget("Food", "December", 100)["ok"] is False    # bad month
    assert check_budget("Food", "2026-13", 100)["ok"] is False
    assert check_budget("Food", "2026-12", -5)["ok"] is False
    assert check_budget("Food", "2026-12", "lots")["ok"] is False


# ---------- /budgets API ----------

def test_budgets_api_set_and_list(client):
    assert client.post("/budgets", json={"category": "Food", "monthly_limit": 6000}).status_code == 201
    client.post("/budgets", json={"category": "Food", "monthly_limit": 6500})   # update, not duplicate
    assert client.get("/budgets").get_json() == [{"category": "Food", "monthly_limit": 6500.0}]


def test_budgets_api_validation(client):
    assert client.post("/budgets", json={"category": "Food", "monthly_limit": 0}).status_code == 400
    assert client.post("/budgets", json={"category": "Pets", "monthly_limit": 10}).status_code == 400
    assert client.post("/budgets", json={"category": "Food"}).status_code == 400


def test_sql_tool_can_read_budgets(client):
    client.post("/budgets", json={"category": "Food", "monthly_limit": 6000})
    assert run_readonly_sql("SELECT monthly_limit FROM budgets")["rows"] == [[6000.0]]


# ---------- scan_receipt ----------

def test_scan_receipt_returns_draft():
    r = scan_receipt("photo.jpg", reader=FakeReader(DRAFT))
    assert r["ok"] is True and r["draft"] == DRAFT and "NOT saved" in r["note"]


def test_scan_receipt_errors():
    assert scan_receipt(None, reader=FakeReader(DRAFT))["ok"] is False
    r = scan_receipt("photo.jpg", reader=FakeReader(error="blurry"))
    assert r["ok"] is False and "blurry" in r["error"]


# ---------- agent with the new tools ----------

def call(name, **arguments):
    return {"content": "", "tool_calls": [{"name": name, "arguments": arguments}]}


def test_agent_budget_question(client, add_expense):
    add_expense(amount=3400, category="Transport", date="2026-12-05")
    fake = FakeLLM([call("check_budget", category="Transport", month="2026-12", limit=3000),
                    {"content": "You are ₹400 over.", "tool_calls": []}])
    out = run_agent("Am I over my ₹3,000 travel budget?", llm=fake, today="2026-12-30")
    assert out["steps"][0]["result"]["remaining"] == -400


def test_receipt_tool_only_offered_with_photo(client):
    fake = FakeLLM([{"content": "ok", "tool_calls": []}] * 2)
    run_agent("hi", llm=fake)
    run_agent("hi", llm=fake, image_path="photo.jpg", receipt_reader=FakeReader(DRAFT))
    first = [t["function"]["name"] for t in fake.received[0]["tools"]]
    second = [t["function"]["name"] for t in fake.received[1]["tools"]]
    assert "scan_receipt" not in first and "scan_receipt" in second


def test_scan_without_photo_is_refused(client):
    fake = FakeLLM([call("scan_receipt"), {"content": "No photo.", "tool_calls": []}])
    out = run_agent("scan it", llm=fake)
    assert out["steps"][0]["result"]["ok"] is False and out["draft"] is None


def test_agent_returns_draft_but_never_saves(client):
    before = count_expenses()
    fake = FakeLLM([call("scan_receipt"),
                    {"content": "Draft: ₹371 at TSSPDCL. Please check and press Add.",
                     "tool_calls": []}])
    out = run_agent("add this receipt", llm=fake, image_path="photo.jpg",
                    receipt_reader=FakeReader(DRAFT))
    assert out["draft"] == DRAFT
    assert count_expenses() == before            # nothing was saved


def test_invented_budget_limit_is_ignored(client, add_expense):
    """The model passed limit=10000 though the user never said it: use the saved budget."""
    client.post("/budgets", json={"category": "Food", "monthly_limit": 6000})
    add_expense(amount=6282, category="Food", date="2026-12-03")
    fake = FakeLLM([call("check_budget", category="Food", month="2026-12", limit=10000),
                    {"content": "ok", "tool_calls": []}])
    out = run_agent("Am I over my Food budget this month?", llm=fake, today="2026-12-31")
    assert out["steps"][0]["result"]["limit"] == 6000
    assert out["steps"][0]["result"]["over_budget"] is True


def test_limit_the_user_typed_is_kept(client, add_expense):
    add_expense(amount=1510, category="Transport", date="2026-12-03")
    for question, limit in [("Am I over my ₹3,000 travel budget?", 3000),
                            ("Am I over my 3k travel budget?", 3000)]:
        fake = FakeLLM([call("check_budget", category="Transport", month="2026-12", limit=limit),
                        {"content": "ok", "tool_calls": []}])
        out = run_agent(question, llm=fake, today="2026-12-31")
        assert out["steps"][0]["result"]["limit"] == 3000
