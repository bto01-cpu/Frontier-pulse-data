# CLAUDE.md — Frontier Pulse data

Public half of Frontier Pulse. The app, its prompts and all personal or AI-written data live in
the app's repo, bto01-cpu/Frontier-pulse (see its CLAUDE.md for every product decision).

- Only free, keyless market data jobs belong here (yfinance, CNN Fear & Greed, CoinMarketCap, Nasdaq Trader's symbol directory for Search).
  They run often, and Actions minutes are free only for public repos. Never add the watchlist,
  dives, trade plans, digest, Radar, algo files or Claude prompts to this repo.
- `scripts/app_lists.py` reads the watchlist and Radar picks from the app's repo (symbols only)
  with `MAIN_REPO_TOKEN` (fine-grained, Frontier-pulse only, Contents: Read-only) or the
  workflow's own token while that repo is public.
- yfinance is unofficial: if Yahoo changes something, fix the script.
- `LICENSE` is "All rights reserved". Keep it.
