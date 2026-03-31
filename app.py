"""
TLH Analyzer — Streamlit App

Parse CAMS/KFin statements, broker tradebooks (Zerodha, Groww, Upstox, etc.),
calculate FIFO-based capital gains, simulate tax harvesting,
and reveal avg price discrepancies.

Supports uploading multiple files — auto-detects format or manual override.
"""

import streamlit as st
import pandas as pd
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parser.unified_parser import parse_file, auto_detect_parser, PARSERS
from engine.fifo_engine import process_transactions
from ui.dashboard import render_dashboard
from ui.transactions_view import render_transactions_view
from ui.tax_report_view import render_tax_report_view
from ui.harvest_view import render_harvest_view
from ui.avg_price_view import render_avg_price_view
from ui.examples_view import render_examples_view

# --- Page Config ---
st.set_page_config(
    page_title="TLH Analyzer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Parser options for dropdown (Auto-detect first, then alphabetical)
PARSER_OPTIONS = ["Auto-detect"] + [v for k, v in PARSERS.items() if k != "auto"]
PARSER_KEY_MAP = {"Auto-detect": "auto"}
PARSER_KEY_MAP.update({v: k for k, v in PARSERS.items() if k != "auto"})

# --- Sidebar ---
st.sidebar.title("📊 TLH Analyzer")
st.sidebar.markdown("---")

# --- Multi-file Upload ---
st.sidebar.markdown("### Upload Files")
st.sidebar.caption("Upload one or more files — any mix of MF statements and stock tradebooks")

uploaded_files = st.sidebar.file_uploader(
    "Upload Statements / Tradebooks",
    type=["pdf", "csv", "xls", "xlsx"],
    accept_multiple_files=True,
    help="CAMS/KFin PDFs or Excel, broker tradebook CSVs (Zerodha, Groww, Upstox, Angel One, etc.)",
)

# Per-file settings
file_configs = []
if uploaded_files:
    st.sidebar.markdown("---")
    st.sidebar.markdown("### File Settings")

    for i, uf in enumerate(uploaded_files):
        with st.sidebar.expander(f"📄 {uf.name}", expanded=(len(uploaded_files) == 1)):
            parser_choice = st.selectbox(
                "Parser",
                PARSER_OPTIONS,
                index=0,
                key=f"parser_{i}",
                help="Auto-detect usually works. Override if needed.",
            )
            parser_key = PARSER_KEY_MAP[parser_choice]

            password = None
            ext = os.path.splitext(uf.name)[1].lower()
            if ext == ".pdf":
                password = st.text_input(
                    "PDF Password",
                    type="password",
                    key=f"pwd_{i}",
                    help="PAN + DOB (DDMMYYYY), e.g., ABCDE1234F01011990",
                )

            file_configs.append({
                "file": uf,
                "parser_key": parser_key,
                "password": password,
            })

st.sidebar.markdown("---")
st.sidebar.markdown("""
**Supported parsers:**
- **CAMS** — PDF or Excel from mycamsonline.com
- **KFin** — Excel from mfs.kfintech.com
- **Upstox** — Tradebook (stocks + MF combined)
- **Zerodha** — Tradebook CSV from Console
- **Groww** — Transaction history CSV
- **Angel One** — Trade book CSV
- **Generic** — Any CSV with date, symbol, buy/sell, qty, price
""")


# --- Parse each file ---
@st.cache_data(show_spinner=False)
def parse_single_file(file_bytes, file_name, parser_key, password=None):
    """Parse a single uploaded file using the unified parser."""
    import tempfile

    ext = os.path.splitext(file_name)[1].lower()
    suffix = ext if ext else ".csv"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    try:
        detected = auto_detect_parser(tmp_path) if parser_key == "auto" else parser_key
        df = parse_file(tmp_path, parser_key=parser_key, password=password)

        # Ensure asset_type column
        if not df.empty and "asset_type" not in df.columns:
            df["asset_type"] = "mutual_fund"

        return df, PARSERS.get(detected, detected)
    finally:
        os.unlink(tmp_path)


# --- Main Content ---
if file_configs:
    # Parse all files
    all_dfs = []
    parse_results = []
    parse_errors = []

    progress = st.sidebar.progress(0, text="Parsing files...")
    for i, cfg in enumerate(file_configs):
        try:
            file_bytes = cfg["file"].read()
            df, detected_label = parse_single_file(
                file_bytes, cfg["file"].name,
                cfg["parser_key"], cfg["password"],
            )
            if not df.empty:
                all_dfs.append(df)
                parse_results.append(f"✅ **{cfg['file'].name}** → {detected_label} ({len(df)} txns)")
            else:
                parse_errors.append(f"⚠️ **{cfg['file'].name}**: No transactions found")
        except Exception as e:
            parse_errors.append(f"❌ **{cfg['file'].name}**: {str(e)}")
        progress.progress((i + 1) / len(file_configs), text=f"Parsed {i+1}/{len(file_configs)}")

    progress.empty()

    # Show parse results
    for r in parse_results:
        st.sidebar.success(r)
    for err in parse_errors:
        st.sidebar.warning(err)

    if not all_dfs:
        st.error(
            "❌ Could not parse any transactions from the uploaded files.\n\n"
            "**Tips:**\n"
            "- Try selecting the correct parser instead of Auto-detect\n"
            "- For CAMS PDFs, verify the password (PAN+DOB)\n"
            "- Check that the file is a supported format"
        )
        st.stop()

    # Combine all DataFrames
    transactions_df = pd.concat(all_dfs, ignore_index=True)
    transactions_df["date"] = pd.to_datetime(transactions_df["date"])
    transactions_df = transactions_df.sort_values("date").reset_index(drop=True)

    # Run FIFO engine
    engine = process_transactions(transactions_df)

    # Summary
    n_txns = len(transactions_df)
    has_asset_type = "asset_type" in transactions_df.columns
    n_mf = len(transactions_df[transactions_df["asset_type"] == "mutual_fund"]) if has_asset_type else n_txns
    n_stock = len(transactions_df[transactions_df["asset_type"] == "stock"]) if has_asset_type else 0

    parts = []
    if n_mf > 0:
        n_funds = transactions_df[transactions_df["asset_type"] == "mutual_fund"]["fund_name"].nunique() if has_asset_type else transactions_df["fund_name"].nunique()
        parts.append(f"{n_funds} mutual funds")
    if n_stock > 0:
        n_stocks = transactions_df[transactions_df["asset_type"] == "stock"]["fund_name"].nunique()
        parts.append(f"{n_stocks} stocks")

    st.sidebar.markdown("---")
    st.sidebar.info(f"**Total:** {n_txns} transactions — {', '.join(parts)}")

    # --- Tab Navigation ---
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "🏠 Overview",
        "📋 Transactions",
        "📊 Tax Report",
        "🌾 Tax Harvesting",
        "⚖️ Avg Price Gap",
        "💡 Examples & Scenarios",
    ])

    with tab1:
        render_dashboard(engine, transactions_df)

    with tab2:
        render_transactions_view(transactions_df)

    with tab3:
        render_tax_report_view(engine)

    with tab4:
        render_harvest_view(transactions_df)

    with tab5:
        render_avg_price_view(engine, transactions_df)

    with tab6:
        render_examples_view()

