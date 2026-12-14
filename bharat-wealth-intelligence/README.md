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
