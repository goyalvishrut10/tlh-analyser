"""Main dashboard layout."""

import streamlit as st
import pandas as pd

from engine.fifo_engine import FIFOEngine
from utils.formatters import format_inr
from utils.fund_classifier import classify_fund


def render_dashboard(engine: FIFOEngine, transactions_df: pd.DataFrame):
    """Render the portfolio overview dashboard."""
    st.header("🏠 Portfolio Overview")

    if transactions_df.empty:
        st.info("Upload a CAMS CAS PDF to see your portfolio overview.")
        return

    # Summary metrics
    buys = transactions_df[transactions_df["is_buy"]]
    sells = transactions_df[transactions_df["is_sell"]]

    total_invested = buys["amount"].sum()
    total_redeemed = sells["amount"].sum()

    holdings = engine.get_holdings()
    fund_summary = engine.get_fund_summary()

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Invested", format_inr(total_invested))
    with col2:
        st.metric("Total Redeemed", format_inr(total_redeemed))
    with col3:
        st.metric("Net Investment", format_inr(total_invested - total_redeemed))
    with col4:
        n_funds = transactions_df["fund_name"].nunique()
        st.metric("Funds", n_funds)

    st.markdown("---")

    # Fund-wise holdings
    if not fund_summary.empty:
        st.subheader("Current Holdings (FIFO Lots)")

        display = fund_summary.copy()
        display["fund_type"] = display["fund_name"].apply(classify_fund)
        display = display[[
            "fund_name", "fund_type", "total_units",
            "total_invested", "fifo_avg_cost"
        ]]
        display.columns = [
            "Fund", "Type", "Units Held",
            "Invested Value (₹)", "FIFO Avg Cost (₹)"
        ]
        st.dataframe(display, use_container_width=True, hide_index=True)

        # Breakdown by type
        col1, col2 = st.columns(2)
        equity_funds = fund_summary[
            fund_summary["fund_name"].apply(classify_fund) == "equity"
        ]
        debt_funds = fund_summary[
            fund_summary["fund_name"].apply(classify_fund) == "debt"
        ]

        with col1:
            st.metric(
                "Equity Holdings",
                format_inr(equity_funds["total_invested"].sum())
            )
        with col2:
            st.metric(
                "Debt Holdings",
                format_inr(debt_funds["total_invested"].sum())
            )
    else:
        st.info("No current holdings — all units may have been redeemed.")

    # Transaction timeline
    st.subheader("Transaction Timeline")
    timeline = transactions_df.copy()
    timeline["month"] = pd.to_datetime(timeline["date"]).dt.to_period("M").astype(str)

    monthly = timeline.groupby(["month", "is_buy"]).agg(
        total_amount=("amount", "sum")
    ).reset_index()

    buy_monthly = monthly[monthly["is_buy"] == True]
    sell_monthly = monthly[monthly["is_buy"] == False]

    import plotly.graph_objects as go

    fig = go.Figure()
    if not buy_monthly.empty:
        fig.add_trace(go.Bar(
            x=buy_monthly["month"],
            y=buy_monthly["total_amount"],
            name="Invested",
            marker_color="#2ecc71",
        ))
    if not sell_monthly.empty:
        fig.add_trace(go.Bar(
            x=sell_monthly["month"],
            y=sell_monthly["total_amount"],
            name="Redeemed",
            marker_color="#e74c3c",
        ))
    fig.update_layout(
        barmode="stack",
        title="Monthly Investment vs Redemption",
        xaxis_title="Month",
        yaxis_title="Amount (₹)",
        template="plotly_white",
        height=350,
    )
    st.plotly_chart(fig, use_container_width=True)
