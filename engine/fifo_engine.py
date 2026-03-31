"""
FIFO Lot Tracking Engine.

Maintains buy lots per fund/folio and matches sells against them
using First In, First Out to calculate capital gains.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Dict, Tuple, Optional
from copy import deepcopy

import pandas as pd

from utils.date_utils import get_financial_year, is_ltcg_equity
from utils.fund_classifier import classify_fund, classify_asset
from engine.tax_rules import calculate_tax


@dataclass
class Lot:
    buy_date: date
    fund_name: str
    folio: str
    buy_nav: float
    units_remaining: float
    buy_amount: float

    @property
    def cost_per_unit(self) -> float:
        if self.units_remaining == 0:
            return self.buy_nav
        return self.buy_nav


@dataclass
class CapitalGain:
    sell_date: date
    fund_name: str
    folio: str
    units_sold: float
    buy_date: date
    buy_nav: float
    sell_nav: float
    holding_days: int
    gain_type: str  # "LTCG" or "STCG"
    gain_amount: float
    tax_payable: float
    financial_year: str


class FIFOEngine:
    """Manages FIFO lot tracking and capital gain computation."""

    def __init__(self):
        # lots[fund_key] = list of Lot objects, sorted by buy_date
        self.lots: Dict[str, List[Lot]] = {}
        self.gains: List[CapitalGain] = []

    def _fund_key(self, fund_name: str, folio: str) -> str:
        return f"{fund_name}||{folio}"

    def add_buy(self, buy_date, fund_name: str, folio: str,
                nav: float, units: float, amount: float):
        """Add a new buy lot."""
        if isinstance(buy_date, datetime):
            buy_date = buy_date.date()

        key = self._fund_key(fund_name, folio)
        if key not in self.lots:
            self.lots[key] = []

        self.lots[key].append(Lot(
            buy_date=buy_date,
            fund_name=fund_name,
            folio=folio,
            buy_nav=nav,
            units_remaining=round(units, 3),
            buy_amount=amount,
        ))
        # Keep lots sorted by buy_date (FIFO)
        self.lots[key].sort(key=lambda l: l.buy_date)

    def process_sell(self, sell_date, fund_name: str, folio: str,
                     sell_nav: float, units_to_sell: float,
                     asset_type: str = "mutual_fund") -> List[CapitalGain]:
        """
        Process a sell/redemption using FIFO.
        Returns list of CapitalGain records for this transaction.
        """
        if isinstance(sell_date, datetime):
            sell_date = sell_date.date()

        key = self._fund_key(fund_name, folio)
        lots = self.lots.get(key, [])
        gains = []
        remaining = round(units_to_sell, 3)
        fund_type = classify_asset(fund_name, asset_type)
        fy = get_financial_year(sell_date)

        for lot in lots:
            if remaining <= 0.001:
                break
            if lot.units_remaining <= 0.001:
                continue

            units_from_lot = min(lot.units_remaining, remaining)
            lot.units_remaining = round(lot.units_remaining - units_from_lot, 3)
            remaining = round(remaining - units_from_lot, 3)

            hdays = (sell_date - lot.buy_date).days
            if fund_type == "equity":
                gain_type = "LTCG" if hdays > 365 else "STCG"
            else:
                gain_type = "STCG"  # All debt gains are STCG post Apr 2023

            gain_amount = (sell_nav - lot.buy_nav) * units_from_lot

            cg = CapitalGain(
                sell_date=sell_date,
                fund_name=fund_name,
                folio=folio,
                units_sold=units_from_lot,
                buy_date=lot.buy_date,
                buy_nav=lot.buy_nav,
                sell_nav=sell_nav,
                holding_days=hdays,
                gain_type=gain_type,
                gain_amount=round(gain_amount, 2),
                tax_payable=0.0,  # Calculated later at FY level
                financial_year=fy,
            )
            gains.append(cg)

        # Remove exhausted lots
        self.lots[key] = [l for l in lots if l.units_remaining > 0.001]

        self.gains.extend(gains)
        return gains

    def get_holdings(self) -> pd.DataFrame:
        """Return current holdings from remaining lots."""
        records = []
        for key, lots in self.lots.items():
            for lot in lots:
                if lot.units_remaining > 0.001:
                    records.append({
                        "fund_name": lot.fund_name,
                        "folio": lot.folio,
                        "buy_date": lot.buy_date,
                        "buy_nav": lot.buy_nav,
                        "units": lot.units_remaining,
                        "invested_value": round(lot.buy_nav * lot.units_remaining, 2),
                    })
        if not records:
            return pd.DataFrame(columns=[
                "fund_name", "folio", "buy_date", "buy_nav",
                "units", "invested_value"
            ])
        return pd.DataFrame(records)

    def get_fund_summary(self) -> pd.DataFrame:
        """Aggregate holdings by fund."""
        holdings = self.get_holdings()
        if holdings.empty:
            return holdings

        summary = holdings.groupby("fund_name").agg(
            total_units=("units", "sum"),
            total_invested=("invested_value", "sum"),
        ).reset_index()

        summary["fifo_avg_cost"] = (
            summary["total_invested"] / summary["total_units"]
        ).round(4)

        return summary

    def get_gains_df(self) -> pd.DataFrame:
        """Return all capital gains as DataFrame."""
        if not self.gains:
            return pd.DataFrame(columns=[
                "sell_date", "fund_name", "folio", "units_sold",
                "buy_date", "buy_nav", "sell_nav", "holding_days",
                "gain_type", "gain_amount", "tax_payable", "financial_year"
            ])
        return pd.DataFrame([vars(g) for g in self.gains])

    def get_yearly_tax_report(self) -> pd.DataFrame:
        """Calculate year-by-year tax report."""
        gains_df = self.get_gains_df()
        if gains_df.empty:
            return pd.DataFrame(columns=[
                "fy", "ltcg", "stcg", "ltcg_exemption", "ltcg_taxable",
                "ltcg_tax", "stcg_tax", "total_tax"
            ])

        reports = []
        for fy, group in gains_df.groupby("financial_year"):
            ltcg = group[group["gain_type"] == "LTCG"]["gain_amount"].sum()
            stcg = group[group["gain_type"] == "STCG"]["gain_amount"].sum()

            tax_info = calculate_tax(ltcg, stcg, fy, "equity")
            reports.append(tax_info)

        df = pd.DataFrame(reports)
        # Sort by FY
        df = df.sort_values("fy").reset_index(drop=True)
        return df

    def get_unrealized_gains(self, current_navs: Dict[str, float],
                             as_of_date: Optional[date] = None) -> pd.DataFrame:
        """
        Calculate unrealized gains for current holdings.
        current_navs: {fund_name: current_nav}
        """
        records = []
        for key, lots in self.lots.items():
            for lot in lots:
                if lot.units_remaining <= 0.001:
                    continue
                fund = lot.fund_name
                current_nav = current_navs.get(fund, lot.buy_nav)
                ref_date = as_of_date or date.today()

                hdays = (ref_date - lot.buy_date).days
                gain_type = "LTCG" if hdays > 365 else "STCG"
                gain = (current_nav - lot.buy_nav) * lot.units_remaining

                records.append({
                    "fund_name": fund,
                    "folio": lot.folio,
                    "buy_date": lot.buy_date,
                    "buy_nav": lot.buy_nav,
                    "current_nav": current_nav,
                    "units": lot.units_remaining,
                    "holding_days": hdays,
                    "gain_type": gain_type,
                    "unrealized_gain": round(gain, 2),
                })

        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)


def process_transactions(df: pd.DataFrame) -> FIFOEngine:
    """
    Process a transactions DataFrame through FIFO engine.
    Returns populated FIFOEngine instance.
    """
    engine = FIFOEngine()

    # Ensure asset_type column exists (backward compatibility)
    if "asset_type" not in df.columns:
        df = df.copy()
        df["asset_type"] = "mutual_fund"

    for _, row in df.iterrows():
        txn_date = row["date"]
        if isinstance(txn_date, pd.Timestamp):
            txn_date = txn_date.date()

        asset_type = row.get("asset_type", "mutual_fund")

        if row["is_buy"]:
            engine.add_buy(
                buy_date=txn_date,
                fund_name=row["fund_name"],
                folio=row["folio"],
                nav=row["nav"],
                units=row["units"],
                amount=row["amount"],
            )
        elif row["is_sell"]:
            engine.process_sell(
                sell_date=txn_date,
                fund_name=row["fund_name"],
                folio=row["folio"],
                sell_nav=row["nav"],
                units_to_sell=row["units"],
                asset_type=asset_type,
            )

    return engine
