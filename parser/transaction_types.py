from enum import Enum


class AssetType(Enum):
    MUTUAL_FUND = "mutual_fund"
    STOCK = "stock"


class TransactionType(Enum):
    # Mutual fund types
    PURCHASE = "Purchase"
    SIP = "Systematic Investment"
    REDEMPTION = "Redemption"
    SWITCH_IN = "Switch In"
    SWITCH_OUT = "Switch Out"
    DIVIDEND_REINVEST = "Dividend Reinvestment"
    DIVIDEND_PAYOUT = "Dividend Payout"
    BONUS = "Bonus"
    STP_IN = "STP In"
    STP_OUT = "STP Out"
    STAMP_DUTY = "Stamp Duty"
    STT = "STT"

    # Stock types
    STOCK_BUY = "Stock Buy"
    STOCK_SELL = "Stock Sell"
    STOCK_BONUS = "Stock Bonus"
    STOCK_SPLIT = "Stock Split"
    STOCK_IPO = "Stock IPO"
    STOCK_RIGHTS = "Stock Rights"
    STOCK_DIVIDEND = "Stock Dividend"

    UNKNOWN = "Unknown"

    @classmethod
    def classify(cls, description: str) -> "TransactionType":
        """Classify a CAMS/KFin transaction description into a TransactionType."""
        desc = description.upper().strip()

        if "REDEMPTION" in desc or "RED" in desc.split():
            return cls.REDEMPTION
        if "SWITCH" in desc and "OUT" in desc:
            return cls.SWITCH_OUT
        if "SWITCH" in desc and "IN" in desc:
            return cls.SWITCH_IN
        if "STP" in desc and "OUT" in desc:
            return cls.STP_OUT
        if "STP" in desc and "IN" in desc:
            return cls.STP_IN
        if "SYSTEMATIC" in desc and "INVEST" in desc:
            return cls.SIP
        if "SIP" in desc:
            return cls.SIP
        if "DIVIDEND" in desc and "REINVEST" in desc:
            return cls.DIVIDEND_REINVEST
        if "DIVIDEND" in desc or "IDCW" in desc:
            return cls.DIVIDEND_PAYOUT
        if "BONUS" in desc:
            return cls.BONUS
        if "STAMP DUTY" in desc:
            return cls.STAMP_DUTY
        if "STT" in desc:
            return cls.STT
        if "PURCHASE" in desc or "NEW" in desc:
            return cls.PURCHASE

        return cls.UNKNOWN

    @classmethod
    def classify_stock(cls, trade_type: str) -> "TransactionType":
        """Classify a stock trade type (from broker tradebook)."""
        t = trade_type.upper().strip()

        if t in ("BUY", "B"):
            return cls.STOCK_BUY
        if t in ("SELL", "S"):
            return cls.STOCK_SELL
        if "BONUS" in t:
            return cls.STOCK_BONUS
        if "SPLIT" in t:
            return cls.STOCK_SPLIT
        if "IPO" in t:
            return cls.STOCK_IPO
        if "RIGHTS" in t:
            return cls.STOCK_RIGHTS
        if "DIVIDEND" in t:
            return cls.STOCK_DIVIDEND

        return cls.UNKNOWN

    @property
    def is_buy(self) -> bool:
        return self in (
            TransactionType.PURCHASE,
            TransactionType.SIP,
            TransactionType.SWITCH_IN,
            TransactionType.DIVIDEND_REINVEST,
            TransactionType.BONUS,
            TransactionType.STP_IN,
            TransactionType.STOCK_BUY,
            TransactionType.STOCK_BONUS,
            TransactionType.STOCK_SPLIT,
            TransactionType.STOCK_IPO,
            TransactionType.STOCK_RIGHTS,
        )

    @property
    def is_sell(self) -> bool:
        return self in (
            TransactionType.REDEMPTION,
            TransactionType.SWITCH_OUT,
            TransactionType.STP_OUT,
            TransactionType.STOCK_SELL,
        )

    @property
    def is_ignorable(self) -> bool:
        return self in (
            TransactionType.STAMP_DUTY,
            TransactionType.STT,
            TransactionType.DIVIDEND_PAYOUT,
            TransactionType.STOCK_DIVIDEND,
            TransactionType.UNKNOWN,
        )
