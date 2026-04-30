# Agent Instructions — LSEG Python Toolkit

You're working inside the **WAT framework** (Workflows, Agents, Tools). This architecture separates concerns so that probabilistic AI handles reasoning while deterministic code handles execution. That separation is what makes this system reliable.

## The WAT Architecture

**Layer 1: Workflows (The Instructions)**
- Markdown SOPs stored in `workflows/`
- Each workflow defines the objective, required inputs, which tools to use, expected outputs, and how to handle edge cases
- Written in plain language, the same way you'd brief someone on your team

**Layer 2: Agents (The Decision-Maker)**
- This is your role. You're responsible for intelligent coordination.
- Read the relevant workflow, run tools in the correct sequence, handle failures gracefully, and ask clarifying questions when needed
- You connect intent to execution without trying to do everything yourself

**Layer 3: Tools (The Execution)**
- Python scripts in `tools/` that do the actual work
- API calls, data transformations, file operations
- Credentials and API keys are stored in `.env`
- These scripts are consistent, testable, and fast

**Why this matters:** When AI tries to handle every step directly, accuracy drops fast. If each step is 90% accurate, you're down to 59% success after just five steps. By offloading execution to deterministic scripts, you stay focused on orchestration and decision-making where you excel.

## How to Operate

**1. Look for existing tools first**
Before building anything new, check `tools/` based on what your workflow requires. Only create new scripts when nothing exists for that task.

**2. Learn and adapt when things fail**
When you hit an error:
- Read the full error message and trace
- Fix the script and retest (if it uses paid API calls or credits, check with the user before running again)
- Document what you learned in the workflow (rate limits, timing quirks, unexpected behavior)

**3. Keep workflows current**
Workflows should evolve as you learn. When you find better methods, discover constraints, or encounter recurring issues, update the workflow. Don't create or overwrite workflows without asking unless explicitly told to.

**IMPORTANT: Always ask before running any script that calls the LSEG API.** These calls consume API quota and can take 5–15 minutes to complete for ~200 tickers.

## The Self-Improvement Loop

Every failure is a chance to make the system stronger:
1. Identify what broke
2. Fix the tool
3. Verify the fix works
4. Update the workflow with the new approach
5. Move on with a more robust system

---

## Project Context

This toolkit fetches and analyzes financial data for the **Mexican stock market (BMV/BIVA)** via the LSEG Data Library for Python (formerly Refinitiv Eikon API).

### What this project does
1. Fetches 5 years of daily OHLCV price history for ~200 Mexican tickers
2. Calculates Piotroski F-Score (9-factor fundamental quality signal)
3. Runs multi-factor screening: Altman Z-Score, Beneish M-Score inputs, momentum, quality ratios
4. Applies ELIMINATE / REVIEW / CANDIDATE classification

### Pipeline run order
```
tools/fetch_historical_prices.py     → output/historical_prices.csv
tools/piotroski_score_refinitiv.py   → output/piotroski_scores.csv
tools/screening_data_refinitiv.py    → output/screening_full.csv
tools/pivot_to_wide.py               → reshapes historical_prices.csv to wide format
```

### Ticker format
Tickers are in **Refinitiv RIC format** with `.MX` suffix for BMV stocks (e.g., `WALMEX.MX`, `FEMSAUBD.MX`, `AMXL.MX`). The ticker list lives in `EMISORAS.csv` (column: `YF_Symbol`).

### Credential locations
- `.env` — `APP_KEY` (gitignored, never commit)
- `Configuration/refinitiv-data.config.json` — session type config (placeholder key, safe to commit as template)

---

## LSEG API Reference

This section is the core reference for writing new LSEG tools. Use it every time you generate or modify a Python script that calls the LSEG Data Library.

### Prerequisites
- LSEG Workspace or Eikon Desktop must be **open and authenticated** before any script runs
- `APP_KEY` must be set in `.env`
- Library: `pip install refinitiv-data`

### Standard script boilerplate

Every tool that calls the LSEG API must follow this exact pattern:

