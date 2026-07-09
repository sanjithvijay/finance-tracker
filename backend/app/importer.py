"""CSV import engine.

Pipeline: load -> detect columns -> normalize dates -> normalize amount sign
-> normalize merchant -> duplicate detection (in-file + against DB).
Handles single signed-amount columns and separate Debit/Credit columns,
auto-detects delimiter and date format, and supports saved import profiles.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field

import pandas as pd

DATE_HEADERS = ["date", "transaction date", "posting date", "posted date", "trans date"]
DESC_HEADERS = ["description", "merchant", "details", "memo", "payee", "name"]
AMOUNT_HEADERS = ["amount", "transaction amount", "amt"]
DEBIT_HEADERS = ["debit", "withdrawal", "withdrawals", "money out"]
CREDIT_HEADERS = ["credit", "deposit", "deposits", "money in"]

_TOKEN_SPLIT = re.compile(r"[\s\*#/\\]+")


@dataclass
class ParsedRow:
    date: object          # datetime.date
    description: str
    merchant: str
    amount: float
    dedupe_key: str


@dataclass
class ImportResult:
    rows: list[ParsedRow] = field(default_factory=list)
    duplicates_in_file: int = 0
    file_hash: str = ""
    detected_mapping: dict = field(default_factory=dict)


def normalize_merchant(description: str) -> str:
    """AMZN Mktp US*2XJ3 -> AMZN MKTP US ; STARBUCKS #1234 -> STARBUCKS.

    Splits on whitespace and */#, drops tokens containing digits (store numbers,
    reference codes), and strips punctuation from what remains.
    """
    tokens = _TOKEN_SPLIT.split(str(description).upper())
    kept = []
    for tok in tokens:
        if not tok or any(ch.isdigit() for ch in tok):
            continue
        tok = re.sub(r"[^A-Z&']", "", tok)
        if tok:
            kept.append(tok)
    return " ".join(kept)[:60]


def _sniff_delimiter(text: str) -> str:
    try:
        return csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _match_column(columns: list[str], candidates: list[str]) -> str | None:
    lowered = {c.lower().strip(): c for c in columns}
    for cand in candidates:
        if cand in lowered:
            return lowered[cand]
    for low, original in lowered.items():
        if any(cand in low for cand in candidates):
            return original
    return None


def detect_mapping(columns: list[str], profile: dict | None = None) -> dict:
    """Map raw CSV headers to the internal schema. Profile fields win over detection."""
    profile = profile or {}
    mapping = {
        "date": profile.get("date_column") or _match_column(columns, DATE_HEADERS),
        "description": profile.get("desc_column") or _match_column(columns, DESC_HEADERS),
        "amount": profile.get("amount_column"),
        "debit": profile.get("debit_column"),
        "credit": profile.get("credit_column"),
    }
    if not mapping["amount"] and not (mapping["debit"] or mapping["credit"]):
        debit = _match_column(columns, DEBIT_HEADERS)
        credit = _match_column(columns, CREDIT_HEADERS)
        if debit or credit:
            mapping["debit"], mapping["credit"] = debit, credit
        else:
            mapping["amount"] = _match_column(columns, AMOUNT_HEADERS)

    if not mapping["date"]:
        raise ValueError(f"Could not detect a date column in: {columns}")
    if not mapping["description"]:
        raise ValueError(f"Could not detect a description column in: {columns}")
    if not mapping["amount"] and not (mapping["debit"] or mapping["credit"]):
        raise ValueError(f"Could not detect an amount column in: {columns}")
    return mapping


def _parse_dates(series: pd.Series, explicit_format: str | None = None) -> pd.Series:
    values = series.astype(str).str.strip()
    if explicit_format:
        return pd.to_datetime(values, format=explicit_format, errors="coerce")

    # ISO first (unambiguous)
    if values.str.match(r"^\d{4}-\d{2}-\d{2}").all():
        return pd.to_datetime(values, format="%Y-%m-%d", errors="coerce")

    # Slash / dash dates: decide MM/DD vs DD/MM by inspecting first components.
    parts = values.str.extract(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})")
    if parts.notna().all().all():
        first = parts[0].astype(int)
        dayfirst = (first > 12).any()  # first component can't be a month -> day first
        return pd.to_datetime(values, dayfirst=dayfirst, errors="coerce")

    return pd.to_datetime(values, errors="coerce")


def _parse_money(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype(str)
        .str.replace(r"[$,\s]", "", regex=True)
        .str.replace(r"^\((.*)\)$", r"-\1", regex=True)  # (25.99) -> -25.99
        .replace({"": None, "nan": None})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def parse_csv(raw: bytes, filename: str = "", profile: dict | None = None) -> ImportResult:
    text = raw.decode("utf-8-sig", errors="replace")
    delimiter = _sniff_delimiter(text)
    df = pd.read_csv(io.StringIO(text), delimiter=delimiter, dtype=str, skip_blank_lines=True)
    df.columns = [str(c).strip() for c in df.columns]

    mapping = detect_mapping(list(df.columns), profile)

    dates = _parse_dates(df[mapping["date"]], (profile or {}).get("date_format"))

    if mapping["amount"]:
        amounts = _parse_money(df[mapping["amount"]])
    else:
        debit = _parse_money(df[mapping["debit"]]) if mapping["debit"] else pd.Series(dtype=float)
        credit = _parse_money(df[mapping["credit"]]) if mapping["credit"] else pd.Series(dtype=float)
        debit = debit.reindex(df.index).fillna(0).abs() * -1   # debit = negative
        credit = credit.reindex(df.index).fillna(0).abs()      # credit = positive
        amounts = debit + credit

    result = ImportResult(
        file_hash=hashlib.sha256(raw).hexdigest(),
        detected_mapping={k: v for k, v in mapping.items() if v},
    )

    seen: set[str] = set()
    for i in df.index:
        date = dates.get(i)
        amount = amounts.get(i)
        desc = str(df.at[i, mapping["description"]]).strip()
        if pd.isna(date) or pd.isna(amount) or not desc or desc.lower() == "nan":
            continue
        merchant = normalize_merchant(desc)
        key = f"{date.date().isoformat()}|{round(float(amount), 2)}|{merchant}"
        if key in seen:
            result.duplicates_in_file += 1
            continue
        seen.add(key)
        result.rows.append(
            ParsedRow(
                date=date.date(),
                description=desc,
                merchant=merchant,
                amount=round(float(amount), 2),
                dedupe_key=key,
            )
        )
    return result
