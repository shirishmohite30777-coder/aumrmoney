"""Load validated Nifty constituent lists, with an explicitly dated fallback snapshot."""
from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

INDEX_CSVS = {
    "NIFTY_50": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
    "NIFTY_NEXT_50": "https://nsearchives.nseindia.com/content/indices/ind_niftynext50list.csv",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/csv,text/plain,*/*",
    "Referer": "https://www.nseindia.com/",
}
SNAPSHOT_PATH = Path(__file__).with_name("constituents_snapshot_2026-12-14.json")


def validate(records: list[dict], counts: dict) -> None:
    if counts != {"NIFTY_50": 50, "NIFTY_NEXT_50": 50}:
        raise ValueError(f"Unexpected index constituent counts: {counts}")
    symbols = [r["symbol"] for r in records]
    if len(symbols) != 100 or len(set(symbols)) != 100:
        raise ValueError("Expected 100 unique constituents across both indices")


def load_universe() -> tuple[list[dict], dict, dict]:
    session = requests.Session()
    session.headers.update(HEADERS)
    records: list[dict] = []
    counts: dict[str, int] = {}
    try:
        for index_name, url in INDEX_CSVS.items():
            response = session.get(url, timeout=25)
            response.raise_for_status()
            frame = pd.read_csv(StringIO(response.text))
            frame.columns = [str(c).strip() for c in frame.columns]
            if "Symbol" not in frame.columns:
                raise ValueError(f"{index_name}: NSE CSV missing Symbol column")
            symbols = frame["Symbol"].dropna().astype(str).str.strip().str.upper()
            symbols = symbols[symbols.ne("")]
            if symbols.duplicated().any() or len(symbols) != 50:
                raise ValueError(f"{index_name}: expected 50 unique symbols, received {len(symbols)}")
            counts[index_name] = len(symbols)
            records.extend({"index": index_name, "symbol": s, "yahoo_ticker": f"{s}.NS"} for s in symbols)
        validate(records, counts)
        return records, counts, {"mode": "LIVE_NSE", "source": "NSE published constituent CSVs"}
    except Exception as live_error:
        if not SNAPSHOT_PATH.exists():
            raise RuntimeError(f"NSE live constituent refresh failed and no snapshot exists: {live_error}") from live_error
        snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        records = []
        for index_name, symbols in snapshot["indices"].items():
            records.extend({"index": index_name, "symbol": s, "yahoo_ticker": f"{s}.NS"} for s in symbols)
        counts = snapshot["constituent_counts"]
        validate(records, counts)
        metadata = {
            "mode": "DATED_SNAPSHOT_FALLBACK",
            "source": snapshot["source"],
            "snapshot_date": snapshot["snapshot_date"],
            "live_refresh_error": str(live_error)[:250],
        }
        return records, counts, metadata
