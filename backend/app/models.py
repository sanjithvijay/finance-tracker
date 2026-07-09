"""ORM models: transactions, accounts, categories, rules, import batches, profiles."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, ForeignKey, Index, Boolean, Text,
)
from sqlalchemy.orm import relationship

from .database import Base


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, unique=True)
    bank_name = Column(String, default="")
    account_type = Column(String, default="checking")  # checking | savings | credit
    currency = Column(String, default="USD")

    transactions = relationship("Transaction", back_populates="account")


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, unique=True)
    parent_category = Column(String, nullable=True)
    color = Column(String, default="#8A9A8E")
    is_income = Column(Boolean, default=False)

    transactions = relationship("Transaction", back_populates="category")


class CategoryRule(Base):
    __tablename__ = "category_rules"

    id = Column(Integer, primary_key=True)
    keyword = Column(String, nullable=False)          # matched against description/merchant
    match_type = Column(String, default="keyword")    # keyword | regex
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    priority = Column(Integer, default=100)           # lower runs first
    source = Column(String, default="default")        # default | learned | user

    category = relationship("Category")


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id = Column(Integer, primary_key=True)
    filename = Column(String, nullable=False)
    imported_at = Column(DateTime, default=datetime.utcnow)
    file_hash = Column(String, index=True)
    row_count = Column(Integer, default=0)
    duplicate_count = Column(Integer, default=0)


class ImportProfile(Base):
    __tablename__ = "import_profiles"

    id = Column(Integer, primary_key=True)
    bank = Column(String, nullable=False, unique=True)
    date_column = Column(String, nullable=False)
    desc_column = Column(String, nullable=False)
    amount_column = Column(String, nullable=True)   # single signed-amount column
    debit_column = Column(String, nullable=True)    # or separate debit/credit columns
    credit_column = Column(String, nullable=True)
    date_format = Column(String, nullable=True)     # optional explicit strptime format


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True)
    date = Column(Date, nullable=False)
    description = Column(String, nullable=False)
    merchant = Column(String, default="", index=True)  # normalized merchant name
    amount = Column(Float, nullable=False)             # debit negative, credit positive
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    import_batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=True)
    parent_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True)
    is_recurring = Column(Boolean, default=False)
    notes = Column(Text, default="")
    dedupe_key = Column(String, index=True)            # date|amount|normalized description
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("Category", back_populates="transactions")
    account = relationship("Account", back_populates="transactions")
    splits = relationship("Transaction", remote_side=[parent_transaction_id], uselist=True)


Index("ix_transactions_date", Transaction.date)
Index("ix_transactions_category_id", Transaction.category_id)
Index("ix_transactions_description", Transaction.description)
