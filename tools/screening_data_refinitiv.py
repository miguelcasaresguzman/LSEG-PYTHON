"""
Enriches piotroski_scores.csv with Altman Z-Score components, Beneish M-Score
approximation inputs, momentum metrics, quality ratios, and sector flags.
Applies ELIMINATE / REVIEW / CANDIDATE screening logic.

Screening thresholds:
  ELIMINATE: Piotroski <= 2, Altman Z < 1.81, Accruals > 0.10, 12M return < -20%
  REVIEW:    Altman Z 1.81-2.99, Accruals 0.05-0.10, DSRI > 1.2, GMI > 1.2
  CANDIDATE: everything else

Field availability note:
  Some TR.* fields (InterestCoverage, Beta, DividendYield, GrossProfit) may return
  all NaN depending on your LSEG subscription tier or library version.
  Run tools/test_field_codes.py first to validate which fields work in your environment.
  The safe_get_data() helper pads missing columns with NaN so the script completes
  even when fields are unavailable — check output/screening_full.csv for null counts.

Prerequisites:
  output/piotroski_scores.csv  (run tools/piotroski_score_refinitiv.py first)
  output/historical_prices.csv (run tools/fetch_historical_prices.py first)

Output: output/screening_full.csv
"""

import os
import warnings
import datetime
import pandas as pd
import numpy as np
from dotenv import load_dotenv

warnings.filterwarnings("ignore", category=FutureWarning)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RD_LIB_CONFIG_PATH"] = os.path.join(ROOT, "Configuration")
load_dotenv(os.path.join(ROOT, ".env"))

import refinitiv.data as rd

# ── Paths ──────────────────────────────────────────────────────────────────────
INPUT_PIOTROSKI  = os.path.join(ROOT, "output", "piotroski_scores.csv")
INPUT_PRICES     = os.path.join(ROOT, "output", "historical_prices.csv")
OUTPUT_FILE      = os.path.join(ROOT, "output", "screening_full.csv")

BATCH_SIZE = 20

# ── Financial sectors excluded from standard Z-Score ──────────────────────────
FINANCIAL_SECTORS = {"Financials", "Banks", "Insurance", "Diversified Financials",
                     "40", "4010", "4020", "4030"}  # GICS codes and names

# ── Field groups ───────────────────────────────────────────────────────────────
# G1: Altman Z-Score components (TR.NetSales isolated in G1b to avoid column shift)
FIELDS_G1 = [
    "TR.WorkingCapital",
    "TR.TotalAssetsActValue",
    "TR.RetainedEarnings",
    "TR.EBIT",
    "TR.CompanyMarketCap",
    "TR.TotalDebt",
    "TR.AltmanZScore",
]
COLS_G1 = ["Ticker", "WorkingCapital", "TotalAssets", "RetainedEarnings",
           "EBIT", "MarketCap", "TotalDebt", "AltmanZScore_RD"]

# G1b: NetSales fetched separately to avoid positional misalignment with G1
FIELDS_G1B = ["TR.NetSales"]
COLS_G1B   = ["Ticker", "NetSales"]

# G2: Accruals / Beneish cash-flow inputs (GrossProfit isolated in G2b)
FIELDS_G2 = [
    "TR.NetIncomeActValue",
    "TR.CashFlowFromOperations",
    "TR.AccountsReceivable",
    "TR.AccountsReceivable(Period=FY-1)",
    "TR.NetSales(Period=FY-1)",
]
COLS_G2 = ["Ticker", "NetIncome", "OperatingCashFlow",
           "AccountsReceivable", "AccountsReceivable_PY", "NetSales_PY"]

# G2b: GrossProfit fetched separately to avoid column shift from period fields in G2
FIELDS_G2B = [
    "TR.GrossProfit",
    "TR.GrossProfit(Period=FY-1)",
]
COLS_G2B = ["Ticker", "GrossProfit", "GrossProfit_PY"]

FIELDS_G4 = [
    "TR.FreeCashFlow",
    "TR.TotalDebtToTotalEquityPct",
    "TR.CurrentRatio",
    "TR.InterestCoverage",
    "TR.DividendYield",
    "TR.BetaFiveYear",
]
COLS_G4 = ["Ticker", "FreeCashFlow", "DebtToEquity",
           "CurrentRatio", "InterestCoverage", "DividendYield", "Beta"]

