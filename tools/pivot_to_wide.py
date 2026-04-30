"""
Reads output/historical_prices.csv (long format) and writes EXAMPLE.csv
in wide format: Date rows x Ticker columns, close price only.

Format:
  Row 1: end_date (blank columns)
  Row 2: start_date (blank columns)
  Row 3: Date, ticker1, ticker2, ...
  Rows 4+: DD/MM/YYYY, close1, close2, ...
"""

import os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT = os.path.join(ROOT, "output", "historical_prices.csv")
OUTPUT = os.path.join(ROOT, "EXAMPLE.csv")


def main():
    print("Leyendo precios historicos...")
    df = pd.read_csv(INPUT, parse_dates=["date"])

    # Keep only close price and pivot to wide format
    pivot = df.pivot_table(index="date", columns="ticker", values="close", aggfunc="first")
    pivot = pivot.sort_index()

    # Build full calendar date range so weekends appear as blank rows
    full_range = pd.date_range(start=pivot.index.min(), end=pivot.index.max(), freq="D")
    pivot = pivot.reindex(full_range)

    start_date = pivot.index.min().strftime("%d/%m/%Y")
    end_date = pivot.index.max().strftime("%d/%m/%Y")
    tickers = list(pivot.columns)
    n = len(tickers)

    print(f"Tickers con datos: {n}")
    print(f"Rango: {start_date} al {end_date}")
    print(f"Escribiendo {OUTPUT}...")

    with open(OUTPUT, "w", newline="", encoding="utf-8") as f:
        # Row 1: end date
        f.write(end_date + "," * n + "\n")
        # Row 2: start date
        f.write(start_date + "," * n + "\n")
        # Row 3: headers
        f.write("Date," + ",".join(tickers) + "\n")
        # Data rows
        for date, row in pivot.iterrows():
            date_str = date.strftime("%d/%m/%Y")
            values = [f"{v:.4f}" if pd.notna(v) else "" for v in row]
            f.write(date_str + "," + ",".join(values) + "\n")

    print(f"Listo. {len(pivot)} filas x {n} columnas.")


if __name__ == "__main__":
    main()
