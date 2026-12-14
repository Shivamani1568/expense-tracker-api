"""API tests for the Expense Tracker.

Run with:  pytest -v
"""
import pytest


# --- Categories -------------------------------------------------------------

def test_categories_are_seeded(client):
    resp = client.get("/categories")
    assert resp.status_code == 200
    names = {c["name"] for c in resp.get_json()}
    assert {"Food", "Transport", "Housing", "Other"} <= names
    assert len(names) == 9


def test_unknown_category_is_auto_created(client, add_expense):
    resp = add_expense(category="Gym")
    assert resp.status_code == 201
    names = {c["name"] for c in client.get("/categories").get_json()}
    assert "Gym" in names


def test_category_match_is_case_insensitive(client, add_expense):
    resp = add_expense(category="food")
    assert resp.get_json()["category"] == "Food"
    assert len(client.get("/categories").get_json()) == 9  # no duplicate


# --- Create + validation ----------------------------------------------------

def test_create_expense_returns_201_and_body(add_expense):
    resp = add_expense(amount=150, description="Lunch at Biryani house")
    assert resp.status_code == 201
    body = resp.get_json()
    assert isinstance(body["id"], int)
    assert body["amount"] == 150
    assert body["category"] == "Food"
    assert body["description"] == "Lunch at Biryani house"
    assert body["date"] == "2026-03-21"


@pytest.mark.parametrize("amount", [-10, 0, "100"])
def test_rejects_invalid_amount(add_expense, amount):
    resp = add_expense(amount=amount)
    assert resp.status_code == 400
    assert "'amount' must be a positive number" in resp.get_json()["details"]


def test_rejects_missing_fields(client):
    resp = client.post("/expenses", json={"amount": 100})
    assert resp.status_code == 400
    details = resp.get_json()["details"]
    assert "'category' is required" in details
    assert "'date' is required (YYYY-MM-DD)" in details


def test_rejects_non_json_body(client):
    resp = client.post("/expenses", data="not json", content_type="text/plain")
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "Request body must be JSON"


# --- List + filters ---------------------------------------------------------

@pytest.fixture
def four_expenses(add_expense):
    add_expense(amount=150, category="Food", date="2026-03-21")
    add_expense(amount=50, category="Transport", date="2026-03-21")
    add_expense(amount=500, category="Food", date="2026-03-22")
    add_expense(amount=1200, category="Housing", date="2026-03-20")


def test_list_returns_all_newest_first(client, four_expenses):
    data = client.get("/expenses").get_json()
    assert len(data) == 4
    dates = [e["date"] for e in data]
    assert dates == sorted(dates, reverse=True)


def test_filter_by_category(client, four_expenses):
    data = client.get("/expenses?category=Food").get_json()
    assert len(data) == 2
    assert all(e["category"] == "Food" for e in data)


def test_filter_by_date_range(client, four_expenses):
    data = client.get("/expenses?start_date=2026-03-21&end_date=2026-03-21").get_json()
    assert sorted(e["amount"] for e in data) == [50, 150]


# --- Single expense + delete -----------------------------------------------

def test_get_single_expense(client, add_expense):
    new_id = add_expense().get_json()["id"]
    resp = client.get(f"/expenses/{new_id}")
    assert resp.status_code == 200
    assert resp.get_json()["id"] == new_id


def test_get_missing_expense_returns_404(client):
    assert client.get("/expenses/999").status_code == 404


def test_delete_expense(client, add_expense):
    new_id = add_expense().get_json()["id"]
    assert client.delete(f"/expenses/{new_id}").status_code == 200
    assert client.get(f"/expenses/{new_id}").status_code == 404


def test_delete_missing_expense_returns_404(client):
    assert client.delete("/expenses/999").status_code == 404


# --- Summary ----------------------------------------------------------------

def test_summary_on_empty_db(client):
    data = client.get("/expenses/summary").get_json()
    assert data == {"by_category": [], "grand_total": 0, "total_count": 0}


def test_summary_totals_by_category(client, four_expenses):
    data = client.get("/expenses/summary").get_json()
    totals = {row["category"]: row["total"] for row in data["by_category"]}
    assert totals == {"Housing": 1200, "Food": 650, "Transport": 50}
    assert data["grand_total"] == 1900
    assert data["total_count"] == 4


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: grand_total/total_count ignore start_date/end_date",
)
def test_summary_grand_total_respects_date_filter(client, four_expenses):
    data = client.get("/expenses/summary?start_date=2026-03-21&end_date=2026-03-21").get_json()
    # by_category IS filtered correctly (Food 150 + Transport 50)...
    assert sum(row["total"] for row in data["by_category"]) == 200
    # ...but the grand total is computed over ALL expenses.
    assert data["grand_total"] == 200
    assert data["total_count"] == 2