FIELDS_G5 = ["TR.GICSSector"]
COLS_G5   = ["Ticker", "GICSSector"]

FIELDS_G3_PRICE = [
    "TR.PriceClose",
    "TR.Price52WeekHigh",
    "TR.Price52WeekLow",
]
COLS_G3_PRICE = ["Ticker", "PriceClose", "Price52WeekHigh", "Price52WeekLow"]


# ── Helpers ────────────────────────────────────────────────────────────────────
def safe_get_data(tickers: list[str], fields: list[str], col_names: list[str]) -> pd.DataFrame:
    """Calls rd.get_data and renames columns. Returns empty-valued df on error."""
    empty = pd.DataFrame({"Ticker": tickers, **{c: np.nan for c in col_names[1:]}})
    try:
        df = rd.get_data(universe=tickers, fields=fields)
        if df is None or df.empty:
            return empty
        if len(df.columns) != len(col_names):
            print(f"    [col-mismatch] expected {len(col_names)}, got {len(df.columns)}: {df.columns.tolist()}")
            while len(df.columns) < len(col_names):
                df[f"_extra_{len(df.columns)}"] = np.nan
            df = df.iloc[:, :len(col_names)]
        df.columns = col_names
        return df
    except Exception as e:
        print(f"    [warn] {e}")
        return empty


def batched_fetch(tickers: list[str], fields: list[str], col_names: list[str],
                  label: str) -> pd.DataFrame:
    parts = []
    batches = [tickers[i:i + BATCH_SIZE] for i in range(0, len(tickers), BATCH_SIZE)]
    for i, batch in enumerate(batches, 1):
        print(f"  {label} batch {i}/{len(batches)}")
        parts.append(safe_get_data(batch, fields, col_names))
    return pd.concat(parts, ignore_index=True)


def compute_momentum(tickers: list[str]) -> pd.DataFrame:
    """Calculates 12m and 6m returns from historical_prices.csv."""
    try:
        prices = pd.read_csv(INPUT_PRICES, parse_dates=["date"])
        prices = prices[["ticker", "date", "close"]].dropna(subset=["close"])
        today = prices["date"].max()
        d12m  = today - pd.DateOffset(months=12)
        d6m   = today - pd.DateOffset(months=6)

        rows = []
        for ticker in tickers:
            sub = prices[prices["ticker"] == ticker].sort_values("date")
            if sub.empty:
                rows.append({"Ticker": ticker, "Return_12M": np.nan, "Return_6M": np.nan})
                continue
            p_now = sub.iloc[-1]["close"]
            p12   = sub[sub["date"] <= d12m]
            p6    = sub[sub["date"] <= d6m]
            r12   = (p_now / p12.iloc[-1]["close"] - 1) * 100 if not p12.empty else np.nan
            r6    = (p_now / p6.iloc[-1]["close"] - 1) * 100 if not p6.empty else np.nan
            rows.append({"Ticker": ticker, "Return_12M": r12, "Return_6M": r6})
        return pd.DataFrame(rows)
    except Exception as e:
        print(f"    [warn] momentum calc failed: {e}")
        return pd.DataFrame({"Ticker": tickers, "Return_12M": np.nan, "Return_6M": np.nan})


def calc_altman_z(row) -> float:
    try:
        ta = row["TotalAssets"]
        if pd.isna(ta) or ta == 0:
            return np.nan
        x1 = row["WorkingCapital"] / ta
        x2 = row["RetainedEarnings"] / ta
        x3 = row["EBIT"] / ta
        td = row["TotalDebt"]
        x4 = row["MarketCap"] / td if (pd.notna(td) and td != 0) else np.nan
        x5 = row["NetSales"] / ta
        if any(pd.isna(v) for v in [x1, x2, x3, x4, x5]):
            return np.nan
        return round(1.2*x1 + 1.4*x2 + 3.3*x3 + 0.6*x4 + 1.0*x5, 4)
    except Exception:
        return np.nan


