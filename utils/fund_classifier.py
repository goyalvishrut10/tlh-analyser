"""Classify mutual funds and stocks for tax treatment."""

EQUITY_KEYWORDS = [
    "NIFTY", "SENSEX", "MIDCAP", "SMALLCAP", "SMALL CAP", "MID CAP",
    "LARGE CAP", "LARGECAP", "FLEXI", "MULTI CAP", "MULTICAP",
    "BLUECHIP", "BLUE CHIP", "FOCUSED", "VALUE", "CONTRA",
    "DIVIDEND YIELD", "ELSS", "TAX SAVER", "TAX SAVING",
    "EQUITY", "INDEX", "NEXT 50", "EQUAL WEIGHT",
    "GROWTH", "OPPORTUNITIES", "ADVANTAGE",
    "HYBRID", "BALANCED ADVANTAGE", "AGGRESSIVE",
    "DYNAMIC ASSET", "ASSET ALLOCATION",
    "FLEXICAP", "QUANT",
]

DEBT_KEYWORDS = [
    "LIQUID", "OVERNIGHT", "ULTRA SHORT", "LOW DURATION",
    "SHORT DURATION", "SHORT TERM", "MEDIUM DURATION", "MEDIUM TERM",
    "LONG DURATION", "GILT", "CORPORATE BOND", "CREDIT RISK",
    "BANKING AND PSU", "DYNAMIC BOND", "MONEY MARKET",
    "FLOATING RATE", "DEBT", "INCOME", "FIXED MATURITY",
    "TARGET MATURITY", "CONSERVATIVE",
]


def classify_fund(fund_name: str) -> str:
    """Return 'equity' or 'debt' based on fund name keywords."""
    name_upper = fund_name.upper()

    for kw in DEBT_KEYWORDS:
        if kw in name_upper:
            return "debt"

    for kw in EQUITY_KEYWORDS:
        if kw in name_upper:
            return "equity"

    # Default to equity (most common in Indian MF portfolios)
    return "equity"


def classify_asset(name: str, asset_type: str = "mutual_fund") -> str:
    """
    Return 'equity' or 'debt' based on asset type and name.
    Stocks are always equity. Mutual funds use keyword classification.
    """
    if asset_type == "stock":
        return "equity"
    return classify_fund(name)
