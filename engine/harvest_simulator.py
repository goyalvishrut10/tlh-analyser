"""
Tax Harvesting Simulator.

Simulates what would have happened if the investor had harvested
LTCG up to the exemption limit every financial year.
"""

from datetime import date
from typing import Dict, List, Optional
from copy import deepcopy
from dataclasses import dataclass

import pandas as pd

from engine.fifo_engine import FIFOEngine, Lot, process_transactions
from engine.tax_rules import get_ltcg_exemption, get_ltcg_rate, get_stcg_rate
from utils.date_utils import get_financial_year, get_fy_range, all_financial_years


@dataclass
class HarvestResult:
    fy: str
    unrealized_ltcg_before: float
    harvested_gain: float
    tax_saved: float
    units_harvested: float
    fund_name: str


def simulate_harvesting(
    transactions_df: pd.DataFrame,
    nav_history: Optional[Dict[str, Dict[date, float]]] = None,
) -> Dict:
    """
    Simulate tax harvesting for each FY.

    If nav_history is not provided, uses the latest NAV from transactions
    as a proxy for harvest date NAV.

    Returns dict with:
        - harvest_results: list of HarvestResult per FY
        - actual_tax_report: DataFrame (without harvesting)
        - simulated_tax_report: DataFrame (with harvesting)
        - total_tax_saved: float
    """
    if transactions_df.empty:
        return {
            "harvest_results": [],
            "actual_tax_report": pd.DataFrame(),
            "simulated_tax_report": pd.DataFrame(),
            "total_tax_saved": 0.0,
        }

    # Build actual engine (no harvesting)
    actual_engine = process_transactions(transactions_df)
    actual_tax = actual_engine.get_yearly_tax_report()

    # Build simulated engine (with harvesting injected)
    sim_engine = _simulate_with_harvesting(transactions_df, nav_history)
    sim_tax = sim_engine["tax_report"]
    harvest_results = sim_engine["harvest_results"]

    # Calculate total saved
    actual_total = actual_tax["total_tax"].sum() if not actual_tax.empty else 0
    sim_total = sim_tax["total_tax"].sum() if not sim_tax.empty else 0
    total_saved = max(0, actual_total - sim_total)

    return {
        "harvest_results": harvest_results,
        "actual_tax_report": actual_tax,
        "simulated_tax_report": sim_tax,
        "total_tax_saved": round(total_saved, 2),
    }


def _simulate_with_harvesting(
    transactions_df: pd.DataFrame,
    nav_history: Optional[Dict[str, Dict[date, float]]] = None,
) -> Dict:
    """
    Re-process transactions but inject harvest sell+rebuy before each FY end.
    """
    df = transactions_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    # Get date range
    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    fys = all_financial_years(min_date, max_date)
    harvest_results = []

    # Build NAV lookup from transactions
    nav_lookup = {}
    for _, row in df.iterrows():
        nav_lookup.setdefault(row["fund_name"], {})[row["date"].date()] = row["nav"]

    # For simulation, we replay transactions chronologically
    # and inject harvest events on Mar 15 of each FY
    sim_engine = FIFOEngine()
    sim_gains_by_fy = {}

    # Convert all transactions to sorted events
    events = []
    for _, row in df.iterrows():
        events.append({
            "date": row["date"].date(),
            "type": "transaction",
            "data": row,
        })

    # Add harvest events on Mar 15 of each FY
    for fy in fys:
        _, fy_end = get_fy_range(fy)
        harvest_date = date(fy_end.year, 3, 15)
        if min_date < harvest_date <= max_date:
            events.append({
                "date": harvest_date,
                "type": "harvest",
                "fy": fy,
            })

    # Sort events by date (transactions before harvests on same day)
    events.sort(key=lambda e: (e["date"], 0 if e["type"] == "transaction" else 1))

    for event in events:
        if event["type"] == "transaction":
            row = event["data"]
            txn_date = event["date"]

            if row["is_buy"]:
                sim_engine.add_buy(
                    buy_date=txn_date,
                    fund_name=row["fund_name"],
                    folio=row["folio"],
                    nav=row["nav"],
                    units=row["units"],
                    amount=row["amount"],
                )
            elif row["is_sell"]:
                gains = sim_engine.process_sell(
                    sell_date=txn_date,
                    fund_name=row["fund_name"],
                    folio=row["folio"],
                    sell_nav=row["nav"],
                    units_to_sell=row["units"],
                )
        elif event["type"] == "harvest":
            fy = event["fy"]
            harvest_date = event["date"]
            exemption = get_ltcg_exemption(fy)

            # Find all funds with unrealized LTCG
            for key, lots in list(sim_engine.lots.items()):
                fund_name = lots[0].fund_name if lots else None
                if not fund_name:
                    continue

                # Get best available NAV for this date
                fund_navs = nav_lookup.get(fund_name, {})
                # Find closest NAV to harvest_date
                current_nav = _get_closest_nav(fund_navs, harvest_date)
                if current_nav is None:
                    continue

                # Calculate unrealized LTCG for this fund
                ltcg_available = 0.0
                harvest_candidates = []
                for lot in lots:
                    if lot.units_remaining <= 0.001:
                        continue
                    hdays = (harvest_date - lot.buy_date).days
                    if hdays > 365:
                        gain = (current_nav - lot.buy_nav) * lot.units_remaining
                        if gain > 0:
                            ltcg_available += gain
                            harvest_candidates.append((lot, current_nav, gain))

                if ltcg_available <= 0:
                    continue

                # Harvest up to exemption limit
                gains_already_booked = sum(
                    g.gain_amount for g in sim_engine.gains
                    if g.financial_year == fy and g.gain_type == "LTCG"
                )
                harvest_budget = max(0, exemption - gains_already_booked)

                if harvest_budget <= 0:
                    continue

                total_harvested = 0.0
                total_units = 0.0
                for lot, nav, gain in harvest_candidates:
                    if total_harvested >= harvest_budget:
                        break

                    remaining_budget = harvest_budget - total_harvested
                    gain_per_unit = nav - lot.buy_nav
                    if gain_per_unit <= 0:
                        continue

                    units_to_harvest = min(
                        lot.units_remaining,
                        remaining_budget / gain_per_unit,
                    )
                    units_to_harvest = round(units_to_harvest, 3)

                    # Simulate sell
                    sim_engine.process_sell(
                        sell_date=harvest_date,
                        fund_name=fund_name,
                        folio=lot.folio,
                        sell_nav=nav,
                        units_to_sell=units_to_harvest,
                    )

                    # Simulate immediate re-buy at same NAV
                    sim_engine.add_buy(
                        buy_date=harvest_date,
                        fund_name=fund_name,
                        folio=lot.folio,
                        nav=nav,
                        units=units_to_harvest,
                        amount=round(nav * units_to_harvest, 2),
                    )

                    harvested_gain = gain_per_unit * units_to_harvest
                    total_harvested += harvested_gain
                    total_units += units_to_harvest

                if total_harvested > 0:
                    ltcg_rate = get_ltcg_rate(fy)
                    # Tax saved = the harvested gain was within exemption, so no tax
                    tax_saved = total_harvested * ltcg_rate

                    harvest_results.append(HarvestResult(
                        fy=fy,
                        unrealized_ltcg_before=ltcg_available,
                        harvested_gain=round(total_harvested, 2),
                        tax_saved=round(tax_saved, 2),
                        units_harvested=round(total_units, 3),
                        fund_name=fund_name,
                    ))

    sim_tax_report = sim_engine.get_yearly_tax_report()

    return {
        "tax_report": sim_tax_report,
        "harvest_results": harvest_results,
    }


