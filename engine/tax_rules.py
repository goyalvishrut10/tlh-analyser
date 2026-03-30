"""
Tax rules for Indian mutual fund capital gains.
Covers FY-wise LTCG/STCG rates and exemptions.
"""

from datetime import date
from utils.date_utils import get_financial_year


# Tax rules by financial year
TAX_RULES = {
    # Before FY2018-19: LTCG was exempt for equity
    # FY2018-19 to FY2023-24: LTCG 10% above ₹1L exemption
    # FY2024-25 onwards: LTCG 12.5% above ₹1.25L exemption
}


def get_ltcg_rate(fy: str) -> float:
    """LTCG tax rate for equity funds by FY."""
    start_year = int(fy[2:6])
    if start_year < 2018:
        return 0.0  # LTCG was exempt
    elif start_year <= 2023:
        return 0.10  # 10%
    else:
        return 0.125  # 12.5% from FY2024-25


def get_stcg_rate(fy: str) -> float:
    """STCG tax rate for equity funds by FY."""
    start_year = int(fy[2:6])
    if start_year < 2024:
        return 0.15  # 15%
    else:
        return 0.20  # 20% from FY2024-25


def get_ltcg_exemption(fy: str) -> float:
    """LTCG exemption limit for equity funds by FY."""
    start_year = int(fy[2:6])
    if start_year < 2018:
        return float("inf")  # Fully exempt
    elif start_year <= 2023:
        return 100000.0  # ₹1,00,000
    else:
        return 125000.0  # ₹1,25,000 from FY2024-25


def calculate_tax(
    ltcg: float,
    stcg: float,
    fy: str,
    fund_type: str = "equity",
) -> dict:
    """
    Calculate tax for a given FY.

    Returns dict with:
        ltcg, stcg, ltcg_exemption, ltcg_taxable, ltcg_tax,
        stcg_tax, total_tax
    """
    if fund_type == "debt":
        # Post Apr 2023 debt: all gains at slab rate
        return {
            "fy": fy,
            "fund_type": fund_type,
            "ltcg": 0.0,
            "stcg": ltcg + stcg,  # All treated as STCG for debt
            "ltcg_exemption": 0.0,
            "ltcg_taxable": 0.0,
            "ltcg_tax": 0.0,
            "stcg_rate": "slab",
            "stcg_tax": None,  # Cannot calculate without slab info
            "total_tax": None,
        }

    ltcg_exemption = get_ltcg_exemption(fy)
    ltcg_taxable = max(0, ltcg - ltcg_exemption)
    ltcg_rate = get_ltcg_rate(fy)
    stcg_rate = get_stcg_rate(fy)

    ltcg_tax = ltcg_taxable * ltcg_rate
    stcg_tax = stcg * stcg_rate

    return {
        "fy": fy,
        "fund_type": fund_type,
        "ltcg": ltcg,
        "stcg": stcg,
        "ltcg_exemption": min(ltcg, ltcg_exemption),
        "ltcg_taxable": ltcg_taxable,
        "ltcg_rate": ltcg_rate,
        "ltcg_tax": ltcg_tax,
        "stcg_rate": stcg_rate,
        "stcg_tax": stcg_tax,
        "total_tax": ltcg_tax + stcg_tax,
    }
