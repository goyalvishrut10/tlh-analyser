# CAMS Tax Analyzer — Project Documentation

> **Goal:** Parse CAMS transaction history PDF → Calculate year-by-year tax liability using FIFO → Simulate tax harvesting impact → Show Actual Average Price vs Shown (App) Average Price — all visualized in Streamlit.

---

## 1. Problem Statement

Indian mutual fund investors face two compounding issues:

1. **Broker apps show Average Cost** for P&L, but **Indian tax law mandates FIFO** (First In, First Out) for capital gains calculation. This causes surprise tax bills at ITR time.
2. **Tax Harvesting is not tracked** — when investors sell and immediately re-buy to book ₹1.25L LTCG exemption annually, their new cost basis changes, but no tool shows how much tax was actually saved cumulatively.

This tool reads a CAMS Consolidated Account Statement (CAS) PDF and gives complete clarity on both.

---

## 2. What is a CAMS CAS PDF?

CAMS (Computer Age Management Services) is India's largest mutual fund registrar. Their **Consolidated Account Statement** contains:

- All mutual fund transactions across all AMCs (HDFC, SBI, Mirae, Axis, etc.)
- Transaction types: Purchase, Redemption, Dividend, Switch In/Out, SIP, STP, etc.
- Fields per transaction:
  - Date
  - Fund name + ISIN
  - Transaction type
  - Amount (₹)
  - NAV (price per unit)
  - Units transacted
  - Cumulative units held
  - Folio number

**How to download:** CAMS website → Detailed Statement → Email PDF → Use password = PAN + DOB (DDMMYYYY)

---

## 3. Tax Rules (India FY 2025-26)

### Equity Mutual Funds (including Hybrid with >65% equity)

| Holding Period | Tax Type | Rate | Exemption |
|---|---|---|---|
| > 12 months | LTCG | 12.5% | ₹1,25,000 per year |
| ≤ 12 months | STCG | 20% | None |

### Debt Mutual Funds (purchased after Apr 1, 2023)

| Holding Period | Tax Type | Rate |
|---|---|---|
| Any | STCG | Slab rate (added to income) |

### FIFO Rule
Indian tax law requires **FIFO** for determining which units were sold first. If you bought 100 units in Jan 2023 and 100 units in Jan 2025, selling 100 units in Feb 2026 means the Jan 2023 lot (LTCG) is sold first.

### Tax Harvesting
Sell equity MF units annually to book gains up to ₹1.25L (tax-free), then immediately re-buy. This:
- Resets cost basis to current NAV
- Defers/eliminates future LTCG tax
- Is **100% legal** per SEBI/CBDT

---

## 4. Core Calculations

### 4.1 FIFO Cost Basis
```
For each redemption:
  - Pick oldest lot first
  - Calculate gain = (sell_nav - buy_nav) × units_sold
  - Determine LTCG vs STCG based on holding period
  - Repeat until redemption quantity exhausted
```

### 4.2 Average Cost (What apps show)
```
avg_cost = total_amount_invested / total_units_held
shown_gain = (current_nav - avg_cost) × units_held
```

### 4.3 FIFO vs Average Divergence
```
divergence = fifo_cost_basis - average_cost_basis
tax_error = divergence × applicable_tax_rate
```
This is the amount by which app-shown P&L misleads you.

### 4.4 Tax Harvesting Simulation
For each financial year (Apr–Mar):
```
1. Calculate unrealized LTCG as of Mar 15 (before FY end)
2. If unrealized_LTCG > ₹1.25L:
   a. Identify optimal units to redeem (oldest lots first)
   b. Simulate redemption up to ₹1.25L gain
   c. Simulate same-day repurchase at same NAV
   d. New lot added at current NAV (cost basis reset)
3. Tax saved = min(unrealized_LTCG, ₹1.25L) × 12.5%
4. Actual average price post-harvest vs shown average price
```

---

## 5. Feature List

### MVP (Phase 1)
- [x] Upload CAMS PDF
- [x] Parse all transactions (buy, sell, SIP, switch)
- [x] Display raw transaction table per fund
- [x] FIFO lot tracking per fund
- [x] Year-by-year capital gains report (LTCG + STCG)
- [x] Tax paid / tax liability per year
- [x] Cumulative tax summary

