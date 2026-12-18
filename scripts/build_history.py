#!/usr/bin/env python3
"""Build data/history/SYM.json: about a year of finished daily bars per symbol.

Runs in the hourly "Market map data" Action (yfinance, no key). The app combines these
with a live Finnhub quote for today, so the home screen and most ticker pages need no
Twelve Data calls (free tier: 8 a minute), which keeps new tickers fast.

Symbols: the market tiles, the app's watchlist, today's Radar picks (app_lists.py), the suggested list and
every symbol on the market map. Today's unfinished bar is left out, so each file changes
about once a day. Only changed files are written.

    python scripts/build_history.py
"""
import json
import sys
import math
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_lists  # noqa: E402  (watchlist + Radar picks from the app's repo)

OUT = ROOT / "data" / "history"
BARS = 260
TILES = ["SPY", "QQQ", "DIA", "BTC"]
SUGGESTED = ["NVDA", "AMD", "PLTR", "TSLA", "IONQ", "RKLB", "CRSP", "COIN", "MSTR", "ARKK", "BTC", "ETH", "SOL"]
ET = ZoneInfo("America/New_York")


def symbols():
    """Returns {app symbol: yahoo symbol}."""
    out = {}
    u = json.loads((ROOT / "data" / "heatmap-universe.json").read_text())
    for m in u["maps"]:
        for g in m["groups"]:
            for i in g["items"]:
                s, y = (i, i) if isinstance(i, str) else (i["s"], i.get("y", i["s"]))
                out[s] = y
    crypto = {s for s, y in out.items() if y.endswith("-USD")}
    extra = list(TILES) + SUGGESTED
    extra += app_lists.watchlist() + app_lists.radar_picks()
    known_crypto = crypto | {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "DOT", "LTC", "BNB", "SUI"}
    for s in extra:
        s = str(s).upper()
        if s and s not in out:
            out[s] = f"{s}-USD" if s in known_crypto else s.replace(".", "-")
    return out


def num(x, nd=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(x):
        return None
    return round(x, nd) if abs(x) < 1000 else round(x, 2)


def main():
    import yfinance as yf  # imported here so the helpers above are testable without it

    syms = symbols()
    ysyms = sorted(set(syms.values()))
    data = yf.download(ysyms, period="15mo", interval="1d", auto_adjust=True, group_by="ticker",
                       progress=False, threads=True)
    now_et = datetime.now(ET)
    today_et = now_et.strftime("%Y-%m-%d")
    stock_day_done = (now_et.hour, now_et.minute) >= (16, 20)
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    OUT.mkdir(parents=True, exist_ok=True)
    written = 0
    for s, y in syms.items():
        try:
            df = data[y] if len(ysyms) > 1 else data
        except KeyError:
            continue
        df = df.dropna(subset=["Close"])
        crypto = y.endswith("-USD")
        rows = []
        for idx, r in df.iterrows():
            d = idx.strftime("%Y-%m-%d")
            if crypto and d >= today_utc:
                continue  # unfinished crypto day (UTC)
            if not crypto and d == today_et and not stock_day_done:
                continue  # today's session still running
            c = num(r["Close"])
            if c is None:
                continue
            rows.append([d, num(r["Open"]), num(r["High"]), num(r["Low"]), c, int(r["Volume"]) if not math.isnan(r["Volume"]) else 0])
        rows = rows[-BARS:]
        if len(rows) < 30:
            continue
        doc = {"symbol": s, "source": "Yahoo Finance via yfinance", "bars": rows}
        path = OUT / f"{s.replace('/', '-')}.json"
        text = json.dumps(doc, separators=(",", ":"))
        if path.exists() and path.read_text() == text:
            continue
        path.write_text(text)
        written += 1
    print(f"history: {len(syms)} symbols, {written} files updated")


if __name__ == "__main__":
    main()
