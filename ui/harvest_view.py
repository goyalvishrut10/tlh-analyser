"""Tax harvesting simulation view."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from engine.harvest_simulator import simulate_harvesting, HarvestResult
from utils.formatters import format_inr


def render_harvest_view(transactions_df: pd.DataFrame):
    """Render the tax harvesting simulation tab."""
    st.header("🌾 Tax Harvesting Simulation")

    if transactions_df.empty:
        st.info("No transactions to simulate. Upload a statement first.")
        return

    st.markdown("""
    **What is Tax Harvesting?**

    Every year, you can sell equity holdings to book up to **₹1.25L in LTCG tax-free**
    (₹1L before FY2024-25), then immediately re-buy at the same price.
    This resets your cost basis higher, so when you actually sell later,
    your taxable gain is lower.

    **This simulation answers:** *"How much tax would you have saved if you
    had done this every year?"*

    It replays your entire transaction history, injecting a sell+rebuy on
    March 15 of each financial year for lots with unrealized LTCG.
    """)

    with st.spinner("Running harvesting simulation..."):
        result = simulate_harvesting(transactions_df)

    actual = result["actual_tax_report"]
    simulated = result["simulated_tax_report"]
    total_saved = result["total_tax_saved"]
    harvest_results = result["harvest_results"]

    if actual.empty:
        st.info(
            "📭 No realized gains found to simulate against. "
            "Tax harvesting simulation requires at least one redemption in your history "
            "to compare actual vs simulated tax."
        )
        return

    # --- Big Savings Number ---
    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        actual_total = actual["total_tax"].sum() if not actual.empty else 0
        st.metric("Tax You Actually Paid", format_inr(actual_total))
    with col2:
        sim_total = simulated["total_tax"].sum() if not simulated.empty else 0
        st.metric("Tax If You Had Harvested", format_inr(sim_total))
    with col3:
        st.metric(
            "💰 You Could Have Saved",
            format_inr(total_saved),
            delta=f"-{format_inr(total_saved)}" if total_saved > 0 else "₹0",
            delta_color="inverse",
        )

    if total_saved > 0:
        st.success(
            f"If you had harvested gains up to the exemption limit every March, "
            f"you would have saved **{format_inr(total_saved)}** in taxes."
        )
    else:
        st.info("No savings from harvesting — you may have already been within the exemption limit.")

    # --- Side-by-Side Comparison Chart ---
    if not actual.empty:
        all_fys = sorted(set(
            actual["fy"].tolist() +
            (simulated["fy"].tolist() if not simulated.empty else [])
        ))

        actual_taxes = []
        sim_taxes = []
        for fy in all_fys:
            a = actual[actual["fy"] == fy]["total_tax"].sum() if not actual.empty else 0
            s = simulated[simulated["fy"] == fy]["total_tax"].sum() if not simulated.empty else 0
            actual_taxes.append(a)
            sim_taxes.append(s)

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=all_fys, y=actual_taxes,
            name="Without Harvesting (What You Paid)",
            marker_color="#e74c3c",
        ))
        fig.add_trace(go.Bar(
            x=all_fys, y=sim_taxes,
            name="With Harvesting (What You Could Have Paid)",
            marker_color="#2ecc71",
        ))
        fig.update_layout(
            barmode="group",
            title="Tax Comparison: Actual vs With Annual Harvesting",
            xaxis_title="Financial Year",
            yaxis_title="Tax (₹)",
            template="plotly_white",
            height=400,
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- Comparison Table ---
    st.subheader("Year-by-Year Comparison")
    if not actual.empty:
        comparison = actual[["fy", "total_tax"]].copy()
        comparison.columns = ["FY", "Tax Without Harvesting (₹)"]

        if not simulated.empty:
            sim_map = dict(zip(simulated["fy"], simulated["total_tax"]))
            comparison["Tax With Harvesting (₹)"] = comparison["FY"].map(
                lambda fy: sim_map.get(fy, 0)
            )
        else:
            comparison["Tax With Harvesting (₹)"] = 0

        comparison["Saved (₹)"] = (
            comparison["Tax Without Harvesting (₹)"] - comparison["Tax With Harvesting (₹)"]
        )
        st.dataframe(comparison, use_container_width=True, hide_index=True)

    # --- Harvest Events ---
    if harvest_results:
        with st.expander("📝 What the simulation did (sell + rebuy events)"):
            st.caption(
                "Each row = a simulated sell + immediate rebuy on March 15, "
                "booking LTCG within the annual exemption limit."
            )
            hr_data = [{
                "FY": h.fy,
                "Fund": h.fund_name,
                "Units Harvested": f"{h.units_harvested:.3f}",
                "Gain Booked (₹)": format_inr(h.harvested_gain),
                "Tax Saved (₹)": format_inr(h.tax_saved),
            } for h in harvest_results]
            st.dataframe(pd.DataFrame(hr_data), use_container_width=True, hide_index=True)

    st.markdown("""
    ---
    **Note:** This is a *what-if* simulation. In reality, same-day rebuy may get
    the next day's NAV for some AMCs. The simulation assumes same NAV for sell and rebuy.
    """)
