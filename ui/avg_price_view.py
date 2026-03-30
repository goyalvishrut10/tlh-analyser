"""Average price discrepancy view: FIFO vs App-shown average."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from engine.fifo_engine import FIFOEngine
from utils.formatters import format_inr, format_nav


def render_avg_price_view(engine: FIFOEngine, transactions_df: pd.DataFrame):
    """Show FIFO avg cost vs app-shown weighted average cost per fund."""
    st.header("⚖️ Avg Price: FIFO vs App")

    st.markdown("""
    > Your broker app shows **weighted average cost** for P&L calculation.
    > But Indian tax law uses **FIFO** (First In, First Out) to determine which lots are sold.
    > The gap between these two numbers is your **hidden tax surprise**.
    """)

    if transactions_df.empty:
        st.info("Upload a CAMS PDF to see the analysis.")
        return

    # FIFO average cost per fund
    fifo_summary = engine.get_fund_summary()
    if fifo_summary.empty:
        st.info("No current holdings to analyze.")
        return

    # Calculate app-shown average cost (simple weighted average of all buys)
    buys = transactions_df[transactions_df["is_buy"]].copy()
    sells = transactions_df[transactions_df["is_sell"]].copy()

    app_avg = []
    for fund in fifo_summary["fund_name"].unique():
        fund_buys = buys[buys["fund_name"] == fund]
        fund_sells = sells[sells["fund_name"] == fund]

        total_bought = fund_buys["units"].sum()
        total_sold = fund_sells["units"].sum()
        net_units = total_bought - total_sold

        if net_units <= 0.001:
            continue

        # App method: total investment / total units
        total_invested = fund_buys["amount"].sum()
        total_redeemed = fund_sells["amount"].sum()
        net_invested = total_invested - total_redeemed

        app_cost = net_invested / net_units if net_units > 0 else 0

        app_avg.append({
            "fund_name": fund,
            "app_avg_cost": round(app_cost, 4),
            "net_units": round(net_units, 3),
        })

    if not app_avg:
        st.info("No active holdings to compare.")
        return

    app_df = pd.DataFrame(app_avg)

    # Merge with FIFO data
    merged = pd.merge(
        fifo_summary[["fund_name", "total_units", "total_invested", "fifo_avg_cost"]],
        app_df,
        on="fund_name",
        how="inner",
    )

    if merged.empty:
        st.info("No matching funds found between FIFO and app averages.")
        return

    merged["difference"] = merged["fifo_avg_cost"] - merged["app_avg_cost"]
    merged["diff_pct"] = (
        (merged["difference"] / merged["app_avg_cost"]) * 100
    ).round(2)

    # Per-unit divergence * units = total impact
    merged["total_impact"] = (merged["difference"] * merged["total_units"]).round(2)

    # --- Summary Warning ---
    total_impact = merged["total_impact"].sum()
    if abs(total_impact) > 10000:
        st.warning(
            f"⚠️ Total cost basis divergence: **{format_inr(abs(total_impact))}**. "
            f"Your app-shown P&L may be misleading by this amount."
        )

    # --- Bar Chart ---
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=merged["fund_name"],
        y=merged["fifo_avg_cost"],
        name="FIFO Avg Cost",
        marker_color="#3498db",
    ))
    fig.add_trace(go.Bar(
        x=merged["fund_name"],
        y=merged["app_avg_cost"],
        name="App Shown Avg Cost",
        marker_color="#e67e22",
    ))
    fig.update_layout(
        barmode="group",
        title="FIFO vs App Average Cost Per Unit",
        xaxis_title="Fund",
        yaxis_title="Avg Cost (₹)",
        template="plotly_white",
        height=450,
        xaxis_tickangle=-45,
    )
    st.plotly_chart(fig, use_container_width=True)

    # --- Table ---
    st.subheader("Detailed Comparison")
    display = merged[[
        "fund_name", "total_units", "fifo_avg_cost",
        "app_avg_cost", "difference", "diff_pct", "total_impact"
    ]].copy()
    display.columns = [
        "Fund", "Units Held", "FIFO Avg Cost (₹)",
        "App Avg Cost (₹)", "Difference (₹)", "Diff %", "Total Impact (₹)"
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)

    st.caption(
        "**Positive difference** = FIFO cost is higher → App overstates your gain → "
        "you'll pay less tax than the app shows. "
        "**Negative difference** = FIFO cost is lower → App understates your gain → "
        "surprise tax bill! 😱"
    )
