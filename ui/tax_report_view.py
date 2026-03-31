"""Year-by-year tax report view."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from engine.fifo_engine import FIFOEngine
from utils.formatters import format_inr


def _build_scrip_breakdown(gains_df: pd.DataFrame) -> pd.DataFrame:
    """Build per-scrip LTCG/STCG breakdown from gains entries."""
    if gains_df.empty:
        return pd.DataFrame()

    rows = []
    for (fy, fund), grp in gains_df.groupby(["financial_year", "fund_name"]):
        ltcg = grp.loc[grp["gain_type"] == "LTCG", "gain_amount"].sum()
        stcg = grp.loc[grp["gain_type"] == "STCG", "gain_amount"].sum()
        net = ltcg + stcg
        n_sells = grp.groupby("sell_date").ngroups
        rows.append({
            "FY": fy,
            "Scrip / Fund": fund,
            "LTCG (₹)": round(ltcg, 2),
            "STCG (₹)": round(stcg, 2),
            "Net Gain (₹)": round(net, 2),
            "Sell Events": n_sells,
        })

    result = pd.DataFrame(rows)
    result = result.sort_values(["FY", "Net Gain (₹)"], ascending=[True, False])
    return result


def render_tax_report_view(engine: FIFOEngine):
    """Render the year-by-year capital gains and tax report."""
    st.header("📊 Capital Gains Tax Report")

    st.markdown("""
    **What this shows:**
    Every time you sold/redeemed units, a capital gain or loss was generated.
    This tab calculates the exact tax using **FIFO** — matching each sell
    against your oldest buy lots to determine holding period and gain.

    - **LTCG** (Long Term) = held > 12 months → taxed at 12.5% above ₹1.25L exemption
    - **STCG** (Short Term) = held ≤ 12 months → taxed at 20%

    *These are your actual taxable gains — what goes in your ITR.*
    """)

    tax_report = engine.get_yearly_tax_report()
    gains_df = engine.get_gains_df()

    if tax_report.empty:
        st.info(
            "📭 No realized gains found. You haven't sold or redeemed any units yet. "
            "Gains are only generated when you sell — SIPs and purchases don't create taxable events."
        )
        return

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
        st.metric("Exemption Used", format_inr(total_exemption))

    st.markdown("---")

    # --- Per-Scrip Breakdown (the key addition) ---
    st.subheader("📋 Which Scrips Generated Gains / Losses")
    st.caption(
        "Exactly which stock or fund produced LTCG and STCG — "
        "so you know what's driving your tax bill."
    )

    scrip_df = _build_scrip_breakdown(gains_df)
    if not scrip_df.empty:
        # Colour code: green for gains, red for losses
        def _highlight_gain(val):
            if isinstance(val, (int, float)):
                if val > 0:
                    return "color: #27ae60"
                elif val < 0:
                    return "color: #e74c3c"
            return ""

        fy_list = sorted(scrip_df["FY"].unique())
        fy_tabs = st.tabs(fy_list)

        for fy_tab, fy in zip(fy_tabs, fy_list):
            with fy_tab:
                fy_data = scrip_df[scrip_df["FY"] == fy].drop(columns=["FY"])

                styled = fy_data.style.map(
                    _highlight_gain, subset=["LTCG (₹)", "STCG (₹)", "Net Gain (₹)"]
                ).format({
                    "LTCG (₹)": "₹{:,.2f}",
                    "STCG (₹)": "₹{:,.2f}",
                    "Net Gain (₹)": "₹{:,.2f}",
                })
                st.dataframe(styled, use_container_width=True, hide_index=True)

                # Per-FY totals row
                fy_ltcg = fy_data["LTCG (₹)"].sum()
                fy_stcg = fy_data["STCG (₹)"].sum()
                c1, c2, c3 = st.columns(3)
                c1.metric(f"LTCG ({fy})", format_inr(fy_ltcg))
                c2.metric(f"STCG ({fy})", format_inr(fy_stcg))
                c3.metric(f"Net ({fy})", format_inr(fy_ltcg + fy_stcg))

    st.markdown("---")

    # --- Bar Chart ---
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=tax_report["fy"],
        y=tax_report["ltcg"],
        name="LTCG (Long Term)",
        marker_color="#2ecc71",
    ))
    fig.add_trace(go.Bar(
        x=tax_report["fy"],
        y=tax_report["stcg"],
        name="STCG (Short Term)",
        marker_color="#e74c3c",
    ))
    fig.update_layout(
        barmode="group",
        title="Realized Capital Gains by Financial Year",
        xaxis_title="Financial Year",
        yaxis_title="Gain Amount (₹)",
        template="plotly_white",
        height=400,
    )
    st.plotly_chart(fig, use_container_width=True)

    # --- Year-by-Year Tax Table ---
    with st.expander("📊 Year-by-Year Tax Calculation", expanded=False):
        display = tax_report[[
            "fy", "ltcg", "stcg", "ltcg_exemption",
            "ltcg_taxable", "ltcg_tax", "stcg_tax", "total_tax"
        ]].copy()

        display.columns = [
            "FY", "LTCG (₹)", "STCG (₹)", "Exemption Used (₹)",
            "Taxable LTCG (₹)", "LTCG Tax (₹)", "STCG Tax (₹)", "Total Tax (₹)"
        ]

        st.dataframe(display, use_container_width=True, hide_index=True)

        st.caption(
            "**How to read:** LTCG exemption (₹1.25L from FY2024-25, ₹1L before) is deducted first. "
            "Only gains above the exemption are taxed. STCG has no exemption."
        )

    # --- Cumulative Tax Chart ---
    tax_report = tax_report.copy()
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
        title="Cumulative Tax Over Years",
        xaxis_title="Financial Year",
        yaxis_title="Cumulative Tax (₹)",
        template="plotly_white",
        height=350,
    )
    st.plotly_chart(fig2, use_container_width=True)

    # --- Detailed Gains Table ---
    with st.expander("📄 View Individual Gain/Loss Entries (FIFO lot matching)"):
        st.caption(
            "Each row = one lot match. When you sold 100 units, FIFO may match against "
            "multiple buy lots (e.g., 50 from Jan 2023 + 50 from Mar 2023)."
        )
        if not gains_df.empty:
            show_gains = gains_df[[
                "sell_date", "fund_name", "units_sold", "buy_date",
                "buy_nav", "sell_nav", "holding_days", "gain_type",
                "gain_amount", "financial_year"
            ]].copy()
            show_gains["sell_date"] = pd.to_datetime(show_gains["sell_date"]).dt.strftime("%d-%b-%Y")
            show_gains["buy_date"] = pd.to_datetime(show_gains["buy_date"]).dt.strftime("%d-%b-%Y")
            show_gains.columns = [
                "Sell Date", "Fund", "Units Sold", "Buy Date (FIFO)",
                "Buy NAV", "Sell NAV", "Days Held", "Type",
                "Gain (₹)", "FY"
            ]
            st.dataframe(show_gains, use_container_width=True, hide_index=True)
