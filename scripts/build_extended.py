#!/usr/bin/env python3
"""Build data/extended.json: pre-market and after-hours prices for US stocks.

The app's live sources only cover regular hours on their free plans, so this runs in
.github/workflows/extended.yml every ~15 minutes during the extended sessions
(pre-market 4:00–9:30 AM ET, after hours 4:00–8:00 PM ET) and once more after 8 PM.
Source: Yahoo Finance via yfinance (5-minute bars with prepost=True), free.

Per symbol: the last regular-session close (and its date/time) plus, when there is one, the
latest extended-hours price, its time, its change from that close and which session it was
("post" = after hours, "pre" = pre-market). Crypto trades around the clock and is skipped.

Symbols: market tiles, the app's watchlist, today's Radar picks (app_lists.py) and the suggested list.

    python scripts/build_extended.py
"""
import json
import math
import sys
from datetime import datetime, time as dtime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "extended.json"
ET = ZoneInfo("America/New_York")
OPEN, CLOSE = dtime(9, 30), dtime(16, 0)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_history import TILES, SUGGESTED  # noqa: E402
import app_lists  # noqa: E402

CRYPTO = {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "DOT", "LTC", "BNB", "SUI"}


def symbols():
    out = list(TILES) + SUGGESTED
    out += app_lists.watchlist() + app_lists.radar_picks()
    seen, res = set(), []
    for s in out:
        s = str(s).upper()
        if s and s not in seen and s not in CRYPTO:
            seen.add(s)
            res.append(s)
    return res


def summarize(df):
    """df: 5-minute bars (index = timestamps, column 'Close'), regular and extended hours.
    Returns {close, closeAt, ext?, extAt?, extPct?, session?} or None."""
    if df is None or len(df) == 0:
        return None
    rows = []
    for idx, c in df["Close"].items():
        try:
            c = float(c)
        except (TypeError, ValueError):
            continue
        if math.isnan(c) or c <= 0:
            continue
        t = idx.tz_convert(ET) if getattr(idx, "tzinfo", None) else idx.tz_localize("UTC").tz_convert(ET)
        rows.append((t, c))
    if not rows:
        return None
    regular = [(t, c) for t, c in rows if OPEN <= t.time() < CLOSE]
    if not regular:
        return None
    last_reg_t, last_reg_c = regular[-1]
    out = {"close": round(last_reg_c, 4), "closeAt": last_reg_t.replace(hour=16, minute=0).isoformat()}
    t, c = rows[-1]
    if t > last_reg_t and not (OPEN <= t.time() < CLOSE):
        session = "post" if (t.date() == last_reg_t.date() and t.time() >= CLOSE) else "pre"
        # A pre-market price only counts on the trading day after that close (not a stale one).
        out.update({"ext": round(c, 4), "extAt": t.isoformat(), "extPct": round((c / last_reg_c - 1) * 100, 2), "session": session})
    return out


def main():
    import yfinance as yf

    syms = symbols()
    ysyms = [s.replace(".", "-") for s in syms]
    data = yf.download(ysyms, period="5d", interval="5m", prepost=True, auto_adjust=False,
                       group_by="ticker", progress=False, threads=True)
    quotes = {}
    for s, y in zip(syms, ysyms):
        try:
            df = data[y] if len(ysyms) > 1 else data
            q = summarize(df.dropna(subset=["Close"]))
        except Exception as e:  # noqa: BLE001
            print(f"extended: {s} skipped ({e})")
            continue
        if q:
            quotes[s] = q
    doc = {"source": "Yahoo Finance via yfinance", "quotes": quotes}
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get("quotes") == quotes:
        print("extended: unchanged")
        return
    doc["asOf"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"extended: {len(quotes)} symbols, {sum(1 for q in quotes.values() if 'ext' in q)} with extended-hours prices")


if __name__ == "__main__":
    main()
