"""One-off freshness scan of the current 100 NSE index constituents; no trade signals."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from stock_universe import load_universe

MAX_AGE_MINUTES = 20
BATCH_SIZE = 20

def extract_close(frame: pd.DataFrame, ticker: str) -> pd.Series:
    if frame.empty:
        return pd.Series(dtype="float64")
    if isinstance(frame.columns, pd.MultiIndex):
        for level in range(frame.columns.nlevels):
            if ticker in frame.columns.get_level_values(level):
                part = frame.xs(ticker, axis=1, level=level)
                if "Close" in part.columns:
                    return part["Close"].dropna()
        return pd.Series(dtype="float64")
    if "Close" in frame.columns:
        return frame["Close"].dropna()
    return pd.Series(dtype="float64")

def main() -> None:
    started = datetime.now(timezone.utc)
    records, counts, universe_metadata = load_universe()
    results = []
    for offset in range(0, len(records), BATCH_SIZE):
        batch = records[offset:offset + BATCH_SIZE]
        tickers = [r["yahoo_ticker"] for r in batch]
        try:
            data = yf.download(
                tickers=tickers, period="1d", interval="5m",
                auto_adjust=False, progress=False, threads=False, timeout=30,
                group_by="ticker",
            )
            checked = datetime.now(timezone.utc)
            for item in batch:
                series = extract_close(data, item["yahoo_ticker"])
                if series.empty:
                    results.append({**item, "status": "NO_DATA"})
                    continue
                stamp = series.index[-1].to_pydatetime()
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
                age = round((checked - stamp.astimezone(timezone.utc)).total_seconds() / 60, 1)
                fresh = -2 <= age <= MAX_AGE_MINUTES
                results.append({
                    **item,
                    "status": "FRESH" if fresh else "STALE",
                    "last_close": round(float(series.iloc[-1]), 2),
                    "candle_time_ist": stamp.astimezone(ZoneInfo("Asia/Kolkata")).isoformat(),
                    "age_minutes": age,
                })
        except Exception as exc:
            for item in batch:
                results.append({**item, "status": "BATCH_ERROR", "error": str(exc)[:250]})
    fresh_count = sum(r["status"] == "FRESH" for r in results)
    status_counts = {}
    for row in results:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
    report = {
        "purpose": "CONSTITUENT_DATA_FRESHNESS_ONLY_NO_TRADING_SIGNALS",
        "source": "NSE official constituent CSVs; Yahoo Finance via unofficial yfinance interface for prices",
        "started_at_utc": started.isoformat(),
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "constituent_counts": counts,
        "universe_metadata": universe_metadata,
        "expected_total": 100,
        "scanned_total": len(results),
        "fresh_total": fresh_count,
        "status_counts": status_counts,
        "all_fresh": len(results) == 100 and fresh_count == 100,
        "results": results,
    }
    print(json.dumps(report, indent=2))
    if len(results) != 100:
        raise SystemExit("Constituent scan incomplete")
    if fresh_count == 0:
        raise SystemExit("No fresh constituent prices; do not proceed to signals")


if __name__ == "__main__":
    main()
