"""
Unified Parser Dispatcher.

Auto-detects file format and routes to the correct parser.
All parsers output the same DataFrame schema.

Available parsers: CAMS, KFin, Upstox, Zerodha, Groww, Angel One, Generic.
"""

import os
from typing import Optional, Tuple

import pandas as pd


# Flat list of all supported parsers
PARSERS = {
    "auto": "Auto-detect",
    "cams": "CAMS",
    "kfin": "KFin",
    "upstox": "Upstox",
    "zerodha": "Zerodha",
    "groww": "Groww",
    "angelone": "Angel One",
    "generic": "Generic Broker",
}


def auto_detect_parser(file_path: str) -> str:
    """
    Auto-detect which parser to use based on file content.
    Returns parser key from PARSERS dict.
    """
    ext = os.path.splitext(file_path)[1].lower()

    # PDFs are always CAMS (only CAMS parser handles PDF)
    if ext == ".pdf":
        return "cams"

    # For Excel/CSV, read the file and inspect columns
    try:
        df = _quick_read(file_path)
    except Exception:
        return "generic"

    cols_upper = {str(c).upper().strip() for c in df.columns}

    # --- CAMS Excel markers ---
    cams_markers = {"SCHEME_NAME", "FOLIO_NUMBER", "TRADE_DATE", "TRANSACTION_TYPE"}
    if cams_markers.issubset(cols_upper):
        # Could be CAMS or KFin — both share similar columns
        # Check for CAMS-specific: MF_NAME, PRODUCT_CODE, BROKER
        if cols_upper & {"MF_NAME", "PRODUCT_CODE", "BROKER"}:
            return "cams"
        # Check for KFin-specific patterns
        if cols_upper & {"AMC", "AMC_NAME", "FUND_HOUSE"}:
            return "kfin"
        return "cams"  # default for this column set

    # --- KFin markers (alternate column names) ---
    kfin_alt = {"SCHEME", "FOLIO", "TRXN_DATE", "TRXN_DESC"}
    kfin_alt2 = {"SCHEME_NAME", "FOLIO_NO", "TRADE_DATE", "NATURE"}
    if kfin_alt.issubset(cols_upper) or kfin_alt2.issubset(cols_upper):
        return "kfin"

    # If columns not in row 0, scan deeper (Upstox-style)
    if not _has_trade_columns(cols_upper):
        df = _read_with_header_scan(file_path)
        if df is not None:
            cols_upper = {str(c).upper().strip() for c in df.columns}

    # --- Upstox markers: Company + Side + Segment ---
    if "COMPANY" in cols_upper and "SIDE" in cols_upper:
        return "upstox"

    # --- Zerodha markers ---
    if "TRADINGSYMBOL" in cols_upper or "TRADING SYMBOL" in cols_upper:
        if cols_upper & {"SEGMENT", "ORDER_ID", "ORDER ID"}:
            return "zerodha"

    # --- Groww markers ---
    if cols_upper & {"SCRIPT NAME", "STOCK NAME"}:
        return "groww"

    # --- Angel One markers ---
    if "SCRIP NAME" in cols_upper and "NET QTY" in cols_upper:
        return "angelone"

    # --- Generic broker (has trade-like columns) ---
    if _has_trade_columns(cols_upper):
        return "generic"

    # Last resort
    return "generic"


def parse_file(
    file_path: str,
    parser_key: str = "auto",
    password: Optional[str] = None,
) -> pd.DataFrame:
    """
    Parse a file using the specified parser (or auto-detect).

    Args:
        file_path: Path to the file
        parser_key: One of PARSERS keys, or "auto"
        password: PDF password (only for CAMS PDFs)

    Returns:
        DataFrame with standard schema
    """
    if parser_key == "auto":
        parser_key = auto_detect_parser(file_path)

    if parser_key == "cams":
        return _parse_cams(file_path, password)
    elif parser_key == "kfin":
        return _parse_kfin(file_path)
    elif parser_key == "upstox":
        return _parse_upstox(file_path)
    elif parser_key in ("zerodha", "groww", "angelone", "generic"):
        return _parse_broker(file_path, parser_key)
    else:
        raise ValueError(f"Unknown parser: {parser_key}. Available: {list(PARSERS.keys())}")


def detect_parser_label(file_path: str) -> str:
    """Return the human-readable label for the auto-detected parser."""
    key = auto_detect_parser(file_path)
    return PARSERS.get(key, "Unknown")


# --- Internal helpers ---

def _quick_read(file_path: str) -> pd.DataFrame:
    """Read file with minimal processing for column inspection."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(file_path, nrows=5)
    elif ext == ".xls":
        return pd.read_excel(file_path, engine="xlrd", nrows=5)
    else:
        return pd.read_excel(file_path, engine="openpyxl", nrows=5)


def _has_trade_columns(cols_upper: set) -> bool:
    """Check if columns look like a tradebook."""
    date_cols = {"DATE", "TRADE_DATE", "TRADE DATE", "TRANSACTION DATE"}
    type_cols = {"TYPE", "SIDE", "BUY/SELL", "TRADE TYPE", "TRADE_TYPE", "ACTION"}
    qty_cols = {"QUANTITY", "QTY", "SHARES"}
    price_cols = {"PRICE", "RATE", "AVG PRICE", "TRADE PRICE"}
    return bool(cols_upper & date_cols) and bool(cols_upper & qty_cols or cols_upper & price_cols)


def _read_with_header_scan(file_path: str) -> Optional[pd.DataFrame]:
    """Scan first 20 rows for the real header row."""
    ext = os.path.splitext(file_path)[1].lower()
    known_headers = {"DATE", "TRADE_DATE", "TRADE DATE", "SYMBOL", "COMPANY",
                     "SIDE", "BUY/SELL", "TYPE", "QUANTITY", "QTY", "PRICE",
                     "TRADINGSYMBOL", "TRADING SYMBOL", "SCRIP NAME",
                     "STOCK NAME", "STOCK", "SCRIP", "ACTION",
                     "SCHEME_NAME", "SCHEME", "FOLIO", "FOLIO_NUMBER",
                     "TRANSACTION_TYPE", "TRXN_DESC", "TRXN_DATE"}

    for skip in range(1, 20):
        try:
            if ext == "csv":
                df = pd.read_csv(file_path, header=skip, nrows=5)
            elif ext == "xls":
                df = pd.read_excel(file_path, engine="xlrd", header=skip, nrows=5)
            else:
                df = pd.read_excel(file_path, engine="openpyxl", header=skip, nrows=5)

            test_cols = {str(c).upper().strip() for c in df.columns}
            if test_cols & known_headers:
                return df
        except Exception:
            continue
    return None


def _parse_cams(file_path: str, password: Optional[str] = None) -> pd.DataFrame:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        from parser.cams_parser import parse_cams_pdf
        return parse_cams_pdf(file_path, password=password)
    else:
        from parser.excel_parser import parse_cams_excel
        return parse_cams_excel(file_path)


def _parse_kfin(file_path: str) -> pd.DataFrame:
    from parser.kfin_parser import parse_kfin_excel
    return parse_kfin_excel(file_path)


def _parse_upstox(file_path: str) -> pd.DataFrame:
    from parser.stock_parser import parse_upstox_tradebook
    return parse_upstox_tradebook(file_path)


def _parse_broker(file_path: str, broker: str) -> pd.DataFrame:
    from parser.stock_parser import parse_stock_tradebook
    return parse_stock_tradebook(file_path, broker=broker)
