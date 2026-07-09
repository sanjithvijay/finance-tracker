# Ledger — Local-First Personal Finance Tracker

A private, offline personal finance tracker that imports bank CSV exports, normalizes and auto-categorizes transactions, and gives you a monthly dashboard. Everything runs on your Mac; all data lives in a single SQLite file at `data/finance.db`. No cloud, no accounts, no telemetry.

**Stack:** FastAPI + SQLite + Pandas (backend) · Next.js 14 + Tailwind + Recharts (frontend)

## Quick start (macOS)

```bash
brew install python node        # if not already installed

# Backend
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install

# Run both (from the project root)
cd ..
./run.sh
```

Open http://localhost:3000. The frontend proxies `/api/*` to the FastAPI server on port 8000, so there are no CORS headaches.

Run the backend alone with `uvicorn app.main:app --reload` from `backend/` — interactive API docs at http://localhost:8000/docs.

## Features

- **CSV import engine** — drag-and-drop upload; auto-detects delimiter, headers, and date format (ISO, MM/DD/YYYY, DD/MM/YYYY); handles both single signed-amount columns and separate Debit/Credit columns; normalizes signs (debit = negative, credit = positive); merchant name cleanup (`AMZN Mktp US*2XJ3` → `AMZN MKTP US`).
- **Duplicate detection** — same date + amount + normalized merchant is skipped, both within a file and against everything already imported. Re-uploading an identical file (matched by SHA-256) is a no-op.
- **Import profiles** — save per-bank column mappings in the `import_profiles` table for exports the auto-detector can't figure out; pass `bank_profile=<name>` on import.
- **Auto-categorization** — keyword → regex → fuzzy merchant matching against a rules table, seeded with ~50 common merchants. When you re-categorize a transaction manually, a high-priority "learned" rule is stored so future imports of that merchant are categorized automatically.
- **Dashboard** — monthly income / expenses / savings, category pie, 12-month trend line, top-10 merchants, recurring items, per-account balances.
- **Search & filters** — by month, category, account, merchant text, and amount range.
- **Manual editing** — inline category changes; transaction splits (e.g. Costco $200 → groceries $150 + household $50) with child rows linked via `parent_transaction_id`.
- **Recurring detection** — merchants appearing in 3+ months with monthly cadence and stable amounts (rent, salary, Netflix…).
- **Export & backup** — filtered CSV export; `POST /api/backup` copies the SQLite file to `data/backups/`.

## API

| Endpoint | Description |
|---|---|
| `POST /api/import` | Upload a CSV (`file`, optional `account_id`, `bank_profile`) → `{imported, duplicates}` |
| `GET /api/transactions` | Filters: `month`, `category_id`, `account_id`, `q`, `min_amount`, `max_amount`, paging |
| `PATCH /api/transactions/{id}` | Edit description / category / notes / date / amount |
| `POST /api/transactions/{id}/split` | Split into parts that sum to the original amount |
| `DELETE /api/transactions/{id}` | Delete (and its split children) |
| `GET /api/dashboard/monthly?month=YYYY-MM` | Summary, category breakdown, top merchants, balances |
| `GET /api/dashboard/trend?months=12` | Monthly income/expense/net series |
| `GET /api/recurring` | Detected recurring merchants (also flags transactions) |
| `GET /api/export?month=` | CSV download |
| `POST /api/backup` | Snapshot the database |
| `GET/POST /api/categories`, `/api/accounts` | Reference data |

## Project layout

```
finance-tracker/
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI routes
│   │   ├── models.py       # SQLAlchemy schema
│   │   ├── schemas.py      # Pydantic request/response models
│   │   ├── importer.py     # CSV parsing / normalization / dedup
│   │   ├── categorizer.py  # rule matching + learning
│   │   ├── recurring.py    # recurring detection
│   │   ├── seed.py         # default categories & rules
│   │   └── database.py     # SQLite setup (WAL, FK pragmas)
│   ├── tests/              # pytest suite (14 tests)
│   └── sample_data/        # two bank formats + multi-month sample
├── frontend/               # Next.js app: dashboard, transactions, import
├── data/                   # finance.db, uploaded CSVs, backups (all local)
└── run.sh
```

## Tests

```bash
cd backend && python -m pytest tests/ -v
```

Covers parsing of both bank formats, date/amount normalization, in-file and cross-file dedup, auto-categorization, rule learning from overrides, splits, dashboard math, recurring detection, export, and backup.

## Notes

- Performance: indexed on `date`, `category_id`, `description`, `merchant`, `dedupe_key`; SQLite in WAL mode. Comfortable well past 100k transactions.
- Try it immediately: import `backend/sample_data/bank_a.csv` and `bank_b.csv` from the Import page.
- Optional hardening: swap SQLite for SQLCipher if you want the database file encrypted at rest (macOS FileVault already covers full-disk encryption).
