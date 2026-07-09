"""Auto-categorization engine.

Matching priority (per PRD): 1) exact keyword  2) regex  3) fuzzy merchant match.
When a user manually re-categorizes a transaction, a 'learned' rule is stored so
future imports of the same merchant map automatically.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from . import models

FUZZY_THRESHOLD = 0.86


def load_rules(db: Session) -> list[models.CategoryRule]:
    return (
        db.query(models.CategoryRule)
        .order_by(models.CategoryRule.priority.asc(), models.CategoryRule.id.asc())
        .all()
    )


def categorize(description: str, merchant: str, rules: list[models.CategoryRule]) -> int | None:
    """Return category_id or None. description/merchant compared case-insensitively."""
    text = f"{description} {merchant}".upper()

    # Pass 1: exact keyword containment
    for rule in rules:
        if rule.match_type == "keyword" and rule.keyword.upper() in text:
            return rule.category_id

    # Pass 2: regex
    for rule in rules:
        if rule.match_type == "regex":
            try:
                if re.search(rule.keyword, text, flags=re.IGNORECASE):
                    return rule.category_id
            except re.error:
                continue

    # Pass 3: fuzzy merchant match against keyword rules
    for rule in rules:
        if rule.match_type != "keyword":
            continue
        ratio = SequenceMatcher(None, rule.keyword.upper(), merchant.upper()).ratio()
        if ratio >= FUZZY_THRESHOLD:
            return rule.category_id
    return None


def learn_rule(db: Session, merchant: str, category_id: int) -> None:
    """Remember a user override: merchant -> category, at high priority."""
    if not merchant:
        return
    existing = (
        db.query(models.CategoryRule)
        .filter(models.CategoryRule.keyword == merchant, models.CategoryRule.source == "learned")
        .first()
    )
    if existing:
        existing.category_id = category_id
    else:
        db.add(
            models.CategoryRule(
                keyword=merchant,
                match_type="keyword",
                category_id=category_id,
                priority=10,  # learned rules beat defaults
                source="learned",
            )
        )
    db.commit()
