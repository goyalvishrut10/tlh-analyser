from datetime import datetime, date
from typing import Tuple


def get_financial_year(d: date) -> str:
    """Return FY string like 'FY2024-25' for a given date."""
    if d.month >= 4:
        return f"FY{d.year}-{str(d.year + 1)[-2:]}"
    else:
        return f"FY{d.year - 1}-{str(d.year)[-2:]}"


def get_fy_range(fy: str) -> Tuple[date, date]:
    """Given 'FY2024-25', return (Apr 1 2024, Mar 31 2025)."""
    start_year = int(fy[2:6])
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def holding_days(buy_date: date, sell_date: date) -> int:
    return (sell_date - buy_date).days


def is_ltcg_equity(buy_date: date, sell_date: date) -> bool:
    """Equity LTCG: holding > 12 months (365 days)."""
    return holding_days(buy_date, sell_date) > 365


def parse_cams_date(date_str: str) -> date:
    """Parse dates like '01-Jan-2024' or '01-JAN-2024'."""
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Cannot parse date: {date_str}")


def all_financial_years(start: date, end: date) -> list:
    """Return list of all FY strings between two dates."""
    fys = []
    current = start
    while current <= end:
        fy = get_financial_year(current)
        if fy not in fys:
            fys.append(fy)
        if current.month >= 4:
            current = date(current.year + 1, 4, 1)
        else:
            current = date(current.year, 4, 1)
    return fys
