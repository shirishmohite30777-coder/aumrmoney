# Bharat Wealth Intelligence — backend probe

This is the first backend milestone: verify whether Yahoo Finance returns usable five-minute candles for the Nifty 50 and Nifty Next 50 index tickers.

- It generates **no BUY/SELL recommendations**.
- It rejects data older than 20 minutes as stale.
- It prints timestamped JSON results for inspection.
- Yahoo Finance access through `yfinance` is unofficial and subject to Yahoo's terms and limitations. This probe is not an exchange-authorised feed and must not be treated as an execution-grade or client-facing commercial data service.
- A successful GitHub Actions run proves only that the probe executed; it does not prove continuous availability or suitability for investment decisions.

Next milestones, only after this probe works: validate constituent universe, add transparent research indicators and risk controls, then configure email alerts after the recipient and secure credentials are confirmed.

## Constituent scan milestone

`stock_universe.py` loads the current Nifty 50 and Nifty Next 50 membership from NSE's published CSV files and validates exactly 50 unique symbols per index and 100 unique symbols overall. `stock_probe.py` requests five-minute Yahoo Finance candles in batches of 20 and reports freshness only; it does not create signals or send alerts. The workflow is a manual/push-triggered test, not a scheduled market-hours service. The price source is unofficial and unsuitable for execution-grade or client-facing redistribution without appropriate data rights.

## Market-hours monitoring and email alerts

The scheduled workflow `.github/workflows/bwi-market-hours.yml` is designed to run on weekdays at 09:15 IST and every 15 minutes through 15:30 IST. It checks the 100 NSE index constituents using 15-minute Yahoo Finance candles, evaluates a transparent trend/momentum research condition, and emails a watch-condition report only when a new symbol meets all conditions. It does not place orders or issue a BUY/SELL recommendation.

**Email setup required:** add these GitHub Actions repository secrets before enabling email delivery:
- `BWI_GMAIL_ADDRESS`: Gmail sender address.
- `BWI_GMAIL_APP_PASSWORD`: Gmail App Password (not the normal Gmail password).
- `BWI_ALERT_TO`: recipient address (intended default: `aumrmoney@gmail.com`).

Do not put credentials in source files or chat. Until these secrets are configured, the monitor logs `EMAIL_NOT_CONFIGURED` and does not send email. Gmail App Password availability depends on the Google account's 2-Step Verification/security settings.

**Exchange coverage and data limitations:** NSE's official market timing, holiday, market-data and data-policy pages are linked in the monitor. BSE's official market-data portal is also linked. This version uses Yahoo Finance through the unofficial `yfinance` interface for indicative price candles; it does not scrape or claim to use an official NSE/BSE real-time feed. NSE real-time feeds and BSE data products have subscription/contract terms. A licensed feed/API is required before treating quotes as exchange-authoritative or distributing them commercially.

**Calendar safety:** the current workflow contains the reviewed 2026 equity holiday list and fails closed for 2027 until the new official NSE/BSE calendars are checked. Special sessions such as Muhurat Trading are not auto-enabled. GitHub scheduled workflows can start late or be skipped and are not guaranteed real-time infrastructure.

**Alert logic:** one alert per symbol per trading day; 15-minute close crosses above EMA20, EMA20 > EMA50, RSI14 between 50 and 70, and volume at least 1.2x the prior 20-bar average. The email labels every item as a research watch condition, not advice. No risk sizing, stop-loss, or execution is automated.

The BSE Index Services site also publishes a SENSEX constituents page (`https://www.bseindices.com/constituents/code/16`). This is recorded as an official reference source; the current price scan still covers the NSE Nifty 50 and Nifty Next 50 universe only. BSE-specific constituent scanning and licensed BSE price-feed integration are separate pending work.
