"""
CAMS CAS PDF Parser.

Parses a CAMS Consolidated Account Statement PDF into a list of transaction dicts.
Handles password-protected PDFs (PAN+DOB format).
"""

import re
from datetime import date
from typing import List, Dict, Optional

import pandas as pd
import pdfplumber

from parser.transaction_types import TransactionType
from utils.date_utils import parse_cams_date


# Regex patterns for CAMS PDF parsing
FOLIO_PATTERN = re.compile(r"Folio\s*No\s*:\s*(\S+)", re.IGNORECASE)
DATE_PATTERN = re.compile(r"(\d{2}-[A-Za-z]{3}-\d{4})")
# Match a transaction line: date, description, amount, nav, units, balance
TXN_LINE_PATTERN = re.compile(
    r"(\d{2}-[A-Za-z]{3}-\d{4})\s+"  # date
    r"(.+?)\s+"                       # description (greedy but not too much)
    r"([\d,]+\.\d{2})\s+"            # amount
    r"([\d,]+\.\d{2,4})\s+"          # nav
    r"(-?[\d,]+\.\d{3})\s+"          # units
    r"(-?[\d,]+\.\d{3})"             # balance
)

# Simpler pattern for lines where fields may be separated differently
TXN_LINE_LOOSE = re.compile(
    r"(\d{2}-[A-Za-z]{3}-\d{4})"     # date
)

# Fund/scheme name typically appears after folio line
FUND_NAME_PATTERN = re.compile(
    r"^(.+?)\s*[-–]\s*(Regular|Direct)\s*(Plan)?\s*[-–]?\s*(Growth|IDCW|Dividend)?",
    re.IGNORECASE
)

ISIN_PATTERN = re.compile(r"(INF\w{9})")


def parse_number(s: str) -> float:
    """Parse Indian-formatted number string to float."""
    if not s:
        return 0.0
    return float(s.replace(",", "").replace("(", "-").replace(")", ""))


def extract_text_from_pdf(pdf_path: str, password: Optional[str] = None) -> List[str]:
    """Extract all text lines from a CAMS PDF."""
    all_lines = []
    open_kwargs = {"password": password} if password else {}

    with pdfplumber.open(pdf_path, **open_kwargs) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                all_lines.extend(text.split("\n"))

    return all_lines


def parse_cams_pdf(pdf_path: str, password: Optional[str] = None) -> pd.DataFrame:
    """
    Parse a CAMS CAS PDF and return a DataFrame of transactions.

    Columns: date, folio, fund_name, transaction_type, description,
             amount, nav, units, cumulative_units
    """
    lines = extract_text_from_pdf(pdf_path, password)
    transactions = []
    current_folio = None
    current_fund = None
    current_isin = None

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # Detect folio number
        folio_match = FOLIO_PATTERN.search(line)
        if folio_match:
            current_folio = folio_match.group(1).strip().rstrip("/")

            # The fund name is usually on the same line before "Folio No"
            # or on the line before
            fund_part = line[:folio_match.start()].strip()
            if fund_part and len(fund_part) > 5:
                current_fund = _clean_fund_name(fund_part)
            elif i > 0:
                prev_line = lines[i - 1].strip()
                if prev_line and len(prev_line) > 5 and not FOLIO_PATTERN.search(prev_line):
                    current_fund = _clean_fund_name(prev_line)

            i += 1
            continue

        # Detect ISIN
        isin_match = ISIN_PATTERN.search(line)
        if isin_match:
            current_isin = isin_match.group(1)

        # Try to match a transaction line
        txn_match = TXN_LINE_PATTERN.search(line)
        if txn_match and current_folio and current_fund:
            try:
                txn_date = parse_cams_date(txn_match.group(1))
                description = txn_match.group(2).strip()
                amount = parse_number(txn_match.group(3))
                nav = parse_number(txn_match.group(4))
                units = parse_number(txn_match.group(5))
                balance = parse_number(txn_match.group(6))

                txn_type = TransactionType.classify(description)

                if not txn_type.is_ignorable:
                    transactions.append({
                        "date": txn_date,
                        "folio": current_folio,
                        "fund_name": current_fund,
                        "isin": current_isin,
                        "transaction_type": txn_type.value,
                        "is_buy": txn_type.is_buy,
                        "is_sell": txn_type.is_sell,
                        "description": description,
                        "amount": abs(amount),
                        "nav": nav,
                        "units": abs(units),
                        "cumulative_units": balance,
                        "asset_type": "mutual_fund",
                    })
            except (ValueError, IndexError):
                pass  # Skip unparseable lines

            i += 1
            continue

        # Fallback: try to parse lines that have a date but different formatting
        if current_folio and current_fund and DATE_PATTERN.match(line):
            parts = line.split()
            if len(parts) >= 6:
                try:
                    txn_date = parse_cams_date(parts[0])
                    # Find numeric fields from the end
                    nums = []
                    desc_parts = []
                    for p in parts[1:]:
                        cleaned = p.replace(",", "")
                        try:
                            float(cleaned)
                            nums.append(cleaned)
                        except ValueError:
                            if not nums:
                                desc_parts.append(p)
                            else:
                                desc_parts.append(p)

                    if len(nums) >= 4:
                        description = " ".join(desc_parts) if desc_parts else "Unknown"
                        amount = float(nums[-4])
                        nav = float(nums[-3])
                        units = float(nums[-2])
                        balance = float(nums[-1])

                        txn_type = TransactionType.classify(description)

                        if not txn_type.is_ignorable:
                            transactions.append({
                                "date": txn_date,
                                "folio": current_folio,
                                "fund_name": current_fund,
                                "isin": current_isin,
                                "transaction_type": txn_type.value,
                                "is_buy": txn_type.is_buy,
                                "is_sell": txn_type.is_sell,
                                "description": description,
                                "amount": abs(amount),
                                "nav": nav,
                                "units": abs(units),
                                "cumulative_units": balance,
                                "asset_type": "mutual_fund",
                            })
                except (ValueError, IndexError):
                    pass

        i += 1

    if not transactions:
        return pd.DataFrame(columns=[
            "date", "folio", "fund_name", "isin", "transaction_type",
            "is_buy", "is_sell", "description", "amount", "nav",
            "units", "cumulative_units", "asset_type"
        ])

    df = pd.DataFrame(transactions)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["fund_name", "folio", "date"]).reset_index(drop=True)
    return df


def _clean_fund_name(name: str) -> str:
    """Clean up fund name from PDF artifacts."""
    # Remove registrar info
    name = re.sub(r"\(Registrar\s*:.*?\)", "", name, flags=re.IGNORECASE)
    name = re.sub(r"Registrar\s*:.*", "", name, flags=re.IGNORECASE)
    # Remove advisor info
    name = re.sub(r"\(Advisor\s*:.*?\)", "", name, flags=re.IGNORECASE)
    # Remove extra whitespace
    name = " ".join(name.split())
    return name.strip()
