"""
Stock Tradebook Parser.

Parses broker tradebook CSV/Excel files into the standard transaction
DataFrame format. Supports Zerodha and Groww formats with auto-detection.

Why broker tradebooks instead of CDSL/NSDL CAS?
- CDSL/NSDL CAS doesn't include buy/sell prices (only quantity movements)
- Broker tradebooks have all data needed for FIFO: date, symbol, trade_type,
  quantity, price
- Architecture is extensible — add more brokers by defining column mappings
"""

import re
from datetime import date, datetime
from typing import Optional, Dict, List

import pandas as pd

from parser.transaction_types import TransactionType


# Broker-specific column mappings to canonical names
# Canonical: TRADE_DATE, SYMBOL, EXCHANGE, TRADE_TYPE, QUANTITY, PRICE, ISIN
BROKER_PROFILES = {
    "zerodha": {
        "name": "Zerodha",
        "columns": {
            "TRADE_DATE": ["TRADE_DATE", "TRADE DATE", "DATE"],
            "SYMBOL": ["TRADINGSYMBOL", "TRADING SYMBOL", "SYMBOL", "SCRIP",
                        "SCRIP_NAME", "INSTRUMENT"],
            "EXCHANGE": ["EXCHANGE"],
            "TRADE_TYPE": ["TRADE_TYPE", "TRADE TYPE", "TYPE",
                           "TRANSACTION_TYPE", "BUY/SELL", "BUY / SELL"],
            "QUANTITY": ["QUANTITY", "QTY", "TRADED QTY", "TRADED_QTY"],
            "PRICE": ["PRICE", "TRADE_PRICE", "TRADE PRICE", "AVG_PRICE",
                       "AVG PRICE", "RATE"],
            "ISIN": ["ISIN"],
            "ORDER_ID": ["ORDER_ID", "ORDER ID"],
            "TRADE_ID": ["TRADE_ID", "TRADE ID"],
        },
        # Zerodha segment filter: only equity (skip F&O)
        "segment_filter": {
            "column": "SEGMENT",
            "include": ["EQ", "BE", "BZ", "MF"],
        },
        "date_formats": ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"],
    },
    "groww": {
        "name": "Groww",
        "columns": {
            "TRADE_DATE": ["DATE", "TRADE_DATE", "TRADE DATE",
                           "TRANSACTION DATE", "ORDER DATE"],
            "SYMBOL": ["SYMBOL", "STOCK", "STOCK NAME", "SCRIP",
                        "SCRIP NAME", "COMPANY", "COMPANY NAME",
                        "SCRIPT NAME"],
            "EXCHANGE": ["EXCHANGE"],
            "TRADE_TYPE": ["TYPE", "TRANSACTION TYPE", "TRADE_TYPE",
                           "TRADE TYPE", "ACTION", "BUY/SELL"],
            "QUANTITY": ["QUANTITY", "QTY", "SHARES", "NO. OF SHARES",
                          "NO OF SHARES"],
            "PRICE": ["PRICE", "AVG PRICE", "AVERAGE PRICE", "RATE",
                       "TRADE PRICE"],
            "ISIN": ["ISIN"],
        },
        "date_formats": ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y",
                         "%d-%b-%Y"],
    },
    "upstox": {
        "name": "Upstox",
        "columns": {
            "TRADE_DATE": ["DATE", "TRADE_DATE", "TRADE DATE"],
            "SYMBOL": ["COMPANY", "SCRIP NAME", "SYMBOL", "STOCK",
                        "TRADINGSYMBOL"],
            "EXCHANGE": ["EXCHANGE"],
            "TRADE_TYPE": ["SIDE", "TYPE", "TRADE_TYPE", "TRADE TYPE",
                           "BUY/SELL"],
            "QUANTITY": ["QUANTITY", "QTY"],
            "PRICE": ["PRICE", "RATE", "TRADE PRICE"],
            "ISIN": ["ISIN"],
            "SEGMENT": ["SEGMENT"],
            "INSTRUMENT_TYPE": ["INSTRUMENT TYPE", "INSTRUMENT_TYPE"],
            "SCRIP_CODE": ["SCRIP CODE", "SCRIP_CODE"],
        },
        "segment_filter": {
            "column": "SEGMENT",
            "include": ["EQ"],
        },
        "date_formats": ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"],
        "skip_header": True,
    },
    "angelone": {
        "name": "Angel One",
        "columns": {
            "TRADE_DATE": ["TRADE DATE", "DATE", "TRADE_DATE"],
            "SYMBOL": ["SCRIP NAME", "SYMBOL", "SCRIP", "STOCK"],
            "EXCHANGE": ["EXCHANGE"],
            "TRADE_TYPE": ["BUY/SELL", "TYPE", "TRADE TYPE", "ACTION"],
            "QUANTITY": ["QUANTITY", "QTY", "NET QTY"],
            "PRICE": ["PRICE", "RATE", "TRADE PRICE", "AVG PRICE"],
            "ISIN": ["ISIN"],
        },
        "date_formats": ["%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y"],
    },
    "generic": {
        "name": "Generic",
        "columns": {
            "TRADE_DATE": ["DATE", "TRADE_DATE", "TRADE DATE",
                           "TRANSACTION DATE", "TXN DATE"],
            "SYMBOL": ["SYMBOL", "STOCK", "SCRIP", "NAME",
                        "INSTRUMENT", "COMPANY", "TRADINGSYMBOL",
                        "SCRIP NAME", "STOCK NAME"],
            "EXCHANGE": ["EXCHANGE", "EXCH"],
            "TRADE_TYPE": ["TYPE", "TRADE_TYPE", "TRADE TYPE", "ACTION",
                           "BUY/SELL", "TRANSACTION TYPE", "SIDE"],
            "QUANTITY": ["QUANTITY", "QTY", "SHARES", "VOLUME"],
            "PRICE": ["PRICE", "RATE", "AVG PRICE", "TRADE PRICE",
                       "AVERAGE PRICE"],
            "ISIN": ["ISIN"],
        },
        "date_formats": ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y",
                         "%d %b %Y", "%m/%d/%Y"],
    },
}


