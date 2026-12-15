# Expense Tracker

A full-stack personal expense tracker that lets you log expenses, categorize them, filter by category or date, and see spending summaries with visual charts — all from a clean, dark-themed UI.

**New: Scan a receipt.** Upload a receipt photo and the app fills in a *draft* expense (amount, date, shop, category) using local OCR plus a small model I trained, with no paid API. You check it and press Save. See [Receipt scanning](#receipt-scanning-receipt-to-expense) for how it works and how accurate it is.

![tests](https://github.com/Shivamani1568/expense-tracker-api/actions/workflows/tests.yml/badge.svg)

**Live Demo:** [https://expense-tracker-d3ms.onrender.com](https://expense-tracker-d3ms.onrender.com)

![Expense Tracker Screenshot](screenshot.png)

---

## Features

- **Add Expenses** — log amount, category, description, and date
- **Category Dropdown** — 9 built-in categories (Food, Transport, Housing, etc.) with auto-creation for new ones
- **Expense List** — view all expenses in a table with color-coded category badges
- **Filter & Search** — filter expenses by category, start date, or end date
- **Delete Expenses** — remove any expense with one click
- **Spending Summary** — see total spent, expense count, and top category at a glance
- **Category Bar Chart** — visual breakdown of spending by category
- **Toast Notifications** — instant feedback when adding or deleting expenses
- **Responsive Design** — works on desktop and mobile
- **Input Validation** — prevents invalid data (negative amounts, missing fields)
- **Scan a Receipt** — photo → draft expense, reviewed by you before saving (runs offline)

---

## Tech Stack

| Layer      | Technology          |
|------------|---------------------|
| Backend    | Python, Flask       |
| Database   | SQLite              |
| Frontend   | HTML, CSS, JavaScript |
| Deployment | Render              |
| Server     | Gunicorn            |

---

## API Endpoints

| Method   | Endpoint              | Description                          |
|----------|-----------------------|--------------------------------------|
| `GET`    | `/`                   | Serve the frontend UI                |
| `GET`    | `/categories`         | List all categories                  |
| `POST`   | `/expenses`           | Add a new expense                    |
| `GET`    | `/expenses`           | List all expenses (with filters)     |
| `GET`    | `/expenses/<id>`      | Get a single expense                 |
| `DELETE` | `/expenses/<id>`      | Delete an expense                    |
| `GET`    | `/expenses/summary`   | Get spending totals by category      |
| `POST`   | `/receipts/extract`   | Read a receipt photo → draft expense (not saved) |

### Query Parameters for Filtering

- `GET /expenses?category=Food` — filter by category
- `GET /expenses?start_date=2026-03-01&end_date=2026-03-31` — filter by date range
- `GET /expenses/summary?start_date=2026-03-01&end_date=2026-03-31` — summary for a date range

---

## How to Run Locally

### Prerequisites

- Python 3.12 or higher (scikit-learn 1.10 needs 3.12+)
- pip (Python package manager)

### Step-by-Step Setup

**1. Clone the repository**

```bash
git clone https://github.com/Shivamani1568/expense-tracker-api.git
cd expense-tracker-api
```

**2. Create a virtual environment**

```bash
python3 -m venv venv
source venv/bin/activate
```

On Windows:
```bash
venv\Scripts\activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Start the server**

```bash
python app.py
```

You should see:
```
✓ Database ready at expenses.db
🚀  Expense Tracker API running on http://localhost:8080
```

**5. Open the app**

Go to [http://localhost:8080](http://localhost:8080) in your browser.

---

## Testing with curl

```bash
# Add an expense
curl -X POST http://localhost:8080/expenses \
  -H "Content-Type: application/json" \
  -d '{"amount": 150, "category": "Food", "description": "Lunch at Biryani house", "date": "2026-03-21"}'

# List all expenses
curl http://localhost:8080/expenses

# Filter by category
curl "http://localhost:8080/expenses?category=Food"

# Get spending summary
curl http://localhost:8080/expenses/summary

# Delete an expense
curl -X DELETE http://localhost:8080/expenses/1

# List categories
curl http://localhost:8080/categories
```

### Automated Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

61 pytest tests cover every API endpoint (validation, filters, 404s, summary totals, receipt upload limits) and the receipt pipeline (date and amount parsing, scoring, the regex baseline, the trained model, OCR, and the Gemini client with a fake API). They use Flask's test client and a fresh temporary SQLite file per test, so no server needs to be running and your local `expenses.db` is never touched.

Writing these tests uncovered a bug: `/expenses/summary` filtered `by_category` by date but computed `grand_total` and `total_count` over all expenses. It is fixed, and `test_summary_grand_total_respects_date_filter` guards against it coming back.

GitHub Actions runs the suite on every push and pull request (Python 3.12 and 3.13).

---

## Receipt Scanning (Receipt-to-Expense)

### How it works

```
photo ──► local OCR (RapidOCR, CPU) ──► text ──► regex rules ─────────► shop name, date
                                              ├─► my trained model ───► total amount
                                              └─► keyword rules ──────► suggested category
                                                         │
                                                         ▼
                                   draft shown in the form → user checks → Add Expense
```

- **No paid API and no quota.** OCR models ship inside the `rapidocr` pip package and run on the CPU.
- **Own model for the total:** every amount on the receipt is a candidate. 19 simple features (is "TOTAL" nearby? "CASH"/"CHANGE"? biggest amount? position?) feed a scikit-learn logistic regression that picks the real total. Trained on 570 SROIE receipts (050–625).
- **Human in the loop:** `/receipts/extract` never writes to the database. Uploads are jpg/png ≤ 5 MB and are deleted right after reading.

### Evaluation

Test set: the first 50 receipts of the public [SROIE](https://github.com/zzzDavid/ICDAR-2019-SROIE) dataset (scanned Malaysian shop receipts). 2 are skipped because their answers can't be parsed, leaving **48**. They were never used for training.

| Extractor | Text source | Merchant | Date | Total |
|---|---|---|---|---|
| Regex baseline | dataset's clean transcripts | 83.3% | 100% | 56.2% |
| Regex + **my model** | dataset's clean transcripts | 83.3% | 100% | 70.8% |
| Regex baseline | **our own OCR of the photo** | 79.2% | 97.9% | 60.4% |
| Regex + **my model** (what the app uses) | **our own OCR of the photo** | 79.2% | 97.9% | **68.8%** |
| Gemini `gemini-4-hydrogen` (photo → JSON) | photo | 16/16 | 16/16 | 16/16 |

- Scoring: merchant = fuzzy match ≥ 0.8 after lower-casing and removing punctuation, date = exact, total = within 0.01.
- Speed: OCR takes about 1–2 s per photo on a laptop CPU, and the model under 1 ms.
- **Gemini:** the free tier hit quota (429) and overload (503) errors, so only 16 of 48 receipts were answered. All 16 were correct, but 16 is a small sample, and SROIE has been public since 2019, so it may be in Gemini's training data. Gemini is kept as optional code (`receipts/gemini_extractor.py`, with retries, a 60 s timeout and a cache). The app doesn't use it.

Reproduce:

```bash
pip install -r requirements-dev.txt
python scripts/download_sroie.py --count 50              # test images + answers
python scripts/download_sroie.py --count 626 --no-images # training text + answers
python scripts/train_total_model.py
python scripts/evaluate.py --extractor regex --text ocr
python scripts/evaluate.py --extractor model --text ocr
```

### Known limitations

- About 1 in 3 totals is still wrong. Common mistakes are picking the pre-tax amount or the cash handed over. That's why every draft is reviewed before saving.
- The test receipts are Malaysian (RM, day-first dates). Indian receipts and bills have only been tried by hand, not measured.
- Categories come from a short keyword list, not a model.
- Scanning needs Python 3.12+, and the app's memory use peaked at about 490 MB while scanning 3 receipts (measured on Linux). That's close to the limit of small free hosting plans such as Render's free tier, so scanning is tested locally and may not work on the live demo.

---

## Database Schema

```sql
categories
├── id          INTEGER PRIMARY KEY
├── name        TEXT NOT NULL UNIQUE
└── created_at  TEXT DEFAULT datetime('now')

expenses
├── id          INTEGER PRIMARY KEY
├── amount      REAL NOT NULL CHECK (amount > 0)
├── category_id INTEGER → categories(id)
├── description TEXT
├── date        TEXT NOT NULL (YYYY-MM-DD)
└── created_at  TEXT DEFAULT datetime('now')
```

- Foreign key constraint between expenses and categories
- Indexed on `date` and `category_id` for fast filtering
- 9 default categories seeded on first run

---

## Project Structure

```
expense-tracker-api/
├── app.py              ← Flask server with all API routes + frontend serving
├── db.py               ← SQLite database setup, connection helper, seed data
├── index.html          ← Frontend UI (dark theme, charts, filters)
├── receipts/           ← Receipt-to-Expense: OCR, parsing, regex, trained model, scoring
├── scripts/            ← download SROIE, train the model, evaluate extractors
├── models/             ← trained total-picker (scikit-learn, ~1 KB)
├── tests/              ← pytest suite (API, receipts, scoring, model, OCR)
├── .github/workflows/
│   └── tests.yml       ← CI: runs pytest on every push / PR
├── pytest.ini          ← pytest configuration
├── requirements.txt    ← Python dependencies
├── requirements-dev.txt← Test dependencies (pytest)
├── .gitignore          ← Excludes venv, __pycache__, .db files
└── README.md           ← This file
```

---

## What I Learned Building This

- Designing a REST API with proper HTTP methods and status codes
- Connecting a Flask backend to a SQLite database
- Writing SQL queries with JOINs, GROUP BY, and aggregate functions
- Building a frontend that talks to an API using `fetch()`
- Handling CORS for cross-origin requests
- Input validation and error handling
- Deploying a full-stack app to Render
- Writing automated API tests
- Measuring before building: a regex baseline and a scoring harness came before any model
- Training a small classifier on a real dataset with a held-out test set
- Working around an unreliable free LLM API (retries, timeouts, caching), then choosing a local approach

---

## Future Improvements

- Switch to PostgreSQL for persistent data in production
- Add user authentication (login/signup)
- Monthly budget limits with warnings
- Edit/update existing expenses
- Export expenses to CSV
- Dark/light theme toggle

---

## Author

**Karthik Sanjeevuni** — [GitHub](https://github.com/Shivamani1568)