def calc_accruals_ratio(row) -> float:
    try:
        ta = row["TotalAssets"]
        if pd.isna(ta) or ta == 0:
            return np.nan
        return round((row["NetIncome"] - row["OperatingCashFlow"]) / ta, 4)
    except Exception:
        return np.nan


def calc_dsri(row) -> float:
    try:
        ar_t  = row["AccountsReceivable"]   / row["NetSales"]
        ar_t1 = row["AccountsReceivable_PY"] / row["NetSales_PY"]
        if ar_t1 == 0:
            return np.nan
        return round(ar_t / ar_t1, 4)
    except Exception:
        return np.nan


def calc_gmi(row) -> float:
    try:
        gm_t  = row["GrossProfit"]    / row["NetSales"]    if row["NetSales"]    != 0 else np.nan
        gm_t1 = row["GrossProfit_PY"] / row["NetSales_PY"] if row["NetSales_PY"] != 0 else np.nan
        if pd.isna(gm_t) or pd.isna(gm_t1) or gm_t == 0:
            return np.nan
        return round(gm_t1 / gm_t, 4)
    except Exception:
        return np.nan


def z_score_applicable(sector) -> str:
    if pd.isna(sector):
        return "Yes"
    s = str(sector).strip()
    return "No" if any(fin in s for fin in FINANCIAL_SECTORS) else "Yes"


def screening_flag(row) -> str:
    piotroski    = row.get("Piotroski F-Score")
    z_score      = row.get("AltmanZScore")
    z_applicable = row.get("Z_Score_Applicable") == "Yes"
    accruals     = row.get("Accruals_Ratio")
    ret_12m      = row.get("Return_12M")
    dsri         = row.get("DSRI")
    gmi          = row.get("GMI")

    # ELIMINATE conditions
    if pd.notna(piotroski) and piotroski <= 2:
        return "ELIMINATE"
    if z_applicable and pd.notna(z_score) and z_score < 1.81:
        return "ELIMINATE"
    if pd.notna(accruals) and accruals > 0.10:
        return "ELIMINATE"
    if pd.notna(ret_12m) and ret_12m < -20:
        return "ELIMINATE"

    # REVIEW conditions
    if z_applicable and pd.notna(z_score) and 1.81 <= z_score <= 2.99:
        return "REVIEW"
    if pd.notna(accruals) and 0.05 <= accruals <= 0.10:
        return "REVIEW"
    if pd.notna(dsri) and dsri > 1.2:
        return "REVIEW"
    if pd.notna(gmi) and gmi > 1.2:
        return "REVIEW"

    return "CANDIDATE"


