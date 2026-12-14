"""Exploratory Yahoo Finance freshness probe; deliberately generates no trade signals."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import yfinance as yf

INDICES = {
    "NIFTY_50": "^NSEI",
    "NIFTY_NEXT_50": "^NSMIDCP",
}
MAX_AGE_MINUTES = 20


def probe_index(name: str, ticker: str) -> dict:
    now_utc = datetime.now(timezone.utc)
    try:
        frame = yf.download(
            ticker,
            period="1d",
            interval="5m",
            auto_adjust=False,
            progress=False,
            threads=False,
            timeout=20,
        )
        if frame.empty or "Close" not in frame:
            return {"index": name, "ticker": ticker, "status": "NO_DATA"}

        close = frame["Close"]
        # yfinance may return a one-column DataFrame for a single ticker.
        if hasattr(close, "iloc") and getattr(close, "ndim", 1) > 1:
            close = close.iloc[:, 0]
        valid = close.dropna()
        if valid.empty:
            return {"index": name, "ticker": ticker, "status": "NO_VALID_CLOSE"}

        stamp = valid.index[-1].to_pydatetime()
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        age_minutes = round((now_utc - stamp.astimezone(timezone.utc)).total_seconds() / 60, 1)
        price = float(valid.iloc[-1])
        fresh = -2 <= age_minutes <= MAX_AGE_MINUTES

        return {
            "index": name,
            "ticker": ticker,
            "status": "FRESH" if fresh else "STALE",
            "last_close": price,
            "candle_time_ist": stamp.astimezone(ZoneInfo("Asia/Kolkata")).isoformat(),
            "checked_at_utc": now_utc.isoformat(),
            "age_minutes": age_minutes,
            "source": "Yahoo Finance via yfinance (unofficial interface)",
        }
    except Exception as exc:
        return {"index": name, "ticker": ticker, "status": "ERROR", "error": str(exc)[:300]}


def main() -> None:
    results = [probe_index(name, ticker) for name, ticker in INDICES.items()]
    print(json.dumps({
        "purpose": "DATA_FRESHNESS_ONLY_NO_TRADING_SIGNALS",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "all_fresh": all(item.get("status") == "FRESH" for item in results),
    }, indent=2))


if __name__ == "__main__":
    main()