def _get_closest_nav(navs: Dict[date, float], target: date) -> Optional[float]:
    """Get the NAV closest to (but not after) the target date."""
    if not navs:
        return None
    valid = [(d, n) for d, n in navs.items() if d <= target]
    if not valid:
        # Use earliest available
        valid = list(navs.items())
    valid.sort(key=lambda x: abs((x[0] - target).days))
    return valid[0][1] if valid else None


def get_harvest_recommendations(
    engine: FIFOEngine,
    current_navs: Dict[str, float],
    as_of_date: Optional[date] = None,
) -> pd.DataFrame:
    """
    Generate harvest recommendations for current portfolio.

    Returns DataFrame with:
        fund_name, units_to_sell, estimated_gain, tax_saving, action
    """
    ref_date = as_of_date or date.today()
    fy = get_financial_year(ref_date)
    exemption = get_ltcg_exemption(fy)
    ltcg_rate = get_ltcg_rate(fy)

    # Already realized LTCG this FY
    gains_df = engine.get_gains_df()
    realized_ltcg = 0.0
    if not gains_df.empty:
        fy_gains = gains_df[
            (gains_df["financial_year"] == fy) &
            (gains_df["gain_type"] == "LTCG")
        ]
        realized_ltcg = fy_gains["gain_amount"].sum()

    remaining_exemption = max(0, exemption - realized_ltcg)

    if remaining_exemption <= 0:
        return pd.DataFrame(columns=[
            "fund_name", "units_to_sell", "estimated_gain",
            "tax_saving", "action"
        ])

    recommendations = []
    budget = remaining_exemption

    for key, lots in engine.lots.items():
        if budget <= 0:
            break

        for lot in lots:
            if budget <= 0:
                break
            if lot.units_remaining <= 0.001:
                continue

            fund = lot.fund_name
            nav = current_navs.get(fund)
            if nav is None:
                continue

            hdays = (ref_date - lot.buy_date).days
            if hdays <= 365:
                continue  # Skip STCG lots

            gain_per_unit = nav - lot.buy_nav
            if gain_per_unit <= 0:
                continue

            units = min(lot.units_remaining, budget / gain_per_unit)
            units = round(units, 3)
            gain = round(gain_per_unit * units, 2)
            saving = round(gain * ltcg_rate, 2)

            recommendations.append({
                "fund_name": fund,
                "units_to_sell": units,
                "buy_date": lot.buy_date,
                "buy_nav": lot.buy_nav,
                "current_nav": nav,
                "estimated_gain": gain,
                "tax_saving": saving,
                "action": f"Sell {units:.3f} units & re-buy immediately",
            })

            budget -= gain

    if not recommendations:
        return pd.DataFrame(columns=[
            "fund_name", "units_to_sell", "buy_date", "buy_nav",
            "current_nav", "estimated_gain", "tax_saving", "action"
        ])

    return pd.DataFrame(recommendations)