def _detect_broker(columns: List[str]) -> str:
    """Auto-detect broker format from column names."""
    cols_upper = {c.upper().strip() for c in columns}

    # Zerodha-specific markers
    if "TRADINGSYMBOL" in cols_upper or "TRADING SYMBOL" in cols_upper:
        if "SEGMENT" in cols_upper or "ORDER_ID" in cols_upper:
            return "zerodha"

    # Upstox markers: Company + Side + Segment
    if "COMPANY" in cols_upper and "SIDE" in cols_upper:
        return "upstox"

    # Groww-specific markers
    if "SCRIPT NAME" in cols_upper or "STOCK NAME" in cols_upper:
        return "groww"

    # Angel One markers
    if "SCRIP NAME" in cols_upper and "NET QTY" in cols_upper:
        return "angelone"

    return "generic"


def _find_column(df_columns: List[str], aliases: List[str]) -> Optional[str]:
    """Find the first matching column from alias list."""
    cols_upper = {c.upper().strip(): c for c in df_columns}
    for alias in aliases:
        if alias.upper() in cols_upper:
            return cols_upper[alias.upper()]
    return None


def _parse_date(value, formats: List[str]) -> Optional[date]:
    """Parse date from various formats."""
    if pd.isna(value):
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.date() if hasattr(value, 'date') else value
    if isinstance(value, date):
        return value

    s = str(value).strip()
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _clean_symbol(symbol: str) -> str:
    """Clean trading symbol — remove exchange suffixes, series markers."""
    s = symbol.strip()
    # Remove common suffixes like -EQ, -BE, .NS, .BO
    s = re.sub(r'[-\.](EQ|BE|BZ|NS|BO|BSE|NSE)$', '', s, flags=re.IGNORECASE)
    return s.strip()


def _read_file_with_header_detection(file_path: str) -> pd.DataFrame:
    """
    Read CSV/Excel file, auto-detecting the header row.
    Handles files like Upstox where the first several rows are metadata.
    """
    ext = file_path.lower().rsplit(".", 1)[-1]

    # First try normal read
    if ext == "csv":
        df = pd.read_csv(file_path)
    elif ext == "xls":
        df = pd.read_excel(file_path, engine="xlrd")
    else:
        df = pd.read_excel(file_path, engine="openpyxl")

    # Check if columns look like real headers (not metadata)
    cols_upper = {str(c).upper().strip() for c in df.columns}
    known_headers = {"DATE", "TRADE_DATE", "TRADE DATE", "SYMBOL", "COMPANY",
                     "SIDE", "BUY/SELL", "TYPE", "QUANTITY", "QTY", "PRICE",
                     "TRADINGSYMBOL", "TRADING SYMBOL", "SCRIP NAME",
                     "STOCK NAME", "STOCK", "SCRIP", "ACTION"}
    if cols_upper & known_headers:
        return df

    # Headers not in row 0 — scan first 20 rows to find the real header
    for skip in range(1, 20):
        try:
            if ext == "csv":
                test_df = pd.read_csv(file_path, header=skip)
            elif ext == "xls":
                test_df = pd.read_excel(file_path, engine="xlrd", header=skip)
            else:
                test_df = pd.read_excel(file_path, engine="openpyxl", header=skip)

            test_cols = {str(c).upper().strip() for c in test_df.columns}
            if test_cols & known_headers:
                return test_df
        except Exception:
            continue

    # Couldn't find headers — return original
    return df


