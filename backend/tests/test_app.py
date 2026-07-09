"""End-to-end tests against a temporary database."""
import os
import tempfile

os.environ["FINANCE_DATA_DIR"] = tempfile.mkdtemp()  # must be set before app import

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.importer import normalize_merchant, parse_csv  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(HERE, "sample_data")

client = TestClient(app)


def _upload(name: str):
    with open(os.path.join(SAMPLES, name), "rb") as fh:
        return client.post("/api/import", files={"file": (name, fh, "text/csv")})


# ------------------------------------------------ importer unit tests

def test_merchant_normalization():
    assert normalize_merchant("AMZN Mktp US*2XJ3") == "AMZN MKTP US"
    assert normalize_merchant("STARBUCKS #1234") == "STARBUCKS"
    assert normalize_merchant("UBER *TRIP 8842") == "UBER TRIP"


def test_parse_signed_amount_format():
    with open(os.path.join(SAMPLES, "bank_a.csv"), "rb") as fh:
        result = parse_csv(fh.read())
    assert result.detected_mapping["date"] == "Date"
    assert result.detected_mapping["amount"] == "Amount"
    assert result.duplicates_in_file == 1  # duplicated Netflix row
    amounts = {r.description: r.amount for r in result.rows}
    assert amounts["PAYROLL ACME CORP"] == 3200.00
    assert amounts["STARBUCKS #1234"] == -7.50


def test_parse_debit_credit_format():
    with open(os.path.join(SAMPLES, "bank_b.csv"), "rb") as fh:
        result = parse_csv(fh.read())
    assert result.detected_mapping["debit"] == "Debit"
    assert result.detected_mapping["credit"] == "Credit"
    amounts = {r.description: r.amount for r in result.rows}
    assert amounts["Amazon"] == -25.99                       # debit -> negative
    assert amounts["Zelle Transfer From Tenant"] == 1850.00  # credit -> positive
    assert all(r.date.month == 3 and r.date.year == 2026 for r in result.rows)


def test_bad_csv_rejected():
    resp = client.post("/api/import", files={"file": ("x.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert resp.status_code == 422


# ------------------------------------------------ import API + dedup

def test_import_and_cross_file_dedup():
    resp = _upload("bank_a.csv")
    assert resp.status_code == 200
    body = resp.json()
    assert body["imported"] == 8
    assert body["duplicates"] == 1

    resp = _upload("bank_a.csv")  # identical file -> nothing new
    assert resp.json()["imported"] == 0

    assert _upload("bank_b.csv").json()["imported"] == 5
    assert _upload("multi_month.csv").json()["imported"] == 9  # Netflix 03-05 already imported via bank_a


def test_auto_categorization_applied():
    txns = client.get("/api/transactions", params={"q": "starbucks"}).json()["items"]
    cats = {c["id"]: c["name"] for c in client.get("/api/categories").json()}
    assert cats[txns[0]["category_id"]] == "Food & Drink"

    rent = client.get("/api/transactions", params={"q": "rent"}).json()["items"]
    assert all(cats[t["category_id"]] == "Housing" for t in rent)


# ------------------------------------------------ filters & editing

def test_filters():
    resp = client.get("/api/transactions", params={"month": "2026-03", "min_amount": 1000})
    assert all(abs(t["amount"]) >= 1000 for t in resp.json()["items"])
    resp = client.get("/api/transactions", params={"q": "uber"})
    assert resp.json()["total"] >= 1


def test_manual_edit_learns_rule():
    txn = client.get("/api/transactions", params={"q": "RANDOM STORE"}).json()["items"][0]
    assert txn["category_id"] is None
    shopping = next(c for c in client.get("/api/categories").json() if c["name"] == "Shopping")

    resp = client.patch(f"/api/transactions/{txn['id']}", json={"category_id": shopping["id"]})
    assert resp.json()["category_id"] == shopping["id"]

    # a future import of the same merchant is now auto-categorized
    new_csv = b"Date,Description,Amount\n2026-04-01,RANDOM STORE 99,-10.00\n"
    client.post("/api/import", files={"file": ("later.csv", new_csv, "text/csv")})
    later = client.get("/api/transactions", params={"q": "RANDOM STORE 99"}).json()["items"][0]
    assert later["category_id"] == shopping["id"]


def test_split_transaction():
    groceries = client.get("/api/transactions", params={"q": "SHOPRITE"}).json()["items"][0]
    cats = {c["name"]: c["id"] for c in client.get("/api/categories").json()}
    parts = [
        {"amount": -100.00, "category_id": cats["Groceries"]},
        {"amount": -42.33, "category_id": cats["Shopping"], "description": "household items"},
    ]
    resp = client.post(f"/api/transactions/{groceries['id']}/split", json={"parts": parts})
    assert resp.status_code == 200
    children = resp.json()
    assert len(children) == 2
    assert round(sum(c["amount"] for c in children), 2) == -142.33

    bad = client.post(f"/api/transactions/{children[0]['id']}/split",
                      json={"parts": [{"amount": -1}, {"amount": -99}]})
    assert bad.status_code == 400


# ------------------------------------------------ dashboard / recurring / export

def test_dashboard_monthly_math():
    dash = client.get("/api/dashboard/monthly", params={"month": "2026-03"}).json()
    assert dash["income"] > 0 and dash["expenses"] > 0
    assert dash["savings"] == round(dash["income"] - dash["expenses"], 2)
    assert dash["category_breakdown"][0]["amount"] >= dash["category_breakdown"][-1]["amount"]
    assert len(dash["top_merchants"]) <= 10


def test_trend():
    trend = client.get("/api/dashboard/trend").json()
    months = [row["month"] for row in trend]
    assert months == sorted(months)
    assert {"2026-01", "2026-02", "2026-03"} <= set(months)


def test_recurring_detection():
    recurring = client.get("/api/recurring").json()
    merchants = {r["merchant"] for r in recurring}
    assert "NETFLIXCOM" in merchants
    assert "RENT PAYMENT" in merchants
    assert "PAYROLL ACME" in merchants
    assert "RANDOM STORE" not in merchants  # only appears once


def test_export():
    resp = client.get("/api/export", params={"month": "2026-03"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "STARBUCKS" in resp.text


def test_backup():
    resp = client.post("/api/backup")
    assert os.path.exists(resp.json()["backup"])
