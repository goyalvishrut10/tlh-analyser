"""Average price discrepancy view: FIFO vs App-shown average."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from engine.fifo_engine import FIFOEngine
from utils.formatters import format_inr, format_nav


def _compute_app_avg_cost(transactions_df: pd.DataFrame, fund_name: str) -> dict:
    """
    Compute the running weighted average cost the way broker apps do it.

    App method (running weighted average):
    - On BUY: new_avg = (old_cost + buy_amount) / (old_units + buy_units)
    - On SELL: cost reduces proportionally at current average, avg stays same
    """
    fund_df = transactions_df[transactions_df["fund_name"] == fund_name].sort_values("date")

    running_units = 0.0
    running_cost = 0.0  # total cost basis at current avg

    for _, row in fund_df.iterrows():
        if row["is_buy"]:
            running_cost += row["amount"]
            running_units += row["units"]
        elif row["is_sell"]:
            if running_units > 0.001:
                avg = running_cost / running_units
                sell_units = min(row["units"], running_units)
                running_cost -= avg * sell_units
                running_units -= sell_units

    if running_units <= 0.001:
        return None

    return {
        "fund_name": fund_name,
        "app_avg_cost": round(running_cost / running_units, 4),
        "app_total_cost": round(running_cost, 2),
        "net_units": round(running_units, 3),
    }


def render_avg_price_view(engine: FIFOEngine, transactions_df: pd.DataFrame):
    """Show FIFO avg cost vs app-shown weighted average cost per fund."""
    st.header("⚖️ FIFO vs App Average Cost")

    st.markdown("""
    **What this shows and why it matters:**

    Your broker app (Groww, Zerodha, Kuvera) calculates P&L using a
    **weighted average cost**. But when you file taxes, India uses **FIFO**
    (First In, First Out) — the oldest units are sold first.

    If you've done SIPs and partial redemptions, these two numbers **diverge**.
    The difference is how much your app's P&L is wrong by — which means
    your actual tax bill will be different from what the app shows.

    - 🟢 **Positive impact** → App overstates your gain → real tax is lower
    - 🔴 **Negative impact** → App understates your gain → surprise tax bill!
    """)

    if transactions_df.empty:
        st.info("Upload a statement to see the analysis.")
        return

    # FIFO average cost per fund (from remaining lots)
    fifo_summary = engine.get_fund_summary()
    if fifo_summary.empty:
        st.info("No current holdings to analyze. All units may have been redeemed.")
        return

    # Compute app avg cost per fund using running weighted average
    app_avg = []
    for fund in fifo_summary["fund_name"].unique():
        result = _compute_app_avg_cost(transactions_df, fund)
        if result:
            app_avg.append(result)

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

    # Per-unit divergence * units = total impact on gain calculation
    merged["total_impact"] = (merged["difference"] * merged["total_units"]).round(2)

    # --- Summary ---
    total_impact = merged["total_impact"].sum()

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Holdings Analyzed", len(merged))
    with col2:
        divergent = len(merged[merged["difference"].abs() > 0.01])
        st.metric("Funds with Divergence", divergent)
    with col3:
        color = "inverse" if total_impact < 0 else "normal"
        st.metric(
            "Net P&L Difference",
            format_inr(abs(total_impact)),
            delta=f"{'App overstates' if total_impact > 0 else 'App understates'} gain",
            delta_color=color,
        )

    if abs(total_impact) < 1:
        st.success(
            "✅ **No divergence found.** FIFO and app average costs are identical. "
            "This is expected when you haven't made any partial redemptions."
        )
    elif abs(total_impact) > 10000:
        if total_impact > 0:
            st.warning(
                f"⚠️ Your app overstates gains by **{format_inr(total_impact)}**. "
                f"Your actual tax bill will be lower than what the app shows."
            )
        else:
            st.error(
                f"🚨 Your app understates gains by **{format_inr(abs(total_impact))}**. "
                f"You may owe more tax than your app shows!"
            )

    st.markdown("---")

    # --- Bar Chart ---
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=merged["fund_name"],
        y=merged["fifo_avg_cost"],
        name="FIFO Avg Cost (Tax Reality)",
        marker_color="#3498db",
    ))
    fig.add_trace(go.Bar(
        x=merged["fund_name"],
        y=merged["app_avg_cost"],
        name="App Avg Cost (What App Shows)",
        marker_color="#e67e22",
    ))
    fig.update_layout(
        barmode="group",
        title="Cost Per Unit: Tax Reality vs App Display",
        xaxis_title="Fund / Stock",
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
        "Fund / Stock", "Units Held", "FIFO Avg Cost (₹)",
        "App Avg Cost (₹)", "Per-Unit Diff (₹)", "Diff %", "Total P&L Impact (₹)"
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)

    st.markdown("""
    **How to read this table:**
    - **FIFO Avg Cost** = weighted average of your *oldest remaining* lots (what tax law uses)
    - **App Avg Cost** = running weighted average across all buys/sells (what your app shows)
    - **Per-Unit Diff** = how much the cost basis differs per unit
    - **Total P&L Impact** = Diff × Units = how much your app's profit/loss display is off

    These only diverge when you've done partial redemptions. With only SIPs and no sells,
    both methods give the same result.
    """)
