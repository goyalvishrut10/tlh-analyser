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
        st.info("No transactions to simulate. Upload a CAMS PDF first.")
        return

    st.markdown("""
    > **What is Tax Harvesting?**  
    > Selling equity MF units annually to book LTCG up to the exemption limit (₹1.25L),
    > then immediately re-buying. This resets your cost basis and saves future tax.
    > This simulation shows what you could have saved.
    """)

    with st.spinner("Running harvesting simulation..."):
        result = simulate_harvesting(transactions_df)

    actual = result["actual_tax_report"]
    simulated = result["simulated_tax_report"]
    total_saved = result["total_tax_saved"]
    harvest_results = result["harvest_results"]

    if actual.empty:
        st.info("No realized gains to compare. The simulation needs redemption history.")
        return

    # --- Big Savings Number ---
    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        actual_total = actual["total_tax"].sum() if not actual.empty else 0
        st.metric("Actual Tax Paid", format_inr(actual_total))
    with col2:
        sim_total = simulated["total_tax"].sum() if not simulated.empty else 0
        st.metric("Tax with Harvesting", format_inr(sim_total))
    with col3:
        st.metric(
            "💰 Total Tax Saved",
            format_inr(total_saved),
            delta=f"-{format_inr(total_saved)}",
            delta_color="inverse",
        )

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
            name="Without Harvesting",
            marker_color="#e74c3c",
        ))
        fig.add_trace(go.Bar(
            x=all_fys, y=sim_taxes,
            name="With Harvesting",
            marker_color="#2ecc71",
        ))
        fig.update_layout(
            barmode="group",
            title="Tax Comparison: Actual vs With Harvesting",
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
        comparison.columns = ["FY", "Tax Without Harvesting"]

        if not simulated.empty:
            sim_map = dict(zip(simulated["fy"], simulated["total_tax"]))
            comparison["Tax With Harvesting"] = comparison["FY"].map(
                lambda fy: sim_map.get(fy, 0)
            )
        else:
            comparison["Tax With Harvesting"] = 0

        comparison["Saved"] = (
            comparison["Tax Without Harvesting"] - comparison["Tax With Harvesting"]
        )
        st.dataframe(comparison, use_container_width=True, hide_index=True)

    # --- Harvest Events ---
    if harvest_results:
        with st.expander("📝 Simulated Harvest Events"):
            hr_data = [{
                "FY": h.fy,
                "Fund": h.fund_name,
                "Units Harvested": f"{h.units_harvested:.3f}",
                "Gain Booked": format_inr(h.harvested_gain),
                "Tax Saved": format_inr(h.tax_saved),
            } for h in harvest_results]
            st.dataframe(pd.DataFrame(hr_data), use_container_width=True, hide_index=True)
