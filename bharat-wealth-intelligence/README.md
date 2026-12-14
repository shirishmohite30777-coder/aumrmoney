# Bharat Wealth Intelligence — backend probe

This is the first backend milestone: verify whether Yahoo Finance returns usable five-minute candles for the Nifty 50 and Nifty Next 50 index tickers.

- It generates **no BUY/SELL recommendations**.
- It rejects data older than 20 minutes as stale.
- It prints timestamped JSON results for inspection.
- Yahoo Finance access through `yfinance` is unofficial and subject to Yahoo's terms and limitations. This probe is not an exchange-authorised feed and must not be treated as an execution-grade or client-facing commercial data service.
- A successful GitHub Actions run proves only that the probe executed; it does not prove continuous availability or suitability for investment decisions.

Next milestones, only after this probe works: validate constituent universe, add transparent research indicators and risk controls, then configure email alerts after the recipient and secure credentials are confirmed.