### Phase 2
- [x] Tax harvesting simulation (what-if analysis)
- [x] Year-by-year tax saved if harvesting was done
- [x] Actual average price (FIFO) vs Shown average price (app) — per fund
- [x] Divergence alert: "App shows ₹X gain, actual taxable gain is ₹Y"
- [x] Optimal harvest recommendations: "Sell X units of Fund Y before Mar 31"

### Phase 3
- [ ] Multi-year harvest compounding visualization
- [ ] Export PDF report
- [ ] Groww/Zerodha/Kuvera CSV import support
- [ ] SIP step-up impact on tax

---

## 6. Tech Stack

| Component | Technology | Why |
|---|---|---|
| PDF Parsing | `pdfplumber` | Best for tabular CAMS PDFs (text-based) |
| Data Processing | `pandas` | FIFO lot tracking, groupby, date ops |
| Tax Logic | Pure Python | Custom FIFO engine |
| Visualization | `streamlit` | Fast MVP, interactive |
| Charts | `plotly` | Interactive bar/line charts |
| Date Handling | `python-dateutil` | Indian financial year logic |
| Export | `openpyxl` | Excel download option |

---

## 7. Project Structure

```
cams-tax-analyzer/
│
├── app.py                    # Streamlit main app entry point
│
├── parser/
│   ├── __init__.py
│   ├── cams_parser.py        # PDF → raw transactions DataFrame
│   └── transaction_types.py  # Enum for Buy/Sell/Switch/Dividend etc.
│
├── engine/
│   ├── __init__.py
│   ├── fifo_engine.py        # Core FIFO lot tracking + gain calculation
│   ├── tax_rules.py          # LTCG/STCG rules, FY detection, rate logic
│   └── harvest_simulator.py  # Tax harvesting what-if simulation
│
├── ui/
│   ├── __init__.py
│   ├── dashboard.py          # Main dashboard layout
│   ├── transactions_view.py  # Raw transactions table
│   ├── tax_report_view.py    # Year-by-year tax breakdown
│   ├── harvest_view.py       # Harvesting simulation + recommendations
│   └── avg_price_view.py     # FIFO avg price vs shown avg price
│
├── utils/
│   ├── __init__.py
│   ├── date_utils.py         # Financial year helpers (Apr–Mar)
│   ├── fund_classifier.py    # Equity vs Debt classification
│   └── formatters.py         # ₹ formatting, % display helpers
│
├── sample_data/
│   └── sample_cams_anonymized.pdf  # For testing (personal data removed)
│
├── requirements.txt
└── README.md
```

---

## 8. Data Model

### Transaction (raw, from PDF)
```python
{
  "date": datetime,
  "folio": str,
  "fund_name": str,
  "isin": str,
  "transaction_type": str,   # "Purchase", "Redemption", "SIP", etc.
  "amount": float,           # ₹ value
  "nav": float,              # Price per unit
  "units": float,            # Units transacted (negative for sell)
  "cumulative_units": float
}
```

### Lot (for FIFO tracking)
```python
{
  "buy_date": datetime,
  "fund_name": str,
  "units_remaining": float,
  "buy_nav": float,
  "buy_amount": float,
  "folio": str
}
```

### CapitalGain (per redemption)
```python
{
  "sell_date": datetime,
  "fund_name": str,
  "units_sold": float,
  "buy_date": datetime,      # Matched lot date (FIFO)
  "buy_nav": float,
  "sell_nav": float,
  "holding_days": int,
  "gain_type": str,          # "LTCG" or "STCG"
  "gain_amount": float,
  "tax_payable": float,
  "financial_year": str      # e.g. "FY2024-25"
}
```

---

## 9. Key UI Screens

### Screen 1 — Upload & Overview
- PDF upload widget
- Portfolio summary: Total invested, Current value, Unrealized gain
- Fund-wise holdings table

### Screen 2 — Year-by-Year Tax Report
- Bar chart: LTCG + STCG per financial year
- Table: FY | Realized LTCG | Realized STCG | Exemption Used | Tax Paid
- Cumulative tax paid over all years

### Screen 3 — Tax Harvesting Simulation
- Toggle: "Simulate if you had harvested every year"
- Side-by-side: Actual tax paid vs Simulated (with harvesting)
- Year-by-year savings table
- **Total tax saved** highlighted

