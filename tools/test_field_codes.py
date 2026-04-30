"""
Diagnostic: tests alternative Refinitiv field codes for the 6 columns
that returned 0/200 non-null in the last screening run.

Run this BEFORE re-running screening_data_refinitiv.py to confirm
which field names actually return data.

Output: printed table showing non-null counts per field on 5 sample tickers.
"""

import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RD_LIB_CONFIG_PATH"] = os.path.join(ROOT, "Configuration")
load_dotenv(os.path.join(ROOT, ".env"))

import refinitiv.data as rd

SAMPLE = ["AMZN.MX", "COST.MX", "WALMEX.MX", "BIMBOA.MX", "FEMSAUBD.MX"]

CANDIDATES = {
    "NetSales (current)": [
        "TR.NetSales",
        "TR.NetSales(Period=FY0)",
        "TR.Revenue",
        "TR.F.Sales",
        "TR.RevenueActValue",
    ],
    "GrossProfit (current)": [
        "TR.GrossProfit",
        "TR.GrossProfit(Period=FY0)",
        "TR.F.GrossProfit",
        "TR.GrossProfitActValue",
    ],
    "GrossProfit (prior year)": [
        "TR.GrossProfit(Period=FY-1)",
        "TR.F.GrossProfit(Period=FY-1)",
        "TR.GrossProfitActValue(Period=FY-1)",
    ],
    "DividendYield": [
        "TR.DividendYield",
        "TR.Yield",
        "TR.DividendYield(CalcMethod=TTM)",
        "TR.DivYield",
    ],
    "Beta": [
        "TR.Beta",
        "TR.PriceToBetaDaily",
        "TR.Beta(Period=5Y)",
        "TR.BetaFiveYear",
    ],
    "InterestCoverage": [
        "TR.InterestCoverageRatio",
        "TR.InterestCoverage",
        "TR.InterestCoverageRatio(Period=FY0)",
        "TR.EBITDAInterestCoverage",
    ],
}


def test_field(field: str) -> int:
    """Returns count of non-null values for field across SAMPLE tickers."""
    try:
        df = rd.get_data(universe=SAMPLE, fields=[field])
        if df is None or df.empty or len(df.columns) < 2:
            return 0
        return int(df.iloc[:, 1].notna().sum())
    except Exception as e:
        return -1  # -1 signals error


def main():
    rd.open_session()
    print("Session opened.\n")
    print(f"Sample tickers: {SAMPLE}\n")
    print(f"{'Group':<25} {'Field':<45} {'Non-null / 5'}")
    print("-" * 80)

    winners = {}
    for group, fields in CANDIDATES.items():
        best_field = None
        best_count = -1
        for field in fields:
            count = test_field(field)
            marker = " <-- WORKS" if count > 0 else ("  [error]" if count < 0 else "")
            print(f"  {group:<23} {field:<45} {count if count >= 0 else 'ERR'}{marker}")
            if count > best_count:
                best_count = count
                best_field = field
        winners[group] = (best_field, best_count)
        print()

    rd.close_session()
    print("Session closed.\n")

    print("=" * 80)
    print("RECOMMENDED REPLACEMENTS")
    print("=" * 80)
    for group, (field, count) in winners.items():
        status = f"{count}/5 non-null" if count >= 0 else "all failed"
        print(f"  {group:<25} {field}  [{status}]")


if __name__ == "__main__":
    main()
