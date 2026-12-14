"""Historical research study for a transparent 15-minute trend/momentum setup.

No trade execution, no personalised advice, and no live alerts. Uses unofficial
Yahoo Finance history and reports gross forward returns before costs/slippage.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from stock_universe import load_universe

BATCH_SIZE = 20
HISTORY_PERIOD = "60d"
INTERVAL = "15m"
FORWARD_BARS = 4
COOLDOWN_BARS = FORWARD_BARS


def ticker_frame(data: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if data.empty:
        return pd.DataFrame()
    if isinstance(data.columns, pd.MultiIndex):
        for level in range(data.columns.nlevels):
            if ticker in data.columns.get_level_values(level):
                part = data.xs(ticker, axis=1, level=level)
                if isinstance(part.columns, pd.MultiIndex):
                    part.columns = part.columns.get_level_values(0)
                return part
        return pd.DataFrame()
    return data


def indicators(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"Close", "High", "Low", "Volume"}
    if not required.issubset(frame.columns):
        return pd.DataFrame()
    x = frame[list(required)].copy().dropna(subset=["Close", "High", "Low"])
    if len(x) < 100:
        return pd.DataFrame()
    close = x["Close"].astype(float)
    x["ema20"] = close.ewm(span=20, adjust=False).mean()
    x["ema50"] = close.ewm(span=50, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, float("nan"))
    x["rsi14"] = 100 - (100 / (1 + rs))
    prev_close = close.shift(1)
    tr = pd.concat([
        x["High"].astype(float) - x["Low"].astype(float),
        (x["High"].astype(float) - prev_close).abs(),
        (x["Low"].astype(float) - prev_close).abs(),
    ], axis=1).max(axis=1)
    x["atr14"] = tr.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    x["volume_avg20"] = x["Volume"].rolling(20).mean().shift(1)
    x["volume_ratio"] = x["Volume"] / x["volume_avg20"].replace(0, float("nan"))
    x["cross_up_ema20"] = (close > x["ema20"]) & (close.shift(1) <= x["ema20"].shift(1))
    x["watch_condition"] = (
        x["cross_up_ema20"]
        & (x["ema20"] > x["ema50"])
        & x["rsi14"].between(50, 70)
        & (x["volume_ratio"] >= 1.2)
    )
    x["forward_return_pct"] = (close.shift(-FORWARD_BARS) / close - 1) * 100
    return x


def main() -> None:
    started = datetime.now(timezone.utc)
    records, counts, universe_metadata = load_universe()
    symbol_results = []
    all_returns = []
    total_bars = 0
    for offset in range(0, len(records), BATCH_SIZE):
        batch = records[offset:offset + BATCH_SIZE]
        tickers = [r["yahoo_ticker"] for r in batch]
        try:
            data = yf.download(
                tickers=tickers, period=HISTORY_PERIOD, interval=INTERVAL,
                auto_adjust=False, progress=False, threads=False, timeout=45,
                group_by="ticker",
            )
            for item in batch:
                frame = ticker_frame(data, item["yahoo_ticker"])
                if frame.empty:
                    symbol_results.append({**item, "status": "NO_HISTORY"})
                    continue
                x = indicators(frame)
                if x.empty:
                    symbol_results.append({**item, "status": "INSUFFICIENT_FIELDS_OR_HISTORY"})
                    continue
                total_bars += len(x)
                candidates = x.index[x["watch_condition"].fillna(False)].tolist()
                accepted = []
                last_position = -COOLDOWN_BARS
                positions = {stamp: pos for pos, stamp in enumerate(x.index)}
                for stamp in candidates:
                    pos = positions[stamp]
                    if pos - last_position >= COOLDOWN_BARS:
                        value = x.loc[stamp, "forward_return_pct"]
                        if pd.notna(value):
                            accepted.append((stamp, float(value)))
                            last_position = pos
                returns = [round(v, 4) for _, v in accepted]
                all_returns.extend(returns)
                symbol_results.append({
                    **item,
                    "status": "OK",
                    "bars": len(x),
                    "watch_events": len(returns),
                    "positive_forward_returns": sum(v > 0 for v in returns),
                    "negative_forward_returns": sum(v < 0 for v in returns),
                    "average_forward_return_pct": round(sum(returns)/len(returns), 4) if returns else None,
                    "events": [
                        {"bar_time": stamp.isoformat(), "forward_60m_return_pct": value}
                        for stamp, value in accepted
                    ],
                })
        except Exception as exc:
            for item in batch:
                symbol_results.append({**item, "status": "BATCH_ERROR", "error": str(exc)[:200]})

    n = len(all_returns)
    positives = [v for v in all_returns if v > 0]
    negatives = [v for v in all_returns if v < 0]
    summary = {
        "purpose": "HISTORICAL_RESEARCH_ONLY_NOT_A_TRADING_SIGNAL",
        "data_source": "Yahoo Finance via unofficial yfinance interface",
        "universe_source": universe_metadata,
        "period": HISTORY_PERIOD,
        "interval": INTERVAL,
        "rule": "15m close crosses above EMA20; EMA20 > EMA50; RSI14 50-70; current volume >= 1.2x prior 20-bar average",
        "outcome": "close-to-close gross return over next 4 bars (approximately 60 minutes)",
        "cooldown_bars_per_symbol": COOLDOWN_BARS,
        "costs_slippage_taxes": "NOT INCLUDED; reported returns are gross and not tradable performance",
        "started_at_utc": started.isoformat(),
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "constituent_counts": counts,
        "universe_metadata": universe_metadata,
        "symbols_requested": len(records),
        "symbols_with_usable_history": sum(r["status"] == "OK" for r in symbol_results),
        "total_15m_bars": total_bars,
        "watch_events": n,
        "positive_events": len(positives),
        "negative_events": len(negatives),
        "win_rate_pct": round(len(positives) / n * 100, 2) if n else None,
        "average_forward_return_pct": round(sum(all_returns) / n, 4) if n else None,
        "median_forward_return_pct": round(float(pd.Series(all_returns).median()), 4) if n else None,
        "average_positive_return_pct": round(sum(positives) / len(positives), 4) if positives else None,
        "average_negative_return_pct": round(sum(negatives) / len(negatives), 4) if negatives else None,
        "minimum_events_for_interpretation": 30,
        "interpretation": "INSUFFICIENT_SAMPLE" if n < 30 else "DESCRIPTIVE_ONLY_REQUIRES_COSTS_AND_OUT_OF_SAMPLE_VALIDATION",
        "results_by_symbol": symbol_results,
    }
    print(json.dumps(summary, indent=2))
    if not symbol_results or sum(r["status"] == "OK" for r in symbol_results) == 0:
        raise SystemExit("No usable historical stock data; study cannot be evaluated")


if __name__ == "__main__":
    main()
