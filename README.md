# Frontier Pulse data

Public market data for the Frontier Pulse app. All of it is built by GitHub Actions from free
sources; nothing here is personal or AI-written.

| File | Built by | How often |
|---|---|---|
| `data/heatmap.json` | `scripts/build_heatmap.py` (Market map data) | hourly |
| `data/history/SYM.json` | `scripts/build_history.py` (Market map data) | hourly |
| `data/sentiment.json` | `scripts/build_sentiment.py` (Fear and greed data) | every 15 min |
| `data/extended.json` | `scripts/build_extended.py` (Extended-hours prices) | every 15 min in pre-market and after hours |
| `data/analysts/SYM.json`, `data/names.json` | `scripts/build_analysts.py` (Analyst data) | weekday mornings |
| `data/tickers.json` | `scripts/build_tickers.py` (Ticker list; Nasdaq Trader symbol directory) | Sundays |

Python tests: `python3 -m unittest discover -s tests -p 'test_*.py'`.

Tickers for the market map: `data/heatmap-universe.json`. The app's watchlist and Radar picks
are read from the app's repo by `scripts/app_lists.py` (repo secret `MAIN_REPO_TOKEN` once that
repo is private).

Third-party data belongs to its owners and is subject to their terms. Not financial advice.

## Licence

All rights reserved. See [LICENSE](LICENSE).
