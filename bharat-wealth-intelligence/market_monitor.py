"""Scheduled 15-minute research monitor for Nifty 50 + Nifty Next 50.

Uses Yahoo Finance via yfinance as an unofficial indicative feed. This is NOT
an exchange-authorised live feed, not execution-grade, and not a recommendation.
Emails are sent only to the address configured in BWI_ALERT_TO.
"""
from __future__ import annotations

import json
import os
import smtplib
import ssl
from datetime import datetime, timezone, date
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from stock_universe import load_universe

IST = ZoneInfo("Asia/Kolkata")
MAX_BAR_AGE_MINUTES = 25
BATCH_SIZE = 20
STATE_FILE = Path(".bwi_state/alert_state.json")
# NSE 2026 equity holidays, cross-checked against the published exchange list.
# Update this file from both exchanges' official calendars when the new year is published.
HOLIDAYS_2026 = {
    "2026-01-15", "2026-01-26", "2026-03-03", "2026-03-26",
    "2026-03-31", "2026-04-03", "2026-04-14", "2026-05-01",
    "2026-05-28", "2026-06-26", "2026-09-14", "2026-10-02",
    "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
}
EXCHANGE_SOURCES = {
    "NSE_market_timings": "https://www.nseindia.com/resources/exchange-communication-holidays",
    "NSE_market_data": "https://www.nseindia.com/market-data",
    "NSE_data_policy": "https://www.nseindia.com/static/market-data/nse-data-policy",
    "BSE_market_data": "https://marketdata.bseindia.com/",
    "BSE_SENSEX_constituents": "https://www.bseindices.com/constituents/code/16",
    "BSE_website": "https://www.bseindia.com/",
}


def in_regular_session(now: datetime) -> bool:
    local = now.astimezone(IST)
    if local.weekday() >= 5:
        return False
    if local.date().isoformat() in HOLIDAYS_2026:
        return False
    if local.date().year != 2026:
        return False  # fail closed until the new official holiday calendar is reviewed
    minute = local.hour * 60 + local.minute
    return 9 * 60 + 15 <= minute <= 15 * 60 + 30


def get_frame(data: pd.DataFrame, ticker: str) -> pd.DataFrame:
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


def evaluate(frame: pd.DataFrame, *, max_bar_age_minutes: int = MAX_BAR_AGE_MINUTES, use_latest_bar: bool = False) -> dict:
    needed = {"Close", "High", "Low", "Volume"}
    if frame.empty or not needed.issubset(frame.columns):
        return {"status": "NO_DATA"}
    x = frame.copy().dropna(subset=["Close", "High", "Low"])
    if len(x) < 60:
        return {"status": "INSUFFICIENT_HISTORY"}
    close = x["Close"].astype(float)
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rsi = 100 - (100 / (1 + gain / loss.replace(0, float("nan"))))
    vol_avg = x["Volume"].rolling(20).mean().shift(1)
    vol_ratio = x["Volume"] / vol_avg.replace(0, float("nan"))
    # Use the last completed 15-minute candle, not the still-forming candle.
    idx = -1 if use_latest_bar else -2
    if len(x) < 62:
        return {"status": "INSUFFICIENT_HISTORY"}
    stamp = x.index[idx].to_pydatetime()
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=IST)
    age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()/60
    if age < -2 or age > max_bar_age_minutes:
        return {"status": "STALE", "bar_time_ist": stamp.astimezone(IST).isoformat(), "age_minutes": round(age,1)}
    crossed = close.iloc[idx] > ema20.iloc[idx] and close.iloc[idx-1] <= ema20.iloc[idx-1]
    conditions = {
        "close_crossed_above_ema20": bool(crossed),
        "ema20_above_ema50": bool(ema20.iloc[idx] > ema50.iloc[idx]),
        "rsi14_between_50_and_70": bool(pd.notna(rsi.iloc[idx]) and 50 <= rsi.iloc[idx] <= 70),
        "volume_at_least_1_2x_average": bool(pd.notna(vol_ratio.iloc[idx]) and vol_ratio.iloc[idx] >= 1.2),
    }
    return {
        "status": "FRESH",
        "bar_time_ist": stamp.astimezone(IST).isoformat(),
        "age_minutes": round(age,1),
        "last_close": round(float(close.iloc[idx]),2),
        "rsi14": round(float(rsi.iloc[idx]),2) if pd.notna(rsi.iloc[idx]) else None,
        "volume_ratio": round(float(vol_ratio.iloc[idx]),2) if pd.notna(vol_ratio.iloc[idx]) else None,
        "watch_condition": all(conditions.values()),
        "conditions": conditions,
    }


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def send_email(subject: str, body: str) -> bool:
    sender = os.getenv("BWI_GMAIL_ADDRESS")
    password = os.getenv("BWI_GMAIL_APP_PASSWORD")
    recipient = os.getenv("BWI_ALERT_TO")
    if not all([sender, password, recipient]):
        print("EMAIL_NOT_CONFIGURED: add BWI_GMAIL_ADDRESS, BWI_GMAIL_APP_PASSWORD and BWI_ALERT_TO GitHub Actions secrets.")
        return False
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    context = ssl.create_default_context()
    failures = []
    # Try Gmail's implicit-TLS submission first, then STARTTLS as a fallback.
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=30) as smtp:
            smtp.login(sender, password)
            smtp.send_message(msg)
        print("EMAIL_TRANSPORT: SMTP_SSL_465")
        return True
    except (OSError, smtplib.SMTPException) as exc:
        failures.append(f"SMTP_SSL_465: {type(exc).__name__}: {str(exc)[:180]}")
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
            smtp.login(sender, password)
            smtp.send_message(msg)
        print("EMAIL_TRANSPORT: STARTTLS_587")
        return True
    except (OSError, smtplib.SMTPException) as exc:
        failures.append(f"STARTTLS_587: {type(exc).__name__}: {str(exc)[:180]}")
    raise RuntimeError("Gmail email submission failed using both supported transports: " + " | ".join(failures))


