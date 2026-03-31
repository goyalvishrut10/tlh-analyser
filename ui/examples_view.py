"""
Examples & Scenarios tab — shows real-world situations where TLH Analyzer
helps users catch commonly overlooked tax issues.
"""

import streamlit as st


def render_examples_view():
    """Render the examples / scenarios education tab."""
    st.header("💡 How This Tool Helps — Real Scenarios")

    st.markdown("""
    Most investors rely on their broker app's P&L page and get a nasty surprise at ITR time.
    Below are common scenarios this tool detects — **each one can cost you ₹5,000–₹50,000+
    in unexpected tax**.
    """)

    st.markdown("---")

    # ─── Scenario 1 ───
    with st.expander("🔴 Scenario 1: SIP + Partial Redemption → Surprise STCG", expanded=True):
        st.markdown("""
        **The Setup:**
        You run a monthly SIP of ₹10,000 in an equity mutual fund for 2 years (24 instalments).
        After 18 months, you redeem ₹50,000 for an emergency.

        **What your app shows:**
        > *Average cost: ₹45.20 | Current NAV: ₹52 | Profit: ₹6.80/unit*

        **What actually happens (FIFO):**
        Tax law uses **FIFO** — your ₹50,000 redemption is matched against
        your **oldest** SIP instalments first. The first 6 instalments were
        bought > 12 months ago (LTCG, taxed at 12.5%), but the next few were
        bought < 12 months ago (STCG, taxed at **20%**).

        **The surprise:**
        A portion of your redemption gets taxed at 20% STCG — even though
        *on average* you've held the fund for 18 months. FIFO doesn't care
        about averages; it matches specific lots.

        **What this tool shows you:**
        The **Tax Report → Per-Scrip Breakdown** shows exactly how much
        of your ₹50K redemption became LTCG vs STCG, and the exact lot
        matches in the expandable FIFO detail.
        """)

    # ─── Scenario 2 ───
    with st.expander("🔴 Scenario 2: App Average Cost ≠ FIFO Cost → Overpaying/Underpaying Tax"):
        st.markdown("""
        **The Setup:**
        You bought 100 units of a stock at ₹200, then 100 more at ₹300.
        Later you sell 50 units at ₹350.

        **What your broker app shows:**
        > *Avg cost: ₹250 | Sell price: ₹350 | Profit: ₹100 × 50 = ₹5,000*

        **What FIFO says:**
        The 50 units sold are matched against your **first** buy at ₹200.
        > *FIFO cost: ₹200 | Sell price: ₹350 | Profit: ₹150 × 50 = ₹7,500*

        **The gap: ₹2,500 extra taxable profit** that your app didn't show.
        If you filed based on the app's ₹5,000, you'd underpay tax.

        **After the sale, it gets worse:**
        Your app now recalculates avg cost as ₹250 (unchanged), but FIFO
        says your remaining 150 units have cost = 50 × ₹200 + 100 × ₹300 = ₹40,000
        (₹266.67/unit). **Every future sell will have a different gap.**

        **What this tool shows you:**
        The **Avg Price Gap** tab computes both numbers side by side for every
        holding — and shows you the ₹ impact on your portfolio.
        """)

    # ─── Scenario 3 ───
    with st.expander("🔴 Scenario 3: Missing March Harvesting → Paying Tax You Didn't Have To"):
        st.markdown("""
        **The Setup:**
        You hold ₹5L in an equity fund that gained ₹80,000 (unrealized) in FY2024-25.
        You do nothing — the gain sits in your portfolio.

        Next year (FY2025-26), the fund goes up another ₹70,000.
        You now have ₹1,50,000 unrealized gain. You redeem.

        **What happens:**
        - ₹1,25,000 is exempt (LTCG exemption)
        - ₹25,000 is taxed at 12.5% = **₹3,125 tax**

        **What you could have done:**
        In March 2025, sell and immediately rebuy the fund.
        This "harvests" the ₹80,000 gain — which is fully exempt
        (under the ₹1.25L limit). Your cost basis resets to the
        higher NAV.

        Next year when you sell, your gain is only ₹70,000 — fully
        exempt. **Total tax: ₹0** instead of ₹3,125.

        **Scale it up:**
        With ₹20L+ portfolios and multi-year gains, the savings
        can be ₹10,000–₹50,000+ per year.

        **What this tool shows you:**
        The **Tax Harvesting** tab simulates this exact strategy across
        your real transaction history — showing before vs after tax.
        """)

    # ─── Scenario 4 ───
    with st.expander("🔴 Scenario 4: Multiple Brokers → Incomplete Tax Picture"):
        st.markdown("""
        **The Setup:**
        You trade stocks on Zerodha and Upstox. You also have SIPs via
        direct plans (CAMS) and some old investments through a distributor (KFin).

        Each broker shows its own P&L. But none of them sees the full picture.

        **The problem:**
        - LTCG exemption (₹1.25L) applies to your **total** gains across
          all brokers — not per broker
        - If Zerodha shows ₹80K LTCG and Upstox shows ₹60K LTCG, your
          combined ₹1.40L LTCG means ₹15,000 is taxable
        - But each broker individually shows "fully exempt" ✅

        **What this tool shows you:**
        Upload all your files together — CAMS + KFin + Upstox + Zerodha.
        The tool combines everything and computes the **correct consolidated**
        LTCG/STCG across all sources, applying the exemption once.
        """)

    # ─── Scenario 5 ───
    with st.expander("🔴 Scenario 5: Debt Fund Tax Change (Apr 2023) → No More Indexation"):
        st.markdown("""
        **The Setup:**
        You invested ₹10L in a debt mutual fund in Jan 2022.
        Before April 2023, debt funds held > 3 years got LTCG with
        **indexation benefit** — adjusting cost for inflation → very low tax.

        **What changed:**
        From April 2023, **all** debt fund gains are taxed at your
        income tax slab rate — no LTCG benefit, no indexation.
        This can mean 30% tax instead of ~10% after indexation.

        **The surprise:**
        Many investors still think their 3+ year debt fund gains
        get favorable tax treatment. They don't.

        **What this tool shows you:**
        The Tax Report applies the **correct post-2023 rules** for debt
        funds — showing slab-rate tax so you know your real liability.
        """)

    # ─── Scenario 6 ───
    with st.expander("🔴 Scenario 6: Frequent Trading → Death by STCG"):
        st.markdown("""
        **The Setup:**
        You actively trade stocks — buying and selling within days or weeks.
        In a good year, you make ₹2L in trading profits.

        **The math:**
        Every gain within 12 months = STCG at **20%** (FY2024-25 onwards).
        ₹2,00,000 × 20% = **₹40,000 tax**.

        But it gets worse — your **losses** can only offset gains of the
        same type (STCG loss offsets STCG gain). If you have STCG profits
        on some trades and STCG losses on others, netting helps.
        But losses on LTCG stocks **cannot** offset your STCG gains.

        **What this tool shows you:**
        Upload your tradebook and the per-scrip breakdown shows exactly
        which stocks generated STCG vs LTCG, and the net position.
        You can see if your trading profits are being eaten by tax.
        """)

    st.markdown("---")

    # ─── Key Takeaways ───
    st.subheader("🎯 Key Takeaways")
    st.markdown("""
    | What People Assume | Reality |
    |---|---|
    | "My app shows my real profit" | Apps use average cost. Tax uses FIFO. They diverge after any partial sell. |
    | "I held for 2 years, so it's LTCG" | FIFO matches specific lots. Some of your SIP units may be < 12 months old. |
    | "Each broker handles my tax" | LTCG exemption is per-PAN, not per-broker. Combine all sources. |
    | "I didn't sell, so no tax" | Correct — but you may be missing a chance to harvest gains tax-free. |
    | "Debt funds are tax-efficient" | Not since April 2023. All gains are at slab rate now. |
    | "I made ₹2L trading profit!" | After 20% STCG, you actually made ₹1.6L. Is the effort worth it? |
    """)

    st.info(
        "💡 **Tip:** Upload your real data and compare what your broker app shows "
        "vs what this tool calculates. The difference is what you'd be under/over-reporting "
        "on your ITR."
    )
