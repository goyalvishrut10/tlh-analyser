"""Display formatting helpers for Indian currency and percentages."""

import locale


def format_inr(amount: float) -> str:
    """Format amount in Indian Rupee style: ₹1,23,456.78"""
    if amount < 0:
        return f"-₹{_indian_format(abs(amount))}"
    return f"₹{_indian_format(amount)}"


def _indian_format(num: float) -> str:
    """Indian number formatting: 1,23,45,678.00"""
    s = f"{num:,.2f}"
    # Convert Western grouping to Indian
    parts = s.split(".")
    integer_part = parts[0].replace(",", "")
    decimal_part = parts[1] if len(parts) > 1 else "00"

    if len(integer_part) <= 3:
        return f"{integer_part}.{decimal_part}"

    last_three = integer_part[-3:]
    remaining = integer_part[:-3]

    # Group remaining digits in pairs from right
    groups = []
    while remaining:
        groups.insert(0, remaining[-2:])
        remaining = remaining[:-2]

    return f"{','.join(groups)},{last_three}.{decimal_part}"


def format_pct(value: float) -> str:
    """Format percentage with 2 decimal places."""
    return f"{value:.2f}%"


def format_units(units: float) -> str:
    """Format units with 3 decimal places."""
    return f"{units:.3f}"


def format_nav(nav: float) -> str:
    """Format NAV with 4 decimal places."""
    return f"₹{nav:,.4f}"
