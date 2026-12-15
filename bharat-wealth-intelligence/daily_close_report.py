"""Send a daily after-close research summary for Nifty 50 + Nifty Next 50."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import yfinance as yf

from market_monitor import IST, HOLIDAYS_2026, evaluate, get_frame, send_email
from stock_universe import load_universe

BATCH_SIZE = 20
MAX_CLOSE_BAR_AGE_MINUTES = 180


def main() -> None:
    now = datetime.now(IST)
    if now.year != 2026 or now.weekday() >= 5 or now.date().isoformat() in HOLIDAYS_2026:
        print({"status": "CLOSED_OR_UNSUPPORTED_CALENDAR", "checked_at_ist": now.isoformat()})
        return

    records, counts, universe_meta = load_universe()
    rows = []
    for offset in range(0, len(records), BATCH_SIZE):
        batch = records[offset:offset + BATCH_SIZE]
        tickers = [r["yahoo_ticker"] for r in batch]
        try:
            data = yf.download(
                tickers=tickers, period="5d", interval="15m",
                auto_adjust=False, progress=False, threads=False,
                timeout=35, group_by="ticker",
            )
            for item in batch:
                result = evaluate(
                    get_frame(data, item["yahoo_ticker"]),
                    max_bar_age_minutes=MAX_CLOSE_BAR_AGE_MINUTES,
                    use_latest_bar=True,
                )
                # A closing report must never silently use a previous day's candle.
                candle = result.get("bar_time_ist", "")
                if result.get("status") == "FRESH" and not candle.startswith(now.date().isoformat()):
                    result = {"status": "STALE_OR_NOT_TODAY", "bar_time_ist": candle}
                rows.append({**item, **result})
        except Exception as exc:
            rows.extend({**item, "status": "BATCH_ERROR", "error": str(exc)[:200]} for item in batch)

    fresh = [r for r in rows if r.get("status") == "FRESH"]
    stale = sum(r.get("status") in {"STALE", "STALE_OR_NOT_TODAY"} for r in rows)
    errors = sum(r.get("status") in {"BATCH_ERROR", "NO_DATA", "INSUFFICIENT_HISTORY"} for r in rows)
    qualified = [r for r in fresh if r.get("watch_condition")]
    lines = [
        "BHARAT WEALTH INTELLIGENCE — DAILY MARKET-CLOSE RESEARCH REPORT",
        f"Report generated: {now.strftime('%d-%b-%Y %H:%M:%S IST')}",
        f"Universe: Nifty 50 ({counts.get('NIFTY_50', 0)}) + Nifty Next 50 ({counts.get('NIFTY_NEXT_50', 0)})",
        f"Constituent source: {universe_meta.get('mode')} — {universe_meta.get('source')}",
        "Price feed: Yahoo Finance via yfinance; unofficial and indicative, not an exchange-authorised feed.",
        "",
        f"Stocks checked: {len(rows)} | Fresh same-day candles: {len(fresh)} | Stale/not-today: {stale} | Errors/insufficient data: {errors}",
        f"Stocks meeting all research conditions: {len(qualified)}",
        "",
        "RESEARCH WATCH CONDITION ONLY — NOT BUY/SELL ADVICE.",
        "No profit is assured. No trade is placed. Independently verify prices and disclosures on NSE/BSE.",
        "Conditions: 15m close crosses above EMA20; EMA20 > EMA50; RSI14 50–70; volume >= 1.2x prior 20-bar average.",
        "",
    ]
    if qualified:
        lines.append("QUALIFYING RESEARCH WATCHLIST:")
        for r in qualified:
            lines.append(
                f"{r['symbol']} ({r['index']}) | indicative close ₹{r.get('last_close')} | "
                f"RSI14 {r.get('rsi14')} | volume ratio {r.get('volume_ratio')} | candle {r.get('bar_time_ist')}"
            )
    else:
        lines.append("No stocks met all four research conditions on the latest available same-day candles.")
    lines += [
        "",
        "Data-quality note: symbols without a fresh same-day candle are excluded from the qualifying watchlist.",
        "Exchange verification: https://www.nseindia.com/market-data | https://www.bseindia.com/",
    ]
    sent = send_email(
        f"BWI daily market-close report — {len(qualified)} research watch condition(s)",
        "\n".join(lines),
    )
    print({
        "status": "EMAIL_SENT" if sent else "EMAIL_NOT_CONFIGURED",
        "checked_at_ist": now.isoformat(),
        "symbols_scanned": len(rows),
        "fresh": len(fresh),
        "stale_or_not_today": stale,
        "errors_or_insufficient": errors,
        "watch_alerts": len(qualified),
    })
    if not sent:
        raise SystemExit("Daily close report not sent: SMTP configuration is incomplete.")


if __name__ == "__main__":
    main()
