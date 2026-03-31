"""
CAMS Excel (XLS/XLSX) Parser.

Parses a CAMS account statement downloaded in Excel format
into the same transaction DataFrame format as the PDF parser.
"""

import re
from datetime import date, datetime
from typing import Optional

import pandas as pd

from parser.transaction_types import TransactionType
from utils.date_utils import parse_cams_date


# Transaction descriptions that are non-financial (no amount/units)
IGNORABLE_DESCRIPTIONS = {
    "address updated from kra data",
    "address updated from kra data - first holder",
    "registration of nominee",
    "registered",
    "change of broker",
    "pcob rejection",
    "consolidation of accounts",
    "consolidation of folios",
    "change / regn of nominee",
    "change of investor email option",
    "otm: registration received subject to confirmation from bank",
    "otm: registration successful at bank",
    "additional investor payout open mandate  registration",
    "additional investor payout open mandate registration",
    "systematic cancellation",
    "cancelled",
}


def _classify_excel_txn(description: str) -> TransactionType:
    """Classify CAMS Excel transaction type string."""
    desc = description.strip()

    # Check ignorable first
    if desc.lower().strip() in IGNORABLE_DESCRIPTIONS:
        return TransactionType.UNKNOWN

    # Use the existing classifier
    txn_type = TransactionType.classify(desc)

    # Handle Excel-specific types
    desc_upper = desc.upper()
    if txn_type == TransactionType.UNKNOWN:
        if "SYSTEMATIC" in desc_upper and ("PURCHASE" in desc_upper or "INVEST" in desc_upper):
            return TransactionType.SIP
        if "NFO" in desc_upper and "PURCHASE" in desc_upper:
            return TransactionType.PURCHASE
        if "PURCHASES" in desc_upper:
            return TransactionType.PURCHASE
        if "CANCEL" in desc_upper:
            return TransactionType.UNKNOWN  # Skip cancelled

    return txn_type


def parse_cams_excel(file_path: str) -> pd.DataFrame:
    """
    Parse a CAMS Excel (XLS/XLSX) file into a transactions DataFrame.

    Expected columns: MF_NAME, INVESTOR_NAME, PAN, FOLIO_NUMBER,
    PRODUCT_CODE, SCHEME_NAME, Type, TRADE_DATE, TRANSACTION_TYPE,
    DIVIDEND_RATE, AMOUNT, UNITS, PRICE, BROKER

    Returns DataFrame with same schema as PDF parser:
        date, folio, fund_name, isin, transaction_type, is_buy, is_sell,
        description, amount, nav, units, cumulative_units
    """
    # Read Excel - first row is header
    if file_path.endswith(".xls"):
        df = pd.read_excel(file_path, engine="xlrd")
    else:
        df = pd.read_excel(file_path, engine="openpyxl")

    # Normalize column names
    df.columns = [str(c).strip().upper() for c in df.columns]

    # Map expected columns
    col_map = {
        "SCHEME_NAME": "fund_name",
        "FOLIO_NUMBER": "folio",
        "TRADE_DATE": "date",
        "TRANSACTION_TYPE": "description",
        "AMOUNT": "amount",
        "UNITS": "units",
        "PRICE": "nav",
        "TYPE": "fund_type_raw",
    }

    # Check required columns exist
    required = ["SCHEME_NAME", "FOLIO_NUMBER", "TRADE_DATE", "TRANSACTION_TYPE"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Found: {list(df.columns)}")

    # Filter to rows with valid financial data
    has_amount = df["AMOUNT"].notna() & (df["AMOUNT"] != 0)
    has_units = df["UNITS"].notna() & (df["UNITS"] != 0)
    financial_rows = df[has_amount | has_units].copy()

    if financial_rows.empty:
        return _empty_df()

    transactions = []
    # Track cumulative units per fund+folio
    cumulative = {}

    for _, row in financial_rows.iterrows():
        description = str(row.get("TRANSACTION_TYPE", "")).strip()
        txn_type = _classify_excel_txn(description)

        if txn_type.is_ignorable:
            continue

        # Parse date
        trade_date = row.get("TRADE_DATE")
        if pd.isna(trade_date):
            continue
        if isinstance(trade_date, str):
            try:
                trade_date = parse_cams_date(trade_date)
            except ValueError:
                continue
        elif isinstance(trade_date, datetime):
            trade_date = trade_date.date()
        elif isinstance(trade_date, pd.Timestamp):
            trade_date = trade_date.date()

        fund_name = str(row.get("SCHEME_NAME", "")).strip()
        folio = str(row.get("FOLIO_NUMBER", "")).strip()
        amount = float(row.get("AMOUNT", 0) or 0)
        units = float(row.get("UNITS", 0) or 0)
        nav = float(row.get("PRICE", 0) or 0)

        # Skip rows with no meaningful data
        if nav == 0 and amount == 0 and units == 0:
            continue

        # Determine buy/sell from amount sign or txn type
        is_sell = txn_type.is_sell or amount < 0 or units < 0
        is_buy = txn_type.is_buy or (not is_sell and amount > 0)

        # Track cumulative units
        key = f"{fund_name}||{folio}"
        cumulative.setdefault(key, 0.0)
        cumulative[key] += abs(units) if is_buy else -abs(units)

        transactions.append({
            "date": trade_date,
            "folio": folio,
            "fund_name": fund_name,
            "isin": None,
            "transaction_type": txn_type.value,
            "is_buy": is_buy,
            "is_sell": is_sell,
            "description": description,
            "amount": abs(amount),
            "nav": abs(nav),
            "units": abs(units),
            "cumulative_units": round(cumulative[key], 3),
            "asset_type": "mutual_fund",
        })

    if not transactions:
        return _empty_df()

    result = pd.DataFrame(transactions)
    result["date"] = pd.to_datetime(result["date"])
    result = result.sort_values(["fund_name", "folio", "date"]).reset_index(drop=True)
    return result


def _empty_df() -> pd.DataFrame:
    return pd.DataFrame(columns=[
        "date", "folio", "fund_name", "isin", "transaction_type",
        "is_buy", "is_sell", "description", "amount", "nav",
        "units", "cumulative_units", "asset_type"
    ])
