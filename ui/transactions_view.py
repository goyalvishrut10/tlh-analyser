"""Transactions table view."""

import streamlit as st
import pandas as pd

from utils.formatters import format_inr, format_nav, format_units


def render_transactions_view(transactions_df: pd.DataFrame):
    """Render the raw transactions table."""
    st.header("📋 Transactions")

    if transactions_df.empty:
        st.info("No transactions found. Upload a CAMS PDF to get started.")
        return

    # Fund filter
    funds = ["All Funds"] + sorted(transactions_df["fund_name"].unique().tolist())
    selected_fund = st.selectbox("Filter by Fund", funds, key="txn_fund_filter")

    filtered = transactions_df.copy()
    if selected_fund != "All Funds":
        filtered = filtered[filtered["fund_name"] == selected_fund]

    # Type filter
    types = ["All Types"] + sorted(filtered["transaction_type"].unique().tolist())
    selected_type = st.selectbox("Filter by Type", types, key="txn_type_filter")

    if selected_type != "All Types":
        filtered = filtered[filtered["transaction_type"] == selected_type]

    # Display
    display_df = filtered[[
        "date", "fund_name", "folio", "transaction_type",
        "amount", "nav", "units", "cumulative_units"
    ]].copy()

    display_df["date"] = pd.to_datetime(display_df["date"]).dt.strftime("%d-%b-%Y")
    display_df.columns = [
        "Date", "Fund", "Folio", "Type",
        "Amount (₹)", "NAV (₹)", "Units", "Balance"
    ]

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
    )

    # Summary stats
    col1, col2, col3 = st.columns(3)
    with col1:
        buys = filtered[filtered["is_buy"]]
        st.metric("Total Invested", format_inr(buys["amount"].sum()))
    with col2:
        sells = filtered[filtered["is_sell"]]
        st.metric("Total Redeemed", format_inr(sells["amount"].sum()))
    with col3:
        st.metric("Total Transactions", len(filtered))