def eliminate_reasons(row) -> str:
    reasons = []
    if pd.notna(row.get("Piotroski F-Score")) and row["Piotroski F-Score"] <= 2:
        reasons.append(f"Piotroski={row['Piotroski F-Score']}")
    z = row.get("AltmanZScore")
    if row.get("Z_Score_Applicable") == "Yes" and pd.notna(z) and z < 1.81:
        reasons.append(f"Z-Score={z:.2f}")
    a = row.get("Accruals_Ratio")
    if pd.notna(a) and a > 0.10:
        reasons.append(f"Accruals={a:.3f}")
    r = row.get("Return_12M")
    if pd.notna(r) and r < -20:
        reasons.append(f"12mReturn={r:.1f}%")
    return "; ".join(reasons)


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    base = pd.read_csv(INPUT_PIOTROSKI)
    base.columns = [c.strip() for c in base.columns]
    tickers = base["Ticker"].dropna().tolist()
    print(f"Tickers base: {len(tickers)}")

    rd.open_session()
    print("Sesion LSEG abierta.\n")

    print("[Group 1] Altman Z-Score components...")
    g1 = batched_fetch(tickers, FIELDS_G1, COLS_G1, "G1")

    print("\n[Group 1b] NetSales...")
    g1b = batched_fetch(tickers, FIELDS_G1B, COLS_G1B, "G1b")

    print("\n[Group 2] Accruals / Beneish inputs...")
    g2 = batched_fetch(tickers, FIELDS_G2, COLS_G2, "G2")

    print("\n[Group 2b] GrossProfit...")
    g2b = batched_fetch(tickers, FIELDS_G2B, COLS_G2B, "G2b")

    print("\n[Group 3] Prices...")
    g3_price = batched_fetch(tickers, FIELDS_G3_PRICE, COLS_G3_PRICE, "G3-price")

    print("\n[Group 4] Quality ratios...")
    g4 = batched_fetch(tickers, FIELDS_G4, COLS_G4, "G4")

    print("\n[Group 5] Sector...")
    g5 = batched_fetch(tickers, FIELDS_G5, COLS_G5, "G5")

    rd.close_session()
    print("\nSesion LSEG cerrada.")

    print("\nCalculando momentum desde historical_prices.csv...")
    momentum = compute_momentum(tickers)

    # ── Merge all groups ───────────────────────────────────────────────────────
    df = base.copy()
    for grp in [g1, g1b, g2, g2b, g3_price, g4, g5, momentum]:
        df = df.merge(grp, on="Ticker", how="left")

    # ── Derived metrics ────────────────────────────────────────────────────────
    df["AltmanZScore"] = df.apply(
        lambda r: r["AltmanZScore_RD"] if pd.notna(r.get("AltmanZScore_RD"))
                  else calc_altman_z(r), axis=1
    )
    df["Accruals_Ratio"] = df.apply(calc_accruals_ratio, axis=1)
    df["DSRI"]           = df.apply(calc_dsri, axis=1)
    df["GMI"]            = df.apply(calc_gmi, axis=1)
    df["Z_Score_Applicable"] = df["GICSSector"].apply(z_score_applicable)
    df["SCREENING_FLAG"] = df.apply(screening_flag, axis=1)

    # ── Round numeric columns ─────────────────────────────────────────────────
    num_cols = ["WorkingCapital","TotalAssets","RetainedEarnings","EBIT","MarketCap",
                "TotalDebt","NetSales","AltmanZScore","NetIncome","OperatingCashFlow",
                "AccountsReceivable","AccountsReceivable_PY","NetSales_PY",
                "GrossProfit","GrossProfit_PY","PriceClose","Price52WeekHigh",
                "Price52WeekLow","FreeCashFlow","DebtToEquity","CurrentRatio",
                "InterestCoverage","DividendYield","Beta",
                "Return_12M","Return_6M","Accruals_Ratio","DSRI","GMI"]
    for c in num_cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").round(4)

    df.to_csv(OUTPUT_FILE, index=False)
    print(f"\nArchivo guardado: {OUTPUT_FILE}")

    # ── Summary ────────────────────────────────────────────────────────────────
    total      = len(df)
    eliminate  = df[df["SCREENING_FLAG"] == "ELIMINATE"]
    review     = df[df["SCREENING_FLAG"] == "REVIEW"]
    candidates = df[df["SCREENING_FLAG"] == "CANDIDATE"]

    print(f"\n{'='*55}")
    print(f"  RESUMEN SCREENING")
    print(f"{'='*55}")
    print(f"  Total tickers procesados : {total}")
    print(f"  CANDIDATE                : {len(candidates)}")
    print(f"  REVIEW                   : {len(review)}")
    print(f"  ELIMINATE                : {len(eliminate)}")
    print(f"{'='*55}")

    if not eliminate.empty:
        print(f"\n  ELIMINATE ({len(eliminate)} tickers):")
        for _, row in eliminate.iterrows():
            reasons = eliminate_reasons(row)
            print(f"    {row['Ticker']:<25} {reasons}")

    if not review.empty:
        print(f"\n  REVIEW ({len(review)} tickers):")
        for _, row in review.iterrows():
            flags = []
            z = row.get("AltmanZScore")
            if row.get("Z_Score_Applicable") == "Yes" and pd.notna(z) and 1.81 <= z <= 2.99:
                flags.append(f"Z-Score={z:.2f}")
            a = row.get("Accruals_Ratio")
            if pd.notna(a) and 0.05 <= a <= 0.10:
                flags.append(f"Accruals={a:.3f}")
            d = row.get("DSRI")
            if pd.notna(d) and d > 1.2:
                flags.append(f"DSRI={d:.2f}")
            g = row.get("GMI")
            if pd.notna(g) and g > 1.2:
                flags.append(f"GMI={g:.2f}")
            print(f"    {row['Ticker']:<25} {'; '.join(flags)}")


if __name__ == "__main__":
    main()
