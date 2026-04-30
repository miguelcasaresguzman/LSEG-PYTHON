# LSEG Python Toolkit — Mexican Stock Market (BMV/BIVA)

A collection of Python tools for fetching and analyzing financial data for Mexican stocks via the **LSEG Data Library for Python** (formerly Refinitiv Eikon API).

This project is built to work with **Claude Code**. The `CLAUDE.md` file contains a detailed LSEG API reference — field codes, session patterns, batch processing, and error handling — so Claude can write new tools for any financial task you describe, accurately, on the first try.

---

## Tools included

| Script | Description |
|---|---|
| `tools/fetch_historical_prices.py` | Downloads 5 years of daily OHLCV data for all tickers in `EMISORAS.csv` |
| `tools/piotroski_score_refinitiv.py` | Calculates Piotroski F-Score (9-factor fundamental quality, 0–9) |
| `tools/screening_data_refinitiv.py` | Multi-factor screen: Altman Z-Score, Beneish M-Score inputs, momentum, quality ratios |
| `tools/pivot_to_wide.py` | Reshapes long-format price output into a wide matrix (Date × Ticker) |
| `tools/test_field_codes.py` | Diagnostic: tests which Refinitiv field codes return data in your subscription |

---

## Generate new tools with Claude Code

Open the project with Claude Code and describe what you want in plain language:

```
"Write a tool that fetches P/E ratio and EV/EBITDA for all tickers in EMISORAS.csv"
"Create a script that calculates rolling 60-day volatility from historical prices"
"Build a screener for dividend yield > 3% and debt/equity < 1"
"Add a tool that fetches quarterly earnings surprises for the last 4 quarters"
```

Claude reads `CLAUDE.md` at the start of every session and already knows:
- The correct field codes for each metric
- The session open/close pattern (`rd.open_session()` / `rd.close_session()`)
- How to do batch processing for large ticker lists
- How to handle fields that return NaN on certain subscription tiers
- The standard boilerplate every script in this project uses

---

## Prerequisites

### 1. LSEG Workspace or Eikon Desktop

You need **LSEG Workspace** or **Eikon Desktop** installed, open, and authenticated on your machine. The Python library connects to it locally — no direct API URL is needed.

Download: [LSEG Workspace](https://www.lseg.com/en/data-analytics/financial-data/workspace)

### 2. App Key

1. Open Eikon or LSEG Workspace
2. Search for **App Studio** in the search bar
3. Go to **My Apps** → select or create an application
4. Copy the **App Key**

### 3. Python 3.9 or higher

---

## Installation

### Option A: pip + virtual environment (recommended)

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
cd YOUR_REPO_NAME

# Create and activate a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Option B: conda

```bash
conda env create -f environment.yml
conda activate lseg-bmv
```

---

## Configuration

### Step 1: Create your `.env` file

```bash
cp .env.example .env
```

Open `.env` and replace `YOUR_APP_KEY_GOES_HERE` with your real App Key:

```bash
APP_KEY=abc123yourrealkey...
```

### Step 2: Verify the config file

`Configuration/refinitiv-data.config.json` is pre-configured for Desktop sessions (Workspace/Eikon). No changes needed unless you use a Platform or deployed session type.

---

## Usage

### Recommended run order

```bash
# 1. Fetch 5 years of daily OHLCV data
python tools/fetch_historical_prices.py

# 2. Calculate Piotroski F-Score for all tickers
python tools/piotroski_score_refinitiv.py

# 3. Run the full multi-factor screen
python tools/screening_data_refinitiv.py

# 4. (Optional) Reshape prices to wide format
python tools/pivot_to_wide.py
```

Each script creates its output in the `output/` directory.

### Before running the screening tool

Run the field code diagnostic first to confirm which fields return data in your environment:

```bash
python tools/test_field_codes.py
```

This is important because some fields (`InterestCoverage`, `Beta`, `DividendYield`) have alternative names depending on your LSEG subscription tier.

---

## Tickers — `EMISORAS.csv`

The file contains ~200 Mexican stock tickers in **Refinitiv RIC format** (`.MX` suffix for BMV stocks):

```
YF_Symbol
WALMEX.MX
FEMSAUBD.MX
AMXL.MX
BIMBOA.MX
...
```

To use your own ticker universe, replace the contents of `EMISORAS.csv`. Keep the `YF_Symbol` column header (or update the scripts to match your column name).

RIC format for Mexican stocks: `TICKER.MX` (e.g., `GFINBURO.MX`, `LIVEPOLC-1.MX`). Use Eikon's instrument search to find the correct RIC for any stock.

---

## Output format

All outputs land in `output/` (gitignored — generate them locally by running the scripts).

### `historical_prices.csv` — long format

| ticker | date | close | open | high | low | volume |
|---|---|---|---|---|---|---|
| WALMEX.MX | 2024-01-02 | 61.50 | 61.00 | 62.10 | 60.80 | 1234567 |
| AMXL.MX | 2024-01-02 | 15.20 | 15.10 | 15.35 | 15.05 | 8765432 |

### `piotroski_scores.csv`

| Ticker | Piotroski F-Score |
|---|---|
| WALMEX.MX | 7 |
| AMXL.MX | 5 |

### `screening_full.csv` — 36 columns

One row per ticker. Key columns: `Piotroski F-Score`, `AltmanZScore`, `DSRI`, `GMI`, `Accruals_Ratio`, `Return_12M`, `Return_6M`, `GICSSector`, `SCREENING_FLAG`.

---

## Screening logic

| Flag | Conditions |
|---|---|
| **ELIMINATE** | Piotroski ≤ 2, or Altman Z < 1.81, or Accruals ratio > 0.10, or 12M return < −20% |
| **REVIEW** | Altman Z between 1.81–2.99, or Accruals 0.05–0.10, or DSRI > 1.2, or GMI > 1.2 |
| **CANDIDATE** | Does not trigger any ELIMINATE or REVIEW condition |

Altman Z-Score is skipped for financial sector stocks (banks, insurance, diversified financials) where the formula does not apply.

---

## Troubleshooting

### "No session available" error
Make sure **LSEG Workspace** or **Eikon** is open and you are logged in before running any script. The library connects to the desktop app locally.

### Field returns all NaN
Different subscription tiers have access to different fields. Run `tools/test_field_codes.py` to find the alternative field name that works in your environment.

### Ticker not found
Verify the RIC format. BMV stocks use the `.MX` suffix (e.g., `GCARSOA1.MX`). Use Eikon's instrument search to find the correct RIC for any security.

### Column count mismatch warning in screening tool
This is expected behavior when a period-qualified field (e.g., `TR.NetSales(Period=FY-1)`) shifts the column layout. The `safe_get_data()` helper handles this automatically by padding with NaN.

---

## References

- [LSEG Data Library for Python — Developer Portal](https://developers.lseg.com/en/api-catalog/refinitiv-data-platform/lseg-data-library-for-python)
- [LSEG API Samples on GitHub](https://github.com/LSEG-API-Samples/)
- [Data Library Installation Guide](https://github.com/LSEG-API-Samples/Example.DataLibrary.Python.InstallationGuide)
- [App Key Registration](https://developers.lseg.com/)
- [Piotroski F-Score — original paper (SSRN)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=141228)
- [Altman Z-Score](https://en.wikipedia.org/wiki/Altman_Z-score)
- [Beneish M-Score](https://en.wikipedia.org/wiki/Beneish_M-score)

---

## License

Apache License 2.0 — see [LICENSE](LICENSE)

Copyright 2025 Miguel Casares
