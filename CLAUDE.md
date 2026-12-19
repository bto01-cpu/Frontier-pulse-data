# CLAUDE.md — Frontier Pulse data

Public half of Frontier Pulse. The app, its prompts and all personal or AI-written data live in
the app's repo, bto01-cpu/Frontier-pulse (see its CLAUDE.md for every product decision).

- Only free, keyless market data jobs belong here (yfinance, CNN Fear & Greed, CoinMarketCap, Nasdaq Trader's symbol directory for Search, Yahoo option chains for Frontier Plays).
  They run often, and Actions minutes are free only for public repos. Never add the watchlist,
  dives, trade plans, digest, Radar, algo files or Claude prompts to this repo.
- `scripts/app_lists.py` reads the watchlist and Radar picks from the app's repo (symbols only)
  with `MAIN_REPO_TOKEN` (fine-grained, Frontier-pulse only, Contents: Read-only) or the
  workflow's own token while that repo is public.
- **Frontier Plays** (app page `#/plays`): `setups.yml` → `scripts/build_setups.py` (weekdays 5:41 AM ET and
  Sunday afternoon) screens `data/plays-universe.json` (US disruptive tech, no crypto) plus the watchlist, Radar and
  current plays into `data/setups.json`, which the app repo's Claude plays tasks read (Claude's sandbox can't reach
  Yahoo). `options.yml` → `scripts/build_options.py` fills `data/options.json` (strikes, premiums, chances, profit;
  `scripts/optmath.py`) for the option plays in the app's `data/plays.json`: covered calls / cash-secured puts every
  30 min in market hours, LEAPS and straddles/strangles after the close. Only symbols and play settings are read
  from the app's repo; only computed numbers are written here.
- yfinance is unofficial: if Yahoo changes something, fix the script.
- `LICENSE` is "All rights reserved". Keep it.
