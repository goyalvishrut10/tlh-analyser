"""
KFin (KFintech) CAS Excel Parser.

Parses a KFintech Consolidated Account Statement in Excel format
into the same transaction DataFrame format as the CAMS parser.

KFintech is the RTA for: SBI MF, UTI MF, Franklin Templeton, Kotak MF,
Tata MF, L&T MF, PPFAS, Edelweiss, etc.
"""

import re
from datetime import date, datetime
from typing import Optional

import pandas as pd

from parser.transaction_types import TransactionType
from utils.date_utils import parse_cams_date


# Known KFin column name variations mapped to canonical names
COLUMN_ALIASES = {
    # Fund/scheme name
    "SCHEME": "SCHEME_NAME",
    "SCHEME NAME": "SCHEME_NAME",
    "SCHEME_NAME": "SCHEME_NAME",
    "FUND_NAME": "SCHEME_NAME",
    "FUND NAME": "SCHEME_NAME",
    "SCRIP_NAME": "SCHEME_NAME",

    # Folio
    "FOLIO": "FOLIO_NUMBER",
    "FOLIO_NO": "FOLIO_NUMBER",
    "FOLIO NO": "FOLIO_NUMBER",
    "FOLIO_NUMBER": "FOLIO_NUMBER",
    "FOLIO NUMBER": "FOLIO_NUMBER",

    # Trade date
    "DATE": "TRADE_DATE",
    "TRADE_DATE": "TRADE_DATE",
    "TRADE DATE": "TRADE_DATE",
    "TRXN_DATE": "TRADE_DATE",
    "TRXN DATE": "TRADE_DATE",
    "TRANSACTION_DATE": "TRADE_DATE",
    "TRANSACTION DATE": "TRADE_DATE",
    "TXN_DATE": "TRADE_DATE",
    "TXN DATE": "TRADE_DATE",

    # Transaction description
    "TRANSACTION_TYPE": "TRANSACTION_TYPE",
    "TRANSACTION TYPE": "TRANSACTION_TYPE",
    "TRXN_DESC": "TRANSACTION_TYPE",
    "TRXN DESC": "TRANSACTION_TYPE",
    "TRXN_TYPE": "TRANSACTION_TYPE",
    "TRXN TYPE": "TRANSACTION_TYPE",
    "NATURE": "TRANSACTION_TYPE",
    "NATURE OF TRANSACTION": "TRANSACTION_TYPE",
    "TRANSACTION": "TRANSACTION_TYPE",
    "TXN_TYPE": "TRANSACTION_TYPE",
    "TXN TYPE": "TRANSACTION_TYPE",
    "DESCRIPTION": "TRANSACTION_TYPE",

    # Amount
    "AMOUNT": "AMOUNT",
    "GROSS_AMOUNT": "AMOUNT",
    "GROSS AMOUNT": "AMOUNT",
    "NET_AMOUNT": "AMOUNT",
    "NET AMOUNT": "AMOUNT",

    # Units
    "UNITS": "UNITS",
    "NO_OF_UNITS": "UNITS",
    "NO OF UNITS": "UNITS",
    "NO. OF UNITS": "UNITS",

    # NAV/Price
    "NAV": "PRICE",
    "PRICE": "PRICE",
    "PURCHASE_PRICE": "PRICE",
    "PURCHASE PRICE": "PRICE",
    "ALLOT_NAV": "PRICE",
    "ALLOT NAV": "PRICE",

    # Balance
    "UNIT_BAL": "UNIT_BAL",
    "UNIT BAL": "UNIT_BAL",
    "BALANCE_UNITS": "UNIT_BAL",
    "BALANCE UNITS": "UNIT_BAL",
    "CUM_UNITS": "UNIT_BAL",
    "CUMULATIVE UNITS": "UNIT_BAL",

    # ISIN
    "ISIN": "ISIN",

    # AMC
    "AMC": "AMC",
    "AMC_NAME": "AMC",
    "AMC NAME": "AMC",
    "FUND_HOUSE": "AMC",
    "FUND HOUSE": "AMC",
    "MF_NAME": "AMC",
    "MF NAME": "AMC",
}