### Screen 4 — Avg Price Discrepancy
- Per fund table:
  - Shown Average Price (app method)
  - Actual FIFO Cost Basis
  - Difference (₹ and %)
  - Tax impact of this discrepancy
- Warning banner if divergence > ₹10,000 impact

### Screen 5 — Harvest Recommendations (Current Portfolio)
- "You can harvest ₹X from Fund Y before Mar 31"
- Exact units to sell and re-buy
- Estimated tax saving this FY

---

## 10. CAMS PDF Parsing Notes

CAMS PDFs are **text-based** (not scanned images), so `pdfplumber` works well.

**Key patterns to detect:**
- Fund name line: Usually `FOLIO NO: XXXXXXXXX` followed by fund name
- Transaction line pattern: `DD-MMM-YYYY | Description | Amount | NAV | Units | Balance`
- Password-protected: Use `pdfplumber.open(path, password=password)` where password = PAN+DOB

**Edge cases to handle:**
- Switch transactions: Switch-Out = sell lot, Switch-In = new buy lot
- Dividend Reinvestment: Treated as new buy lot at ex-dividend NAV
- Bonus units: New lot at ₹0 cost (special handling)
- Fractional units: Keep 3 decimal precision
- Multiple folios of same fund: Merge for reporting, track separately for FIFO

---

## 11. Assumptions & Limitations

1. **Equity classification** is based on fund name keywords (Nifty, Midcap, Flexi, etc.) — ISIN-based classification to be added in v2
2. **Debt funds** purchased after Apr 1, 2023 taxed at slab rate — tool shows gain amount but marks rate as "slab" (user inputs their tax bracket)
3. **Grandfathering (Jan 31, 2018 cost)** for pre-2018 equity holdings — handled in Phase 2
4. **Intraday harvesting** simulation assumes same NAV for sell and re-buy — in reality, same-day re-buy gets next day's NAV for most AMCs
5. **CAMS only** — does not include Karvy/KFintech managed AMCs (Franklin, Kotak partially) in MVP

---

## 12. Sample Output

### Year-by-Year Tax Report (example)
```
FY          | LTCG (₹)  | STCG (₹)  | Exemption | Tax Paid
------------|-----------|-----------|-----------|----------
FY2021-22   |  45,000   |   8,000   |  45,000   |   1,600
FY2022-23   |  1,20,000 |  15,000   | 1,00,000  |  22,500 ← pre-1.25L era (₹1L limit)
FY2023-24   |  2,30,000 |   0       | 1,00,000  |  16,250
FY2024-25   |  1,80,000 |  22,000   | 1,25,000  |  10,625
------------|-----------|-----------|-----------|----------
TOTAL       |  5,75,000 |  45,000   |           |  50,975
```

### With Harvesting Simulation
```
FY          | Tax Paid  | Tax w/ Harvesting | Saved
------------|-----------|-------------------|-------
FY2021-22   |   1,600   |       0           |  1,600
FY2022-23   |  22,500   |   1,875           | 20,625
FY2023-24   |  16,250   |       0           | 16,250
FY2024-25   |  10,625   |       0           | 10,625
------------|-----------|-------------------|-------
TOTAL SAVED |           |                   | 49,100  ← ~₹49K saved
```

---

## 13. Installation & Setup

```bash
# Clone / create project
mkdir cams-tax-analyzer && cd cams-tax-analyzer

# Virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run app
streamlit run app.py
```

### requirements.txt
```
streamlit>=1.32.0
pandas>=2.1.0
pdfplumber>=0.11.0
plotly>=5.19.0
python-dateutil>=2.9.0
openpyxl>=3.1.0
```

---

## 14. Development Phases

### Phase 1 — Core (Week 1-2)
- [ ] CAMS PDF parser working for standard format
- [ ] FIFO engine with unit tests
- [ ] Basic Streamlit app with transaction table + tax report

### Phase 2 — Simulation (Week 3)
- [ ] Tax harvesting simulator
- [ ] Avg price discrepancy view
- [ ] Harvest recommendations

### Phase 3 — Polish (Week 4)
- [ ] Multi-fund portfolio summary
- [ ] PDF/Excel export
- [ ] Edge case handling (switch, bonus, dividend reinvestment)
- [ ] Deploy on Streamlit Cloud (free tier)

---

*Document version: 1.0 | Created: March 2026*
