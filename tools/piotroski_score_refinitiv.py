"""
Calculates Piotroski F-Score for all tickers in EMISORAS.csv using LSEG/Refinitiv.

The score is built from 9 binary signals (0 or 1) evaluated via a single
Refinitiv formula expression:
  F1  Net Income > 0
  F2  Cash from Operations > 0
  F3  ROA improved YoY
  F4  Cash from Ops > Net Income (accruals)
  F5  Long-term leverage did NOT increase
  F6  Current ratio improved YoY
  F7  No dilution (shares issued >= 0 means no new shares)
  F8  Gross margin improved YoY
  F9  Asset turnover improved YoY

Output:
  output/piotroski_scores.csv  — columns: Ticker, Piotroski F-Score
"""

import os
import datetime
import pandas as pd
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RD_LIB_CONFIG_PATH"] = os.path.join(ROOT, "Configuration")
load_dotenv(os.path.join(ROOT, ".env"))

import refinitiv.data as rd

TICKERS_CSV = os.path.join(ROOT, "EMISORAS.csv")
OUTPUT_DIR = os.path.join(ROOT, "output")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "piotroski_scores.csv")

PIOTROSKI_FORMULA = (
    "if(TR.NetIncome(Period=FY0)>0,1,0)"
    "+if(TR.CashFromOperatingAct(Period=FY0)>0,1,0)"
    "+if(TR.ROAActValue(Period=FY0)>TR.ROAActValue(Period=FY-1),1,0)"
    "+if(TR.CashFromOperatingAct(Period=FY0)>TR.NetIncomeBeforeExtraItems(Period=FY0),1,0)"
    "+if(TR.LTDebtToTotalAssetsPct(Period=FY0)<=TR.LTDebtToTotalAssetsPct(Period=FY-1),1,0)"
    "+if(TR.CurrentRatio(Period=FY0)>TR.CurrentRatio(Period=FY-1),1,0)"
    "+if(TR.SaleIssuanceOfCommon(Period=FY0)>=0,1,0)"
    "+if(TR.GrossProfitMarginIndustrialAndUtilityPct(Period=FY0)>=TR.GrossProfitMarginIndustrialAndUtilityPct(Period=FY-1),1,0)"
    "+if(TR.AssetTurnover(Period=FY0)>TR.AssetTurnover(Period=FY-1),1,0)"
)

BATCH_SIZE = 20


def load_tickers(path: str) -> list[str]:
    df = pd.read_csv(path)
    col = df.columns[0]
    tickers = df[col].dropna().str.strip().unique().tolist()
    return [t for t in tickers if t]


def fetch_batch(tickers: list[str]) -> pd.DataFrame:
    try:
        df = rd.get_data(universe=tickers, fields=[PIOTROSKI_FORMULA])
        if df is not None and not df.empty:
            df.columns = ["Ticker", "Piotroski F-Score"]
            return df
    except Exception as e:
        print(f"  Error en batch: {e}")
    return pd.DataFrame({"Ticker": tickers, "Piotroski F-Score": [None] * len(tickers)})


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    tickers = load_tickers(TICKERS_CSV)
    print(f"Tickers a procesar: {len(tickers)}")

    rd.open_session()
    print("Sesion LSEG abierta.\n")

    all_results = []
    batches = [tickers[i:i + BATCH_SIZE] for i in range(0, len(tickers), BATCH_SIZE)]

    for i, batch in enumerate(batches, 1):
        print(f"Batch {i}/{len(batches)}: {batch[0]} ... {batch[-1]}")
        df = fetch_batch(batch)
        all_results.append(df)

    rd.close_session()
    print("\nSesion LSEG cerrada.")

    result = pd.concat(all_results, ignore_index=True)
    result = result.sort_values("Ticker").reset_index(drop=True)
    result.to_csv(OUTPUT_FILE, index=False)

    print(f"\nResultados guardados: {OUTPUT_FILE}")
    print(f"Total emisoras: {len(result)}")
    print(f"Con score: {result['Piotroski F-Score'].notna().sum()}")
    print(f"Sin datos : {result['Piotroski F-Score'].isna().sum()}")
    print("\nVista previa:")
    print(result[result['Piotroski F-Score'].notna()].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
