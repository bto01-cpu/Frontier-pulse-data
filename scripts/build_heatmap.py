#!/usr/bin/env python3
"""Build data/heatmap.json for the Market map page.

Runs in a GitHub Action every hour (see .github/workflows/heatmap.yml), so the
phone never has to download 100+ prices itself. Uses Yahoo Finance via the
free `yfinance` package — no API key.

    python scripts/build_heatmap.py            # real data (needs internet + yfinance)
    python scripts/build_heatmap.py --sample   # offline sample data, clearly marked
"""
import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIVERSE = ROOT / "data" / "heatmap-universe.json"
OUT = ROOT / "data" / "heatmap.json"
PERIODS = ["1D", "1W", "1M", "YTD", "1Y"]


def load_universe():
    u = json.loads(UNIVERSE.read_text())
    for m in u["maps"]:
        for g in m["groups"]:
            g["items"] = [i if isinstance(i, dict) else {"s": i} for i in g["items"]]
            for i in g["items"]:
                i.setdefault("y", i["s"])
    return u


def pct(a, b):
    if a is None or b is None or b == 0 or (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        return None
    return round((a / b - 1) * 100, 2)


def changes_from_closes(closes):
    """closes: pandas Series indexed by date, oldest → newest. Returns {period: % change}."""
    closes = closes.dropna()
    if len(closes) < 2:
        return {}
    last_date = closes.index[-1]
    last = float(closes.iloc[-1])

    def close_on_or_before(d):
        s = closes[closes.index <= d]
        return float(s.iloc[-1]) if len(s) else None

    year_start = closes.index[-1].replace(month=1, day=1)
    prev_year = closes[closes.index < year_start]
    return {
        "1D": pct(last, float(closes.iloc[-2])),
        "1W": pct(last, close_on_or_before(last_date - timedelta(days=7))),
        "1M": pct(last, close_on_or_before(last_date - timedelta(days=30))),
        "YTD": pct(last, float(prev_year.iloc[-1]) if len(prev_year) else None),
        "1Y": pct(last, close_on_or_before(last_date - timedelta(days=365))),
    }


def build_real(universe):
    import yfinance as yf  # imported here so --sample works without it

    ysyms = sorted({i["y"] for m in universe["maps"] for g in m["groups"] for i in g["items"]})
    data = yf.download(ysyms, period="2y", interval="1d", auto_adjust=True, group_by="ticker",
                       threads=True, progress=False)
    caps, names, ch = {}, {}, {}
    for y in ysyms:
        try:
            closes = data[y]["Close"] if len(ysyms) > 1 else data["Close"]
            closes.index = closes.index.tz_localize(None) if closes.index.tz is not None else closes.index
            ch[y] = changes_from_closes(closes)
        except Exception as e:  # one bad symbol shouldn't sink the whole map
            print(f"price data failed for {y}: {e}")
            ch[y] = {}
        caps[y] = market_cap(yf, y)
    # Yahoo often has no market cap for coins (every crypto tile came out 0, which shrank BTC to a
    # sliver). Fill the gaps from CoinGecko's free, keyless markets list (one call).
    missing = [y for y in ysyms if y.endswith("-USD") and not caps.get(y)]
    if missing:
        cg = coingecko_caps()
        for y in missing:
            caps[y] = cg.get(y[:-4].lower(), 0.0)
    return caps, ch


def market_cap(yf, y):
    t = yf.Ticker(y)
    for get in (lambda: t.fast_info["marketCap"], lambda: t.info.get("marketCap")):
        try:
            v = float(get() or 0)
            if v > 0:
                return v
        except Exception:
            pass
    return 0.0


def coingecko_caps():
    """symbol (lower case) -> market cap in USD for the top 250 coins; the biggest coin wins a shared symbol."""
    import urllib.request
    url = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page=1"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "frontier-pulse-data", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rows = json.load(r)
    except Exception as e:
        print(f"CoinGecko caps failed: {e}")
        return {}
    out = {}
    for row in rows:
        sym = str(row.get("symbol", "")).lower()
        if sym and sym not in out and row.get("market_cap"):
            out[sym] = float(row["market_cap"])
    return out


def build_sample(universe):
    """Offline sample: rough sizes, random but plausible moves. Marked sample in the output."""
    rough = {"NVDA": 4.4e12, "MSFT": 3.8e12, "AAPL": 3.9e12, "GOOGL": 3.5e12, "AMZN": 2.4e12, "META": 1.7e12,
             "AVGO": 1.6e12, "TSLA": 1.4e12, "TSM": 1.5e12, "BRK-B": 1.0e12, "JPM": 0.85e12, "LLY": 0.9e12,
             "V": 0.68e12, "WMT": 0.85e12, "ORCL": 0.6e12, "MA": 0.52e12, "XOM": 0.48e12, "NFLX": 0.45e12,
             "COST": 0.42e12, "PLTR": 0.42e12, "BTC-USD": 1.9e12, "ETH-USD": 0.42e12, "XRP-USD": 0.13e12,
             "BNB-USD": 0.12e12, "SOL-USD": 0.1e12}
    rnd = random.Random(42)
    caps, ch = {}, {}
    for m in universe["maps"]:
        for g in m["groups"]:
            for i in g["items"]:
                y = i["y"]
                if y in caps:
                    continue
                small = m["id"] == "frontier" and g["name"] in ("Space", "Quantum", "Gene editing")
                caps[y] = rough.get(y, rnd.uniform(5e9, 4e10) if small else rnd.uniform(6e10, 3.5e11))
                vol = 2.5 if (m["id"] == "crypto" or small) else 1.0
                d = rnd.gauss(0.1, 1.4 * vol)
                ch[y] = {"1D": round(d, 2), "1W": round(rnd.gauss(0.3, 3 * vol), 2), "1M": round(rnd.gauss(1, 6 * vol), 2),
                         "YTD": round(rnd.gauss(8, 18 * vol), 2), "1Y": round(rnd.gauss(12, 25 * vol), 2)}
    return caps, ch


def assemble(universe, caps, ch, sample):
    maps = []
    for m in universe["maps"]:
        groups = []
        for g in m["groups"]:
            items = [{"s": i["s"], "cap": caps.get(i["y"], 0), "ch": ch.get(i["y"], {})} for i in g["items"]]
            groups.append({"name": g["name"], "items": items})
        out = {"id": m["id"], "name": m["name"], "groups": groups}
        for k in ("minGroupShare", "maxGroupShare"):
            if m.get(k):
                out[k] = m[k]
        maps.append(out)
    return {"sample": sample, "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "periods": PERIODS, "maps": maps}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="write offline sample data")
    args = ap.parse_args()
    universe = load_universe()
    caps, ch = build_sample(universe) if args.sample else build_real(universe)
    OUT.write_text(json.dumps(assemble(universe, caps, ch, args.sample), separators=(",", ":")) + "\n")
    n = sum(len(g["items"]) for m in universe["maps"] for g in m["groups"])
    print(f"wrote {OUT.relative_to(ROOT)} ({n} tiles, sample={args.sample})")


if __name__ == "__main__":
    main()
