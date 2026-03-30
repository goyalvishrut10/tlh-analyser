"""
CAMS Tax Analyzer — Streamlit App

Parse CAMS CAS PDFs, calculate FIFO-based capital gains,
simulate tax harvesting, and reveal avg price discrepancies.
"""

import streamlit as st
import pandas as pd
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parser.cams_parser import parse_cams_pdf
from parser.excel_parser import parse_cams_excel
from engine.fifo_engine import process_transactions
from ui.dashboard import render_dashboard
from ui.transactions_view import render_transactions_view
from ui.tax_report_view import render_tax_report_view
from ui.harvest_view import render_harvest_view
from ui.avg_price_view import render_avg_price_view

# --- Page Config ---
st.set_page_config(
    page_title="CAMS Tax Analyzer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Sidebar ---
st.sidebar.title("📊 CAMS Tax Analyzer")
st.sidebar.markdown("---")

# File Upload (PDF or Excel)
uploaded_file = st.sidebar.file_uploader(
    "Upload CAMS Statement",
    type=["pdf", "xls", "xlsx"],
    help="Upload CAMS PDF or Excel file from mycamsonline.com",
)

# Show password field only for PDFs
password = None
if uploaded_file and uploaded_file.name.lower().endswith(".pdf"):
    password = st.sidebar.text_input(
        "PDF Password",
        type="password",
        help="Usually PAN + DOB (DDMMYYYY), e.g., ABCDE1234F01011990",
    )

st.sidebar.markdown("---")
st.sidebar.markdown("""
**How to get your CAMS data:**
1. Go to [mycamsonline.com](https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement)
2. Select "Detailed" statement
3. Choose **PDF** or **Excel** format
4. Download from email
5. PDF password = PAN + DOB (DDMMYYYY)
""")


# --- Process PDF ---
@st.cache_data(show_spinner="Parsing CAMS file...")
def load_and_process(file_bytes, file_name, pwd):
    """Parse PDF or Excel and return transactions DataFrame."""
    import tempfile

    ext = os.path.splitext(file_name)[1].lower()
    suffix = ext if ext else ".pdf"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    try:
        if suffix == ".pdf":
            df = parse_cams_pdf(tmp_path, password=pwd if pwd else None)
        elif suffix in (".xls", ".xlsx"):
            df = parse_cams_excel(tmp_path)
        else:
            df = pd.DataFrame()
        return df
    finally:
        os.unlink(tmp_path)


# --- Main Content ---
if uploaded_file is not None:
    file_bytes = uploaded_file.read()
    transactions_df = load_and_process(file_bytes, uploaded_file.name, password)

    if transactions_df.empty:
        file_ext = os.path.splitext(uploaded_file.name)[1].lower()
        if file_ext == ".pdf":
            st.error(
                "❌ Could not parse any transactions from the PDF.\n\n"
                "**Possible issues:**\n"
                "- Wrong password (try PAN+DOB format: ABCDE1234F01011990)\n"
                "- This may be a KFintech PDF (not CAMS)\n"
                "- The PDF format may be unsupported\n\n"
                "Try downloading a fresh 'Detailed' statement from mycamsonline.com"
            )
        else:
            st.error(
                "❌ Could not parse any transactions from the Excel file.\n\n"
                "**Possible issues:**\n"
                "- The file format may not match CAMS export format\n"
                "- Expected columns: SCHEME_NAME, FOLIO_NUMBER, TRADE_DATE, "
                "TRANSACTION_TYPE, AMOUNT, UNITS, PRICE\n\n"
                "Try downloading a fresh statement from mycamsonline.com"
            )
        st.stop()

    # Run FIFO engine
    engine = process_transactions(transactions_df)

    # Show success
    n_txns = len(transactions_df)
    n_funds = transactions_df["fund_name"].nunique()
    st.sidebar.success(f"✅ Parsed {n_txns} transactions across {n_funds} funds")

    # --- Tab Navigation ---
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🏠 Overview",
        "📋 Transactions",
        "📊 Tax Report",
        "🌾 Tax Harvesting",
        "⚖️ Avg Price Gap",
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

else:
    # Landing page
    st.title("📊 CAMS Tax Analyzer")
    st.markdown("### Know Your Real Tax — Not What Your App Shows")

    st.markdown("""
    ---

    **What this tool does:**

    | Feature | Description |
    |---|---|
    | 📄 **Parse CAMS PDF/Excel** | Upload your Consolidated Account Statement (PDF or XLS/XLSX) |
    | 📊 **FIFO Tax Report** | Year-by-year LTCG + STCG using actual tax rules |
    | 🌾 **Harvest Simulation** | See how much tax you could have saved |
    | ⚖️ **Avg Price Gap** | Your app lies — see the FIFO vs Average cost difference |

    ---

    **Why does this matter?**

    Your broker app (Groww, Zerodha, Kuvera) shows **average cost** for P&L.
    But Indian tax law uses **FIFO** — and the gap can mean a surprise tax bill
    of ₹10,000–₹50,000+ at ITR time.

    This tool parses your actual CAMS data and gives you the truth.

    ---

    👈 **Upload your CAMS PDF or Excel file in the sidebar to get started.**
    """)
