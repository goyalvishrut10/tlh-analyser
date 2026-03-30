"""Year-by-year tax report view."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from engine.fifo_engine import FIFOEngine
from utils.formatters import format_inr


def render_tax_report_view(engine: FIFOEngine):
    """Render the year-by-year capital gains and tax report."""
    st.header("📊 Year-by-Year Tax Report")

    tax_report = engine.get_yearly_tax_report()
    gains_df = engine.get_gains_df()

    if tax_report.empty:
        st.info("No realized gains found. Your portfolio may have only buys so far.")
        return

    # --- Bar Chart ---
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=tax_report["fy"],
        y=tax_report["ltcg"],
        name="LTCG",
        marker_color="#2ecc71",
    ))
    fig.add_trace(go.Bar(
        x=tax_report["fy"],
        y=tax_report["stcg"],
        name="STCG",
        marker_color="#e74c3c",
    ))
    fig.update_layout(
        barmode="group",
        title="Capital Gains by Financial Year",
        xaxis_title="Financial Year",
        yaxis_title="Gain Amount (₹)",
        template="plotly_white",
        height=400,
    )
    st.plotly_chart(fig, use_container_width=True)

    # --- Summary Metrics ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total LTCG", format_inr(tax_report["ltcg"].sum()))
    with col2:
        st.metric("Total STCG", format_inr(tax_report["stcg"].sum()))
    with col3:
        total_tax = tax_report["total_tax"].sum()
        st.metric("Total Tax Liability", format_inr(total_tax))
    with col4:
        total_exemption = tax_report["ltcg_exemption"].sum()
        st.metric("Total Exemption Used", format_inr(total_exemption))

    # --- Detailed Table ---
    st.subheader("Detailed Breakdown")
    display = tax_report[[
        "fy", "ltcg", "stcg", "ltcg_exemption",
        "ltcg_taxable", "ltcg_tax", "stcg_tax", "total_tax"
    ]].copy()

    display.columns = [
        "FY", "LTCG (₹)", "STCG (₹)", "Exemption Used (₹)",
        "Taxable LTCG (₹)", "LTCG Tax (₹)", "STCG Tax (₹)", "Total Tax (₹)"
    ]

    st.dataframe(display, use_container_width=True, hide_index=True)

    # --- Cumulative Tax Chart ---
    tax_report["cumulative_tax"] = tax_report["total_tax"].cumsum()
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=tax_report["fy"],
        y=tax_report["cumulative_tax"],
        mode="lines+markers",
        name="Cumulative Tax",
        line=dict(color="#3498db", width=3),
        marker=dict(size=8),
    ))
    fig2.update_layout(
        title="Cumulative Tax Paid Over Years",
        xaxis_title="Financial Year",
        yaxis_title="Cumulative Tax (₹)",
        template="plotly_white",
        height=350,
    )
    st.plotly_chart(fig2, use_container_width=True)

    # --- Detailed Gains Table ---
    with st.expander("📄 View Individual Capital Gain Entries"):
        if not gains_df.empty:
            show_gains = gains_df[[
                "sell_date", "fund_name", "units_sold", "buy_date",
                "buy_nav", "sell_nav", "holding_days", "gain_type",
                "gain_amount", "financial_year"
            ]].copy()
            show_gains["sell_date"] = pd.to_datetime(show_gains["sell_date"]).dt.strftime("%d-%b-%Y")
            show_gains["buy_date"] = pd.to_datetime(show_gains["buy_date"]).dt.strftime("%d-%b-%Y")
            show_gains.columns = [
                "Sell Date", "Fund", "Units Sold", "Buy Date",
                "Buy NAV", "Sell NAV", "Days Held", "Type",
                "Gain (₹)", "FY"
            ]
            st.dataframe(show_gains, use_container_width=True, hide_index=True)