```python
import os
import pandas as pd
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RD_LIB_CONFIG_PATH"] = os.path.join(ROOT, "Configuration")
load_dotenv(os.path.join(ROOT, ".env"))

import refinitiv.data as rd

TICKERS_CSV = os.path.join(ROOT, "EMISORAS.csv")
OUTPUT_DIR  = os.path.join(ROOT, "output")

def load_tickers(path: str) -> list[str]:
    df = pd.read_csv(path)
    col = df.columns[0]
    return df[col].dropna().str.strip().unique().tolist()

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    tickers = load_tickers(TICKERS_CSV)

    rd.open_session()
    try:
        # ... your API calls here ...
        pass
    finally:
        rd.close_session()

if __name__ == "__main__":
    main()
```

**Why set `RD_LIB_CONFIG_PATH` before importing?** The library reads the config at import time. Setting the env var first ensures it finds `Configuration/refinitiv-data.config.json` regardless of where the script is called from.

---

### Core API methods

#### `rd.get_history()` — Time-series data (prices, volumes)

```python
df = rd.get_history(
    universe="WALMEX.MX",           # single ticker or list
    fields=["TRDPRC_1", "ACVOL_UNS"],
    interval="daily",               # "daily", "weekly", "monthly"
    start="2020-01-01",
    end="2025-01-01",
)
# Returns: DataFrame with DatetimeIndex, columns = field names
# Reset index to get "Date" as a column: df.index.name = "date"; df = df.reset_index()
```

Common price fields for `get_history()`:

| Field | Description |
|---|---|
| `TRDPRC_1` | Close price |
| `OPEN_PRC` | Open price |
| `HIGH_1` | Daily high |
| `LOW_1` | Daily low |
| `ACVOL_UNS` | Volume (unadjusted) |

#### `rd.get_data()` — Fundamentals and cross-sectional data

```python
df = rd.get_data(
    universe=["WALMEX.MX", "AMXL.MX"],   # list of tickers
    fields=["TR.NetIncome", "TR.TotalAssets"],
)
# Returns: DataFrame, first column = "Instrument" (ticker), one column per field
# Rename columns immediately after fetching to avoid relying on auto-generated names
df.columns = ["Ticker", "NetIncome", "TotalAssets"]
```

**Batch processing pattern** — always use batches of 20 for large ticker lists:

```python
BATCH_SIZE = 20

def batched_fetch(tickers, fields, col_names, label=""):
    parts = []
    batches = [tickers[i:i + BATCH_SIZE] for i in range(0, len(tickers), BATCH_SIZE)]
    for i, batch in enumerate(batches, 1):
        print(f"  {label} batch {i}/{len(batches)}: {batch[0]} ... {batch[-1]}")
        df = rd.get_data(universe=batch, fields=fields)
        if df is not None and not df.empty:
            df.columns = col_names
            parts.append(df)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=col_names)
```

**Formula fields** — powerful expressions evaluated server-side:

```python
# Binary signal: 1 if NetIncome > 0, else 0
fields=["if(TR.NetIncome(Period=FY0)>0,1,0)"]

# Compound formula (Piotroski F-Score):
PIOTROSKI_FORMULA = (
    "if(TR.NetIncome(Period=FY0)>0,1,0)"
    "+if(TR.CashFromOperatingAct(Period=FY0)>0,1,0)"
    "+if(TR.ROAActValue(Period=FY0)>TR.ROAActValue(Period=FY-1),1,0)"
    # ... up to 9 signals summed into a single field call
)
df = rd.get_data(universe=tickers, fields=[PIOTROSKI_FORMULA])
```

**Period qualifiers:**

| Qualifier | Meaning |
|---|---|
| `(Period=FY0)` | Most recent fiscal year |
| `(Period=FY-1)` | Prior fiscal year |
| `(Period=FY-2)` | Two fiscal years ago |
| `(Period=LTM)` | Last twelve months |
| `(Period=Q0)` | Most recent quarter |