def main() -> None:
    now = datetime.now(IST)
    if not in_regular_session(now):
        print(json.dumps({"status":"OUTSIDE_REGULAR_MARKET_SESSION","checked_at_ist":now.isoformat()}))
        return
    records, counts, universe_meta = load_universe()
    rows = []
    for offset in range(0, len(records), BATCH_SIZE):
        batch = records[offset:offset+BATCH_SIZE]
        tickers = [r["yahoo_ticker"] for r in batch]
        try:
            data = yf.download(
                tickers=tickers, period="5d", interval="15m",
                auto_adjust=False, progress=False, threads=False, timeout=35,
                group_by="ticker",
            )
            for item in batch:
                result = evaluate(get_frame(data,item["yahoo_ticker"]))
                rows.append({**item,**result})
        except Exception as exc:
            rows.extend({**item,"status":"BATCH_ERROR","error":str(exc)[:200]} for item in batch)

    state = read_state()
    alerts = []
    today = now.date().isoformat()
    for row in rows:
        if row.get("watch_condition"):
            key = row["symbol"]
            # One email per symbol per trading day; no repetitive 15-minute spam.
            if state.get(key) != today:
                alerts.append(row)
    fresh = sum(r["status"]=="FRESH" for r in rows)
    stale = sum(r["status"]=="STALE" for r in rows)
    errors = sum(r["status"] in {"BATCH_ERROR","NO_DATA"} for r in rows)
    report = {
        "checked_at_ist": now.isoformat(),
        "session": "NSE/BSE regular equity session",
        "price_feed": "Yahoo Finance unofficial yfinance interface (indicative only)",
        "universe": universe_meta,
        "constituent_counts": counts,
        "symbols_scanned": len(rows),
        "fresh": fresh,
        "stale": stale,
        "errors_or_missing": errors,
        "watch_alerts": len(alerts),
        "email_configured": all([os.getenv("BWI_GMAIL_ADDRESS"), os.getenv("BWI_GMAIL_APP_PASSWORD"), os.getenv("BWI_ALERT_TO")]),
        "email_delivery": "READY" if all([os.getenv("BWI_GMAIL_ADDRESS"), os.getenv("BWI_GMAIL_APP_PASSWORD"), os.getenv("BWI_ALERT_TO")]) else "NOT_CONFIGURED",
        "watch_rule": "15m close crosses above EMA20; EMA20 > EMA50; RSI14 50-70; volume >= 1.2x prior 20-bar average",
        "classification": "RESEARCH WATCH CONDITION ONLY - NOT BUY/SELL ADVICE",
        "official_exchange_sources": EXCHANGE_SOURCES,
        "results": rows,
    }
    print(json.dumps(report,indent=2))
    if alerts:
        lines = [
            "Bharat Wealth Intelligence — research watch-condition alert",
            f"Checked: {now.strftime('%d-%b-%Y %H:%M:%S IST')}",
            "IMPORTANT: This is a research condition, not a BUY/SELL recommendation.",
            "Prices are from an unofficial Yahoo Finance interface, not an official exchange feed.",
            "Verify the quote independently on NSE/BSE before acting. No trade is placed.",
            "",
        ]
        for r in alerts:
            lines.append(
                f"{r['symbol']} ({r['index']}): indicative close ₹{r.get('last_close')} | "
                f"RSI {r.get('rsi14')} | volume ratio {r.get('volume_ratio')} | "
                f"15m candle {r.get('bar_time_ist')}"
            )
        lines += ["","Exchange checks:",EXCHANGE_SOURCES["NSE_market_data"],EXCHANGE_SOURCES["BSE_website"]]
        sent=send_email(f"BWI research watch alert: {len(alerts)} stock(s)", "\n".join(lines))
        print("EMAIL_SENT" if sent else "EMAIL_PENDING_CONFIGURATION")
        if sent:
            for row in alerts:
                state[row["symbol"]] = today
    write_state(state)


if __name__ == "__main__":
    main()