else:
    # Landing page
    st.title("📊 TLH Analyzer")
    st.markdown("### Know Your Real Tax — Not What Your App Shows")

    st.markdown("""
    ---

    **What this tool does:**

    | Feature | Description |
    |---|---|
    | 📄 **Parse Statements** | CAMS, KFin, Upstox, Zerodha, Groww, Angel One — auto-detected |
    | 📊 **FIFO Tax Report** | Year-by-year LTCG + STCG using actual Indian tax rules |
    | 🌾 **Harvest Simulation** | See how much tax you could have saved |
    | ⚖️ **Avg Price Gap** | Your app lies — see the FIFO vs Average cost difference |

    ---

    **Upload multiple files at once:**
    - Combine stock tradebooks from different years / brokers
    - Mix mutual fund statements (CAMS + KFin) with stock tradebooks
    - Parser is auto-detected — or override per file

    ---

    | Parser | Format | Covers |
    |---|---|---|
    | **CAMS** | PDF, XLS | HDFC MF, SBI MF, Mirae, Axis, ICICI Pru, etc. |
    | **KFin** | XLS | SBI MF, UTI, Franklin, Kotak, Tata, PPFAS, etc. |
    | **Upstox** | XLSX | Stocks + Mutual Funds (combined tradebook) |
    | **Zerodha** | CSV | Stock tradebook from Console |
    | **Groww** | CSV | Stock transaction history |
    | **Angel One** | CSV | Stock trade book |
    | **Generic** | CSV | Any tradebook with date, symbol, buy/sell, qty, price |

    ---

    **Why does this matter?**

    Your broker app shows **average cost** for P&L.
    But Indian tax law uses **FIFO** — and the gap can mean
    a surprise tax bill of ₹10,000–₹50,000+ at ITR time.

    ---

    👈 **Upload your files in the sidebar to get started.**
    """)

    # Show examples tab even without data
    st.markdown("---")
    render_examples_view()