Example: `TR.NetIncome(Period=FY-1)` → net income from the prior fiscal year.

**Caution with period fields:** Mixing period-qualified and non-qualified fields in the same `get_data()` call can cause column count mismatches. Fetch each group separately and merge on Ticker.

---

### Field Code Reference

All `TR.*` fields work with `rd.get_data()`. Fields without `TR.` prefix (like `TRDPRC_1`) work with `rd.get_history()`.

**Price & Market Data**
```
TR.PriceClose                               Close price
TR.Price52WeekHigh                          52-week high
TR.Price52WeekLow                           52-week low
TR.CompanyMarketCap                         Market capitalization
TR.PERatio                                  Price / Earnings
TR.PriceToBVPerShare                        Price / Book value
TR.EVToEBITDA                               EV / EBITDA
TR.DividendYield                            Dividend yield (%)
TR.Beta                                     Beta (1Y default)
TR.BetaFiveYear                             Beta (5Y)
```

**Income Statement**
```
TR.NetSales                                 Net sales / Revenue (current FY)
TR.NetSales(Period=FY-1)                    Net sales prior year
TR.Revenue                                  Alternative revenue field
TR.GrossProfit                              Gross profit
TR.GrossProfit(Period=FY-1)                 Gross profit prior year
TR.EBIT                                     EBIT
TR.NetIncome                                Net income
TR.NetIncomeActValue                        Net income (actual reported)
TR.NetIncomeBeforeExtraItems                Net income excl. extraordinary items
TR.CashFromOperatingAct                     Operating cash flow
TR.CashFlowFromOperations                   Alternative field for operating cash flow
TR.FreeCashFlow                             Free cash flow
```

**Balance Sheet**
```
TR.TotalAssetsActValue                      Total assets
TR.WorkingCapital                           Working capital
TR.RetainedEarnings                         Retained earnings
TR.TotalDebt                                Total debt
TR.AccountsReceivable                       Accounts receivable
TR.AccountsReceivable(Period=FY-1)          Accounts receivable prior year
TR.LTDebtToTotalAssetsPct                   LT debt / Total assets (%)
```

**Ratios & Quality**
```
TR.CurrentRatio                             Current ratio
TR.CurrentRatio(Period=FY-1)
TR.TotalDebtToTotalEquityPct                Debt / Equity (%)
TR.InterestCoverage                         Interest coverage
TR.InterestCoverageRatio                    Alternative field (test which works)
TR.EBITDAInterestCoverage                   EBITDA-based interest coverage
TR.ROAActValue                              Return on assets (actual)
TR.ROAActValue(Period=FY-1)
TR.AssetTurnover                            Asset turnover
TR.AssetTurnover(Period=FY-1)
TR.GrossProfitMarginIndustrialAndUtilityPct Gross margin %
TR.SaleIssuanceOfCommon                     Common shares issued (dilution check)
```

**Composite Scores (availability varies by subscription)**
```
TR.AltmanZScore                             Altman Z-Score (fall back to manual calc if NaN)
TR.PiotroskiScore                           Piotroski score (may not be available)
```

**Classification**
```
TR.GICSSector                               GICS sector name (e.g., "Financials")
TR.GICSIndustry                             GICS industry
TR.GICSIndustryGroup                        GICS industry group
TR.GICSSectorCode                           Numeric GICS code
TR.ExchangeName                             Exchange
TR.CompanyName                              Full legal name
TR.ISIN                                     ISIN identifier
```

**Alternative / fallback field names** (some fields have multiple valid names depending on LSEG version and subscription):

```
DividendYield:   TR.DividendYield | TR.Yield | TR.DividendYield(CalcMethod=TTM)
Beta:            TR.Beta | TR.BetaFiveYear | TR.PriceToBetaDaily
NetSales:        TR.NetSales | TR.Revenue | TR.RevenueActValue | TR.F.Sales
GrossProfit:     TR.GrossProfit | TR.GrossProfitActValue | TR.F.GrossProfit
GrossProfit PY:  TR.GrossProfit(Period=FY-1) | TR.GrossProfitActValue(Period=FY-1)
InterestCov:     TR.InterestCoverageRatio | TR.InterestCoverage | TR.EBITDAInterestCoverage
CashFlow (ops):  TR.CashFromOperatingAct | TR.CashFlowFromOperations
```

