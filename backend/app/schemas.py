"""Pydantic request/response schemas."""
from __future__ import annotations

import datetime as dt
from pydantic import BaseModel, ConfigDict


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    color: str
    is_income: bool


class CategoryIn(BaseModel):
    name: str
    color: str = "#8A9A8E"
    is_income: bool = False


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    bank_name: str
    account_type: str
    currency: str


class AccountIn(BaseModel):
    name: str
    bank_name: str = ""
    account_type: str = "checking"
    currency: str = "USD"


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    date: dt.date
    description: str
    merchant: str
    amount: float
    category_id: int | None
    account_id: int | None
    parent_transaction_id: int | None
    is_recurring: bool
    notes: str


class TransactionPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[TransactionOut]


class TransactionUpdate(BaseModel):
    description: str | None = None
    category_id: int | None = None
    notes: str | None = None
    date: dt.date | None = None
    amount: float | None = None


class SplitPart(BaseModel):
    amount: float
    category_id: int | None = None
    description: str | None = None


class SplitRequest(BaseModel):
    parts: list[SplitPart]


class ImportResponse(BaseModel):
    batch_id: int
    imported: int
    duplicates: int
    detected_mapping: dict
