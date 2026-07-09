"""Recurring transaction detection.

A merchant is recurring if it appears in >= 3 distinct months with a roughly
monthly cadence (median gap 25-35 days) and stable amounts
(std/mean < 15%, or identical amounts).
"""
from __future__ import annotations

from statistics import mean, median, pstdev

from sqlalchemy.orm import Session

from . import models

MIN_MONTHS = 3
AMOUNT_VARIATION = 0.15


def detect_recurring(db: Session) -> list[dict]:
    txns = (
        db.query(models.Transaction)
        .filter(models.Transaction.parent_transaction_id.is_(None))
        .order_by(models.Transaction.date.asc())
        .all()
    )
    by_merchant: dict[str, list[models.Transaction]] = {}
    for t in txns:
        if t.merchant:
            by_merchant.setdefault(t.merchant, []).append(t)

    results = []
    recurring_ids = set()
    for merchant, items in by_merchant.items():
        months = {(t.date.year, t.date.month) for t in items}
        if len(months) < MIN_MONTHS:
            continue

        amounts = [abs(t.amount) for t in items]
        avg = mean(amounts)
        if avg == 0:
            continue
        if len(set(amounts)) > 1 and pstdev(amounts) / avg > AMOUNT_VARIATION:
            continue

        gaps = [
            (items[i].date - items[i - 1].date).days
            for i in range(1, len(items))
            if (items[i].date - items[i - 1].date).days > 0
        ]
        if gaps and not 25 <= median(gaps) <= 35:
            continue

        recurring_ids.update(t.id for t in items)
        last = items[-1]
        results.append(
            {
                "merchant": merchant,
                "average_amount": round(mean(t.amount for t in items), 2),
                "occurrences": len(items),
                "months": len(months),
                "last_date": last.date.isoformat(),
                "category": last.category.name if last.category else None,
            }
        )

    # persist flags
    db.query(models.Transaction).filter(models.Transaction.is_recurring.is_(True)).update(
        {"is_recurring": False}, synchronize_session=False
    )
    if recurring_ids:
        db.query(models.Transaction).filter(models.Transaction.id.in_(recurring_ids)).update(
            {"is_recurring": True}, synchronize_session=False
        )
    db.commit()
    return sorted(results, key=lambda r: abs(r["average_amount"]), reverse=True)
