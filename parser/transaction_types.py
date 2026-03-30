from enum import Enum


class TransactionType(Enum):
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
    UNKNOWN = "Unknown"

    @classmethod
    def classify(cls, description: str) -> "TransactionType":
        """Classify a CAMS transaction description into a TransactionType."""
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

    @property
    def is_buy(self) -> bool:
        return self in (
            TransactionType.PURCHASE,
            TransactionType.SIP,
            TransactionType.SWITCH_IN,
            TransactionType.DIVIDEND_REINVEST,
            TransactionType.BONUS,
            TransactionType.STP_IN,
        )

    @property
    def is_sell(self) -> bool:
        return self in (
            TransactionType.REDEMPTION,
            TransactionType.SWITCH_OUT,
            TransactionType.STP_OUT,
        )

    @property
    def is_ignorable(self) -> bool:
        return self in (
            TransactionType.STAMP_DUTY,
            TransactionType.STT,
            TransactionType.DIVIDEND_PAYOUT,
            TransactionType.UNKNOWN,
        )
