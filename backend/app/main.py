"""Personal Finance Tracker API (local-first, SQLite)."""
from __future__ import annotations

import csv
import io
import os
import shutil
from datetime import date, datetime

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import extract, func, or_
from sqlalchemy.orm import Session

from . import categorizer, models, recurring, schemas
from .database import Base, DATA_DIR, DB_PATH, SessionLocal, engine, get_db
from .importer import parse_csv
from .seed import seed

def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


init_db()  # idempotent; runs at import so tests and uvicorn both get a ready DB

app = FastAPI(title="Personal Finance Tracker", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _month_bounds(month: str) -> tuple[date, date]:
    """'2026-03' -> (2026-03-01, 2026-04-01)"""
    try:
        year, mon = int(month[:4]), int(month[5:7])
    except (ValueError, IndexError):
        raise HTTPException(400, "month must be formatted YYYY-MM")
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


# ---------------------------------------------------------------- import

@app.post("/api/import", response_model=schemas.ImportResponse)
async def import_csv(
    file: UploadFile = File(...),
    account_id: int | None = Form(None),
    bank_profile: str | None = Form(None),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Uploaded file is empty")

    profile = None
    if bank_profile:
        p = db.query(models.ImportProfile).filter(models.ImportProfile.bank == bank_profile).first()
        if not p:
            raise HTTPException(404, f"No import profile named '{bank_profile}'")
        profile = {
            "date_column": p.date_column, "desc_column": p.desc_column,
            "amount_column": p.amount_column, "debit_column": p.debit_column,
            "credit_column": p.credit_column, "date_format": p.date_format,
        }

    try:
        result = parse_csv(raw, filename=file.filename or "", profile=profile)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    # Re-importing the exact same file is a no-op
    prior = db.query(models.ImportBatch).filter(models.ImportBatch.file_hash == result.file_hash).first()
    if prior:
        return schemas.ImportResponse(
            batch_id=prior.id, imported=0, duplicates=len(result.rows),
            detected_mapping=result.detected_mapping,
        )

    batch = models.ImportBatch(filename=file.filename or "upload.csv", file_hash=result.file_hash)
    db.add(batch)
    db.flush()

    existing_keys = {
        k for (k,) in db.query(models.Transaction.dedupe_key)
        .filter(models.Transaction.dedupe_key.in_([r.dedupe_key for r in result.rows]))
        .all()
    }

    rules = categorizer.load_rules(db)
    default_account = account_id or db.query(models.Account.id).order_by(models.Account.id).scalar()

    imported, duplicates = 0, result.duplicates_in_file
    for row in result.rows:
        if row.dedupe_key in existing_keys:
            duplicates += 1
            continue
        db.add(
            models.Transaction(
                date=row.date,
                description=row.description,
                merchant=row.merchant,
                amount=row.amount,
                category_id=categorizer.categorize(row.description, row.merchant, rules),
                account_id=default_account,
                import_batch_id=batch.id,
                dedupe_key=row.dedupe_key,
            )
        )
        imported += 1

    batch.row_count, batch.duplicate_count = imported, duplicates
    db.commit()

    # keep a copy of the raw file (PRD: /data/uploaded_csv)
    uploads = os.path.join(DATA_DIR, "uploaded_csv")
    os.makedirs(uploads, exist_ok=True)
    with open(os.path.join(uploads, f"batch_{batch.id}_{file.filename or 'upload.csv'}"), "wb") as fh:
        fh.write(raw)

    return schemas.ImportResponse(
        batch_id=batch.id, imported=imported, duplicates=duplicates,
        detected_mapping=result.detected_mapping,
    )


# ---------------------------------------------------------------- transactions

@app.get("/api/transactions", response_model=schemas.TransactionPage)
def list_transactions(
    month: str | None = Query(None, description="YYYY-MM"),
    category_id: int | None = None,
    account_id: int | None = None,
    q: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    page: int = 1,
    page_size: int = Query(50, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(models.Transaction)
    if month:
        start, end = _month_bounds(month)
        query = query.filter(models.Transaction.date >= start, models.Transaction.date < end)
    if category_id is not None:
        query = query.filter(models.Transaction.category_id == category_id)
    if account_id is not None:
        query = query.filter(models.Transaction.account_id == account_id)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            models.Transaction.description.ilike(like),
            models.Transaction.merchant.ilike(like),
            models.Transaction.notes.ilike(like),
        ))
    if min_amount is not None:
        query = query.filter(func.abs(models.Transaction.amount) >= abs(min_amount))
    if max_amount is not None:
        query = query.filter(func.abs(models.Transaction.amount) <= abs(max_amount))

    total = query.count()
    items = (
        query.order_by(models.Transaction.date.desc(), models.Transaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return schemas.TransactionPage(total=total, page=page, page_size=page_size, items=items)


@app.patch("/api/transactions/{txn_id}", response_model=schemas.TransactionOut)
def update_transaction(txn_id: int, body: schemas.TransactionUpdate, db: Session = Depends(get_db)):
    txn = db.get(models.Transaction, txn_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")

    if body.category_id is not None and body.category_id != txn.category_id:
        if not db.get(models.Category, body.category_id):
            raise HTTPException(404, "Category not found")
        txn.category_id = body.category_id
        categorizer.learn_rule(db, txn.merchant, body.category_id)  # remember the override
    if body.description is not None:
        txn.description = body.description
    if body.notes is not None:
        txn.notes = body.notes
    if body.date is not None:
        txn.date = body.date
    if body.amount is not None:
        txn.amount = body.amount
    db.commit()
    db.refresh(txn)
    return txn


@app.post("/api/transactions/{txn_id}/split", response_model=list[schemas.TransactionOut])
def split_transaction(txn_id: int, body: schemas.SplitRequest, db: Session = Depends(get_db)):
    txn = db.get(models.Transaction, txn_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")
    if txn.parent_transaction_id:
        raise HTTPException(400, "Cannot split a split")
    if len(body.parts) < 2:
        raise HTTPException(400, "A split needs at least 2 parts")

    total = round(sum(p.amount for p in body.parts), 2)
    if abs(total - round(txn.amount, 2)) > 0.01:
        raise HTTPException(400, f"Split parts total {total}, expected {round(txn.amount, 2)}")

    children = []
    for part in body.parts:
        child = models.Transaction(
            date=txn.date,
            description=part.description or txn.description,
            merchant=txn.merchant,
            amount=part.amount,
            category_id=part.category_id or txn.category_id,
            account_id=txn.account_id,
            import_batch_id=txn.import_batch_id,
            parent_transaction_id=txn.id,
            dedupe_key=None,
        )
        db.add(child)
        children.append(child)

    txn.notes = (txn.notes + " " if txn.notes else "") + "[split]"
    txn.category_id = None
    txn.amount = 0  # parent zeroed; children carry the amounts (keeps sums correct)
    db.commit()
    for c in children:
        db.refresh(c)
    return children


@app.delete("/api/transactions/{txn_id}")
def delete_transaction(txn_id: int, db: Session = Depends(get_db)):
    txn = db.get(models.Transaction, txn_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")
    db.query(models.Transaction).filter(models.Transaction.parent_transaction_id == txn_id).delete()
    db.delete(txn)
    db.commit()
    return {"deleted": txn_id}


# ---------------------------------------------------------------- dashboard

@app.get("/api/dashboard/monthly")
def dashboard_monthly(month: str = Query(..., description="YYYY-MM"), db: Session = Depends(get_db)):
    start, end = _month_bounds(month)
    base = db.query(models.Transaction).filter(
        models.Transaction.date >= start,
        models.Transaction.date < end,
        models.Transaction.amount != 0,
    )

    income = base.with_entities(func.coalesce(func.sum(models.Transaction.amount), 0.0)).filter(
        models.Transaction.amount > 0).scalar()
    expenses = base.with_entities(func.coalesce(func.sum(models.Transaction.amount), 0.0)).filter(
        models.Transaction.amount < 0).scalar()

    breakdown_rows = (
        base.filter(models.Transaction.amount < 0)
        .join(models.Category, isouter=True)
        .with_entities(
            func.coalesce(models.Category.name, "Uncategorized"),
            func.coalesce(models.Category.color, "#B9C2BD"),
            func.sum(models.Transaction.amount),
        )
        .group_by(models.Category.name)
        .all()
    )
    breakdown = sorted(
        ({"category": n, "color": c, "amount": round(abs(a), 2)} for n, c, a in breakdown_rows),
        key=lambda r: r["amount"], reverse=True,
    )

    top_rows = (
        base.filter(models.Transaction.amount < 0)
        .with_entities(models.Transaction.merchant, func.sum(models.Transaction.amount),
                       func.count(models.Transaction.id))
        .group_by(models.Transaction.merchant)
        .order_by(func.sum(models.Transaction.amount).asc())
        .limit(10)
        .all()
    )
    top_merchants = [
        {"merchant": m or "(unknown)", "amount": round(abs(a), 2), "count": c}
        for m, a, c in top_rows
    ]

    balances = (
        db.query(models.Account.name, func.coalesce(func.sum(models.Transaction.amount), 0.0))
        .join(models.Transaction, isouter=True)
        .group_by(models.Account.id)
        .all()
    )

    income, expenses = round(income, 2), round(expenses, 2)
    return {
        "month": month,
        "income": income,
        "expenses": round(abs(expenses), 2),
        "savings": round(income + expenses, 2),  # income - |expenses|
        "net_cash_flow": round(income + expenses, 2),
        "category_breakdown": breakdown,
        "top_merchants": top_merchants,
        "account_balances": [{"account": n, "balance": round(b, 2)} for n, b in balances],
    }


@app.get("/api/dashboard/trend")
def dashboard_trend(months: int = Query(12, le=60), db: Session = Depends(get_db)):
    rows = (
        db.query(
            func.strftime("%Y-%m", models.Transaction.date).label("month"),
            func.coalesce(func.sum(
                func.iif(models.Transaction.amount > 0, models.Transaction.amount, 0)), 0.0),
            func.coalesce(func.sum(
                func.iif(models.Transaction.amount < 0, models.Transaction.amount, 0)), 0.0),
        )
        .group_by("month")
        .order_by("month")
        .all()
    )
    return [
        {"month": m, "income": round(i, 2), "expenses": round(abs(e), 2), "net": round(i + e, 2)}
        for m, i, e in rows[-months:]
    ]


@app.get("/api/recurring")
def list_recurring(db: Session = Depends(get_db)):
    return recurring.detect_recurring(db)


# ---------------------------------------------------------------- export & backup

@app.get("/api/export")
def export_csv(month: str | None = Query(None, description="YYYY-MM"), db: Session = Depends(get_db)):
    query = db.query(models.Transaction).order_by(models.Transaction.date.asc())
    if month:
        start, end = _month_bounds(month)
        query = query.filter(models.Transaction.date >= start, models.Transaction.date < end)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "description", "merchant", "amount", "category", "account", "notes"])
    for t in query.all():
        writer.writerow([
            t.date.isoformat(), t.description, t.merchant, f"{t.amount:.2f}",
            t.category.name if t.category else "", t.account.name if t.account else "", t.notes,
        ])
    buf.seek(0)
    name = f"transactions_{month or 'all'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={name}"},
    )


@app.post("/api/backup")
def backup(db: Session = Depends(get_db)):
    backups = os.path.join(DATA_DIR, "backups")
    os.makedirs(backups, exist_ok=True)
    dest = os.path.join(backups, f"finance_{datetime.now():%Y%m%d_%H%M%S}.db")
    shutil.copy2(DB_PATH, dest)
    return {"backup": dest}


# ---------------------------------------------------------------- reference data

@app.get("/api/categories", response_model=list[schemas.CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(models.Category).order_by(models.Category.name).all()


@app.post("/api/categories", response_model=schemas.CategoryOut)
def create_category(body: schemas.CategoryIn, db: Session = Depends(get_db)):
    cat = models.Category(**body.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@app.get("/api/accounts", response_model=list[schemas.AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(models.Account).order_by(models.Account.name).all()


@app.post("/api/accounts", response_model=schemas.AccountOut)
def create_account(body: schemas.AccountIn, db: Session = Depends(get_db)):
    acct = models.Account(**body.model_dump())
    db.add(acct)
    db.commit()
    db.refresh(acct)
    return acct