# KFin-specific non-financial descriptions
IGNORABLE_DESCRIPTIONS = {
    "address updated",
    "nomination registered",
    "change of broker",
    "consolidation",
    "kyc validated",
    "kyc updated",
    "pan validated",
    "email registered",
    "mobile registered",
    "bank mandate",
    "otm registration",
    "systematic cancellation",
    "cancelled",
    "registration",
    "pcob rejection",
}


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize column names to canonical form using alias mapping."""
    df.columns = [str(c).strip().upper() for c in df.columns]

    rename_map = {}
    for col in df.columns:
        canonical = COLUMN_ALIASES.get(col)
        if canonical and canonical != col:
            rename_map[col] = canonical

    if rename_map:
        df = df.rename(columns=rename_map)
    return df


def _classify_kfin_txn(description: str) -> TransactionType:
    """Classify KFin transaction type string."""
    desc = description.strip()

    # Check ignorable first
    if any(ign in desc.lower() for ign in IGNORABLE_DESCRIPTIONS):
        return TransactionType.UNKNOWN

    # Use the shared classifier
    txn_type = TransactionType.classify(desc)

    # Handle KFin-specific patterns
    desc_upper = desc.upper()
    if txn_type == TransactionType.UNKNOWN:
        if "SYSTEMATIC" in desc_upper and ("PURCHASE" in desc_upper or "INVEST" in desc_upper):
            return TransactionType.SIP
        if "PURCHASES" in desc_upper or "FRESH" in desc_upper:
            return TransactionType.PURCHASE
        if "NFO" in desc_upper:
            return TransactionType.PURCHASE
        if "LATERAL SHIFT" in desc_upper and "OUT" in desc_upper:
            return TransactionType.SWITCH_OUT
        if "LATERAL SHIFT" in desc_upper and "IN" in desc_upper:
            return TransactionType.SWITCH_IN
        if "CANCEL" in desc_upper:
            return TransactionType.UNKNOWN

    return txn_type


def parse_kfin_excel(file_path: str) -> pd.DataFrame:
    """
    Parse a KFin Excel (XLS/XLSX) file into a transactions DataFrame.

    Returns DataFrame with same schema as CAMS parser:
        date, folio, fund_name, isin, transaction_type, is_buy, is_sell,
        description, amount, nav, units, cumulative_units, asset_type
    """
    if file_path.endswith(".xls"):
        df = pd.read_excel(file_path, engine="xlrd")
    else:
        df = pd.read_excel(file_path, engine="openpyxl")

    df = _normalize_columns(df)

    required = ["SCHEME_NAME", "FOLIO_NUMBER", "TRADE_DATE", "TRANSACTION_TYPE"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"Missing required columns: {missing}. "
            f"Found: {list(df.columns)}. "
            f"This may not be a KFin statement."
        )

    # Filter to rows with financial data
    has_amount = df.get("AMOUNT", pd.Series(dtype=float)).notna() & (df.get("AMOUNT", 0) != 0)
    has_units = df.get("UNITS", pd.Series(dtype=float)).notna() & (df.get("UNITS", 0) != 0)
    financial_rows = df[has_amount | has_units].copy()

    if financial_rows.empty:
        return _empty_df()

    transactions = []
    cumulative = {}

    for _, row in financial_rows.iterrows():
        description = str(row.get("TRANSACTION_TYPE", "")).strip()
        txn_type = _classify_kfin_txn(description)

        if txn_type.is_ignorable:
            continue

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
        isin = str(row.get("ISIN", "")).strip() if pd.notna(row.get("ISIN")) else None

        if nav == 0 and amount == 0 and units == 0:
            continue

        is_sell = txn_type.is_sell or amount < 0 or units < 0
        is_buy = txn_type.is_buy or (not is_sell and amount > 0)

        key = f"{fund_name}||{folio}"
        cumulative.setdefault(key, 0.0)
        cumulative[key] += abs(units) if is_buy else -abs(units)

        transactions.append({
            "date": trade_date,
            "folio": folio,
            "fund_name": fund_name,
            "isin": isin,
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
