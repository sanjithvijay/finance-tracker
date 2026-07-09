"""Default categories and starter categorization rules."""
from sqlalchemy.orm import Session

from . import models

DEFAULT_CATEGORIES = [
    # (name, color, is_income)
    ("Income", "#1F7A5C", True),
    ("Food & Drink", "#C88A2D", False),
    ("Groceries", "#7A9A3B", False),
    ("Shopping", "#8E6CB8", False),
    ("Transport", "#3B7EA1", False),
    ("Housing", "#A15A3B", False),
    ("Utilities", "#5A7D8C", False),
    ("Subscriptions", "#B84C6C", False),
    ("Health", "#4C9E8F", False),
    ("Entertainment", "#C2603A", False),
    ("Travel", "#4867B0", False),
    ("Fees", "#7D7D7D", False),
    ("Transfers", "#9AA5A0", False),
    ("Uncategorized", "#B9C2BD", False),
]

DEFAULT_RULES = [
    # (keyword, category)
    ("PAYROLL", "Income"), ("DIRECT DEP", "Income"), ("SALARY", "Income"),
    ("STARBUCKS", "Food & Drink"), ("DUNKIN", "Food & Drink"), ("MCDONALD", "Food & Drink"),
    ("CHIPOTLE", "Food & Drink"), ("DOORDASH", "Food & Drink"), ("GRUBHUB", "Food & Drink"),
    ("WHOLE FOODS", "Groceries"), ("TRADER JOE", "Groceries"), ("COSTCO", "Groceries"),
    ("SHOPRITE", "Groceries"), ("WEGMANS", "Groceries"), ("ALDI", "Groceries"),
    ("AMAZON", "Shopping"), ("AMZN", "Shopping"), ("TARGET", "Shopping"), ("WALMART", "Shopping"),
    ("UBER", "Transport"), ("LYFT", "Transport"), ("NJ TRANSIT", "Transport"),
    ("SHELL", "Transport"), ("EXXON", "Transport"), ("MTA", "Transport"),
    ("RENT", "Housing"), ("MORTGAGE", "Housing"),
    ("PSE&G", "Utilities"), ("PSEG", "Utilities"), ("COMCAST", "Utilities"),
    ("VERIZON", "Utilities"), ("OPTIMUM", "Utilities"),
    ("NETFLIX", "Subscriptions"), ("SPOTIFY", "Subscriptions"), ("HULU", "Subscriptions"),
    ("APPLE.COM/BILL", "Subscriptions"), ("GYM", "Subscriptions"), ("PLANET FITNESS", "Subscriptions"),
    ("CVS", "Health"), ("WALGREENS", "Health"), ("PHARMACY", "Health"),
    ("AMC", "Entertainment"), ("STEAM", "Entertainment"), ("TICKETMASTER", "Entertainment"),
    ("AIRBNB", "Travel"), ("DELTA", "Travel"), ("UNITED", "Travel"), ("MARRIOTT", "Travel"),
    ("OVERDRAFT", "Fees"), ("SERVICE FEE", "Fees"), ("ATM FEE", "Fees"),
    ("ZELLE", "Transfers"), ("VENMO", "Transfers"), ("TRANSFER", "Transfers"),
]


def seed(db: Session) -> None:
    if db.query(models.Category).count() == 0:
        for name, color, is_income in DEFAULT_CATEGORIES:
            db.add(models.Category(name=name, color=color, is_income=is_income))
        db.commit()

    if db.query(models.CategoryRule).count() == 0:
        cats = {c.name: c.id for c in db.query(models.Category).all()}
        for keyword, cat_name in DEFAULT_RULES:
            db.add(
                models.CategoryRule(
                    keyword=keyword,
                    category_id=cats[cat_name],
                    match_type="keyword",
                    priority=100,
                    source="default",
                )
            )
        db.commit()

    if db.query(models.Account).count() == 0:
        db.add(models.Account(name="Primary Checking", bank_name="", account_type="checking"))
        db.commit()
