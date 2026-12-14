"""Load and validate the current Nifty 50 and Nifty Next 50 membership from NSE CSVs."""
from __future__ import annotations

from io import StringIO
import requests
import pandas as pd

INDEX_CSVS = {
    "NIFTY_50": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
    "NIFTY_NEXT_50": "https://nsearchives.nseindia.com/content/indices/ind_niftynext50list.csv",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/csv,text/plain,*/*",
    "Referer": "https://www.nseindia.com/",
}

def load_universe() -> tuple[list[dict], dict]:
    session = requests.Session()
    session.headers.update(HEADERS)
    records: list[dict] = []
    counts: dict[str, int] = {}
    for index_name, url in INDEX_CSVS.items():
        response = session.get(url, timeout=25)
        response.raise_for_status()
        frame = pd.read_csv(StringIO(response.text))
        frame.columns = [str(c).strip() for c in frame.columns]
        if "Symbol" not in frame.columns:
            raise ValueError(f"{index_name}: NSE CSV missing Symbol column; columns={list(frame.columns)}")
        symbols = frame["Symbol"].dropna().astype(str).str.strip().str.upper()
        symbols = symbols[symbols.ne("")]
        if symbols.duplicated().any():
            raise ValueError(f"{index_name}: duplicate symbols in NSE constituent file")
        expected = 50
        if len(symbols) != expected:
            raise ValueError(f"{index_name}: expected {expected} constituents, received {len(symbols)}")
        counts[index_name] = len(symbols)
        for symbol in symbols:
            records.append({"index": index_name, "symbol": symbol, "yahoo_ticker": f"{symbol}.NS"})
    symbols_all = [r["symbol"] for r in records]
    if len(symbols_all) != 100 or len(set(symbols_all)) != 100:
        raise ValueError("Expected 100 unique constituents across the two indices; overlap or missing members found")
    return records, counts