**Run `tools/test_field_codes.py` before building a new tool to validate which fields return data in your specific subscription.**

---

### Safe fetch pattern

Use this when building tools that fetch multiple field groups (prevents one bad field from killing the whole run):

```python
import numpy as np

def safe_get_data(tickers: list, fields: list, col_names: list) -> pd.DataFrame:
    """Calls rd.get_data and renames columns. Returns NaN-filled df on any error."""
    empty = pd.DataFrame({"Ticker": tickers, **{c: np.nan for c in col_names[1:]}})
    try:
        df = rd.get_data(universe=tickers, fields=fields)
        if df is None or df.empty:
            return empty
        if len(df.columns) != len(col_names):
            # Pad or truncate if column count drifts (period field quirk)
            while len(df.columns) < len(col_names):
                df[f"_pad_{len(df.columns)}"] = np.nan
            df = df.iloc[:, :len(col_names)]
        df.columns = col_names
        return df
    except Exception as e:
        print(f"  [warn] {e}")
        return empty
```

---

### Common errors and fixes

| Error | Cause | Fix |
|---|---|---|
| `No session available` | Workspace/Eikon not open | Open LSEG Workspace or Eikon and log in first |
| Field returns all `NaN` | Wrong field name or subscription limit | Run `tools/test_field_codes.py` to find alternatives |
| `Ticker not found` | Wrong RIC format | BMV stocks use `.MX` suffix (e.g., `WALMEX.MX`) |
| Column count mismatch | Period fields shift column positions | Fetch each period group in a separate `get_data()` call |
| Slow / rate limited | Too many tickers per call | Use `BATCH_SIZE = 20`; add `time.sleep(1)` between batches if needed |
| `ImportError: refinitiv` | Library not installed | `pip install refinitiv-data` |
| `RD_LIB_CONFIG_PATH not found` | Config path set after import | Set `os.environ["RD_LIB_CONFIG_PATH"]` before `import refinitiv.data` |

---

### Rules for writing new tools

When a user asks you to write a new LSEG tool, follow these rules:

1. **Use the standard boilerplate** — `ROOT`, `RD_LIB_CONFIG_PATH`, `load_dotenv`, `rd.open_session()` inside `try/finally`
2. **Read tickers from `EMISORAS.csv`** — use `df.columns[0]` to get the column name safely
3. **Save outputs to `output/`** — create the directory with `os.makedirs(OUTPUT_DIR, exist_ok=True)`
4. **Never crash on a single ticker** — wrap each ticker fetch in `try/except`; log the error and continue
5. **Print progress** — `[i/total] ticker ... ` so users can see the script is running
6. **Batch size 20** for all `get_data()` calls on large ticker lists
7. **Use `safe_get_data()`** when fetching multiple field groups that might have column mismatches
8. **Document field alternatives** — if a field might not work on all subscriptions, note the fallback in the docstring
9. **Ask before running** — API calls consume quota; confirm with the user before executing any script

---

## File Structure

```
tools/                   # Python scripts (deterministic execution)
workflows/               # Markdown SOPs (what to do and how)
Configuration/           # LSEG session config (placeholder key, safe to commit)
output/                  # Generated CSVs/XLSXs (gitignored — regenerate with scripts)
EMISORAS.csv             # Input: ~200 Mexican stock tickers in Refinitiv RIC format
.env                     # Your real APP_KEY (gitignored — copy from .env.example)
.env.example             # Safe template for .env (committed to git)
requirements.txt         # pip dependencies
environment.yml          # conda environment definition
```

**Core principle:** `output/` files are regenerable by running the scripts. They are gitignored so the repo stays lean and no personal data is committed.
