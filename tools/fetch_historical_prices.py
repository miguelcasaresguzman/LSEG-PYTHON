"""
Fetches 5 years of daily OHLCV data from LSEG/Refinitiv for all tickers
in EMISORAS.csv. Requires Eikon/Workspace running locally.

Output:
  output/historical_prices.csv  — consolidated OHLCV data (long format)
  output/fetch_log.csv          — per-ticker success/error status
"""

import os
import datetime
import pandas as pd
from dotenv import load_dotenv

# --- Setup paths ---
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RD_LIB_CONFIG_PATH"] = os.path.join(ROOT, "Configuration")
load_dotenv(os.path.join(ROOT, ".env"))

import refinitiv.data as rd

# --- Constants ---
TICKERS_CSV = os.path.join(ROOT, "EMISORAS.csv")
OUTPUT_DIR = os.path.join(ROOT, "output")
OUTPUT_PRICES = os.path.join(OUTPUT_DIR, "historical_prices.csv")
OUTPUT_LOG = os.path.join(OUTPUT_DIR, "fetch_log.csv")

FIELDS = ["TRDPRC_1", "OPEN_PRC", "HIGH_1", "LOW_1", "ACVOL_UNS"]
FIELD_RENAME = {
    "TRDPRC_1": "close",
    "OPEN_PRC": "open",
    "HIGH_1": "high",
    "LOW_1": "low",
    "ACVOL_UNS": "volume",
}

END_DATE = datetime.date.today().strftime("%Y-%m-%d")
START_DATE = (datetime.date.today() - datetime.timedelta(days=5 * 365)).strftime("%Y-%m-%d")


def load_tickers(path: str) -> list[str]:
    df = pd.read_csv(path)
    col = df.columns[0]
    tickers = df[col].dropna().str.strip().unique().tolist()
    return [t for t in tickers if t]


def fetch_ticker(ticker: str) -> tuple[pd.DataFrame | None, str]:
    try:
        df = rd.get_history(
            universe=ticker,
            fields=FIELDS,
            interval="daily",
            start=START_DATE,
            end=END_DATE,
        )
        if df is None or df.empty:
            return None, "no_data"
        df = df.rename(columns=FIELD_RENAME)
        df.index.name = "date"
        df = df.reset_index()
        df.insert(0, "ticker", ticker)
        return df, "ok"
    except Exception as e:
        return None, f"error: {e}"


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    tickers = load_tickers(TICKERS_CSV)
    print(f"Tickers a procesar: {len(tickers)}")
    print(f"Periodo: {START_DATE} → {END_DATE}\n")

    rd.open_session()
    print("Sesion LSEG abierta.\n")

    all_frames = []
    log_rows = []

    for i, ticker in enumerate(tickers, 1):
        print(f"[{i}/{len(tickers)}] {ticker} ... ", end="", flush=True)
        df, status = fetch_ticker(ticker)
        if df is not None:
            all_frames.append(df)
            rows = len(df)
            print(f"{rows} filas")
        else:
            print(status)
        log_rows.append({"ticker": ticker, "status": status})

    rd.close_session()
    print("\nSesion LSEG cerrada.")

    if all_frames:
        consolidated = pd.concat(all_frames, ignore_index=True)
        consolidated.to_csv(OUTPUT_PRICES, index=False)
        print(f"\nPrecios guardados: {OUTPUT_PRICES}")
        print(f"  Filas totales : {len(consolidated):,}")
        print(f"  Tickers con datos: {consolidated['ticker'].nunique()}")
    else:
        print("\nNo se obtuvieron datos.")

    log_df = pd.DataFrame(log_rows)
    log_df.to_csv(OUTPUT_LOG, index=False)
    print(f"Log guardado   : {OUTPUT_LOG}")

    errors = log_df[log_df["status"] != "ok"]
    if not errors.empty:
        print(f"\nTickers sin datos o con error ({len(errors)}):")
        for _, row in errors.iterrows():
            print(f"  {row['ticker']}: {row['status']}")


if __name__ == "__main__":
    main()