def parse_stock_tradebook(
    file_path: str,
    broker: Optional[str] = None,
) -> pd.DataFrame:
    """
    Parse a stock broker tradebook CSV/Excel into a transactions DataFrame.

    Args:
        file_path: Path to CSV or Excel file
        broker: Broker name ('zerodha', 'groww', 'angelone') or None for auto-detect

    Returns DataFrame with schema:
        date, folio, fund_name, isin, transaction_type, is_buy, is_sell,
        description, amount, nav, units, cumulative_units, asset_type
    """
    # Read file with header auto-detection
    df = _read_file_with_header_detection(file_path)

    if df.empty:
        return _empty_df()

    # Auto-detect broker if not specified
    if broker is None:
        broker = _detect_broker(list(df.columns))

    profile = BROKER_PROFILES.get(broker, BROKER_PROFILES["generic"])
    col_map = profile["columns"]
    date_formats = profile.get("date_formats", ["%Y-%m-%d"])

    # Resolve column names
    date_col = _find_column(df.columns, col_map["TRADE_DATE"])
    symbol_col = _find_column(df.columns, col_map["SYMBOL"])
    type_col = _find_column(df.columns, col_map["TRADE_TYPE"])
    qty_col = _find_column(df.columns, col_map["QUANTITY"])
    price_col = _find_column(df.columns, col_map["PRICE"])
    isin_col = _find_column(df.columns, col_map.get("ISIN", []))
    exchange_col = _find_column(df.columns, col_map.get("EXCHANGE", []))

    # Validate required columns
    missing = []
    if not date_col:
        missing.append("TRADE_DATE")
    if not symbol_col:
        missing.append("SYMBOL")
    if not type_col:
        missing.append("TRADE_TYPE")
    if not qty_col:
        missing.append("QUANTITY")
    if not price_col:
        missing.append("PRICE")

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}. "
            f"Found: {list(df.columns)}. "
            f"Detected broker: {profile['name']}. "
            f"Try specifying broker='zerodha' or broker='groww' explicitly."
        )

    # Filter to equity segment if broker supports it
    seg_filter = profile.get("segment_filter")
    if seg_filter:
        seg_col_name = seg_filter["column"]
        seg_col = _find_column(df.columns, [seg_col_name])
        if seg_col:
            include = [s.upper() for s in seg_filter["include"]]
            df = df[df[seg_col].astype(str).str.upper().str.strip().isin(include)]

    if df.empty:
        return _empty_df()

    transactions = []
    cumulative = {}

    for _, row in df.iterrows():
        trade_date = _parse_date(row[date_col], date_formats)
        if trade_date is None:
            continue

        symbol = _clean_symbol(str(row[symbol_col]))
        if not symbol:
            continue

        trade_type_str = str(row[type_col]).strip()
        txn_type = TransactionType.classify_stock(trade_type_str)
        if txn_type == TransactionType.UNKNOWN:
            continue

        quantity = abs(float(row.get(qty_col, 0) or 0))
        price = abs(float(row.get(price_col, 0) or 0))

        if quantity == 0:
            continue

        amount = round(quantity * price, 2)
        isin = str(row[isin_col]).strip() if isin_col and pd.notna(row.get(isin_col)) else None
        exchange = str(row[exchange_col]).strip() if exchange_col and pd.notna(row.get(exchange_col)) else "NSE"

        is_buy = txn_type.is_buy
        is_sell = txn_type.is_sell

        # Use symbol as fund_name, exchange as folio (for FIFO grouping)
        key = f"{symbol}||{exchange}"
        cumulative.setdefault(key, 0.0)
        cumulative[key] += quantity if is_buy else -quantity

        transactions.append({
            "date": trade_date,
            "folio": exchange,
            "fund_name": symbol,
            "isin": isin,
            "transaction_type": txn_type.value,
            "is_buy": is_buy,
            "is_sell": is_sell,
            "description": f"{trade_type_str} {symbol}",
            "amount": amount,
            "nav": price,
            "units": quantity,
            "cumulative_units": round(cumulative[key], 3),
            "asset_type": "stock",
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


def parse_upstox_tradebook(file_path: str) -> pd.DataFrame:
    """
    Parse an Upstox tradebook that contains both MF and stock trades.
    Returns combined DataFrame with correct asset_type per row.
    """
    df = _read_file_with_header_detection(file_path)

    if df.empty:
        return _empty_df()

    # Drop rows with no date (footer/junk rows)
    date_col = _find_column(df.columns, ["DATE", "TRADE_DATE"])
    if date_col:
        df = df[df[date_col].notna()].copy()

    profile = BROKER_PROFILES["upstox"]
    col_map = profile["columns"]
    date_formats = profile.get("date_formats", ["%Y-%m-%d"])

    # Resolve columns
    date_c = _find_column(df.columns, col_map["TRADE_DATE"])
    symbol_c = _find_column(df.columns, col_map["SYMBOL"])
    type_c = _find_column(df.columns, col_map["TRADE_TYPE"])
    qty_c = _find_column(df.columns, col_map["QUANTITY"])
    price_c = _find_column(df.columns, col_map["PRICE"])
    segment_c = _find_column(df.columns, col_map.get("SEGMENT", []))
    instrument_c = _find_column(df.columns, col_map.get("INSTRUMENT_TYPE", []))
    exchange_c = _find_column(df.columns, col_map.get("EXCHANGE", []))
    scrip_code_c = _find_column(df.columns, col_map.get("SCRIP_CODE", []))

    if not all([date_c, symbol_c, type_c, qty_c, price_c]):
        missing = []
        if not date_c: missing.append("DATE")
        if not symbol_c: missing.append("COMPANY/SYMBOL")
        if not type_c: missing.append("SIDE/TYPE")
        if not qty_c: missing.append("QUANTITY")
        if not price_c: missing.append("PRICE")
        raise ValueError(
            f"Missing required columns: {missing}. Found: {list(df.columns)}"
        )

    transactions = []
    cumulative = {}

    for _, row in df.iterrows():
        trade_date = _parse_date(row[date_c], date_formats)
        if trade_date is None:
            continue

        symbol = str(row[symbol_c]).strip()
        if not symbol or symbol == "nan":
            continue

        trade_type_str = str(row[type_c]).strip()
        if not trade_type_str or trade_type_str == "nan":
            continue

        # Determine asset type from segment/instrument columns
        segment = str(row[segment_c]).strip().upper() if segment_c and pd.notna(row.get(segment_c)) else ""
        instrument = str(row[instrument_c]).strip().upper() if instrument_c and pd.notna(row.get(instrument_c)) else ""

        if segment == "MF" or instrument == "MF":
            asset_type = "mutual_fund"
            txn_type = TransactionType.classify_stock(trade_type_str)
            # Remap stock buy/sell to MF purchase/redemption
            if txn_type == TransactionType.STOCK_BUY:
                txn_type = TransactionType.PURCHASE
            elif txn_type == TransactionType.STOCK_SELL:
                txn_type = TransactionType.REDEMPTION
        else:
            asset_type = "stock"
            txn_type = TransactionType.classify_stock(trade_type_str)

        if txn_type == TransactionType.UNKNOWN:
            continue

        try:
            quantity = abs(float(row.get(qty_c, 0) or 0))
            price = abs(float(row.get(price_c, 0) or 0))
        except (ValueError, TypeError):
            continue

        if quantity == 0:
            continue

        amount = round(quantity * price, 2)
        exchange = str(row[exchange_c]).strip() if exchange_c and pd.notna(row.get(exchange_c)) else "NSE"
        folio = exchange if asset_type == "stock" else "UPSTOX"

        is_buy = txn_type.is_buy
        is_sell = txn_type.is_sell

        key = f"{symbol}||{folio}"
        cumulative.setdefault(key, 0.0)
        cumulative[key] += quantity if is_buy else -quantity

        transactions.append({
            "date": trade_date,
            "folio": folio,
            "fund_name": symbol,
            "isin": None,
            "transaction_type": txn_type.value,
            "is_buy": is_buy,
            "is_sell": is_sell,
            "description": f"{trade_type_str} {symbol}",
            "amount": amount,
            "nav": price,
            "units": quantity,
            "cumulative_units": round(cumulative[key], 3),
            "asset_type": asset_type,
        })

    if not transactions:
        return _empty_df()

    result = pd.DataFrame(transactions)
    result["date"] = pd.to_datetime(result["date"])
    result = result.sort_values(["fund_name", "folio", "date"]).reset_index(drop=True)
    return result
