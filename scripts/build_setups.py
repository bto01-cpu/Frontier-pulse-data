#!/usr/bin/env python3
"""Build data/setups.json: the numbers Frontier Plays starts from (yfinance, no key).

Runs each weekday before the open (.github/workflows/setups.yml). For every stock in
data/plays-universe.json, plus the app's watchlist, today's Radar picks and the current
plays, it works out trend, momentum, breakout, pullback, volume, beta to QQQ, short
interest, the next earnings date and the ~30-day implied volatility, then lists the best
candidates for each play. The Claude tasks in the app's repo (docs/plays-task-prompt.md)
read this file, research the candidates and write data/plays.json there. Claude can't reach
Yahoo from its sandbox, so everything it needs from Yahoo has to be in here.

    python scripts/build_setups.py            # full run
    python scripts/build_setups.py --no-info  # skip per-stock info and options (fast test)
"""
import json
import math
import sys
import time
from datetime import datetime, timezone, date
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_lists  # noqa: E402
import optmath  # noqa: E402

OUT = ROOT / "data" / "setups.json"
ET = ZoneInfo("America/New_York")
BENCH = "QQQ"
TOP = 10


# ---------- pure helpers (tested in tests/test_setups.py) ----------
def sma(xs, n):
    return sum(xs[-n:]) / n if len(xs) >= n else None


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def atr(bars, n=14):
    if len(bars) <= n:
        return None
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i][2], bars[i][3], bars[i - 1][4]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    a = sum(trs[:n]) / n
    for t in trs[n:]:
        a = (a * (n - 1) + t) / n
    return a


def ret(closes, n):
    if len(closes) <= n or not closes[-n - 1]:
        return None
    return (closes[-1] / closes[-n - 1] - 1) * 100


def beta_corr(bars, bench_bars, n=250):
    """Beta and correlation of daily returns on shared dates (last n)."""
    a = {b[0]: b[4] for b in bars}
    m = {b[0]: b[4] for b in bench_bars}
    days = sorted(set(a) & set(m))[-(n + 1):]
    if len(days) < 61:
        return None, None
    ra = [a[days[i]] / a[days[i - 1]] - 1 for i in range(1, len(days))]
    rm = [m[days[i]] / m[days[i - 1]] - 1 for i in range(1, len(days))]
    k = len(ra)
    ma, mm = sum(ra) / k, sum(rm) / k
    cov = sum((x - ma) * (y - mm) for x, y in zip(ra, rm)) / k
    va = sum((x - ma) ** 2 for x in ra) / k
    vm = sum((y - mm) ** 2 for y in rm) / k
    if vm == 0 or va == 0:
        return None, None
    return cov / vm, cov / math.sqrt(va * vm)


def rd(x, nd=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, nd)


def metrics(bars, bench_bars=None):
    """bars: [[date, open, high, low, close, volume], ...] oldest first, finished days only."""
    if len(bars) < 60:
        return None
    c = [b[4] for b in bars]
    v = [b[5] or 0 for b in bars]
    px = c[-1]
    prior = bars[:-1]
    hi55 = max(b[2] for b in prior[-55:])
    hi20 = max(b[2] for b in bars[-20:])
    lo20 = min(b[3] for b in bars[-20:])
    a = atr(bars)
    avg50 = sma(v[:-1], 50) if len(v) > 50 else sma(v, len(v))
    b, corr = beta_corr(bars, bench_bars) if bench_bars else (None, None)
    s20, s50, s200 = sma(c, 20), sma(c, 50), sma(c, 200)
    # Up days in a row and the last close vs the 55-day high (breakouts): how many of the
    # last 3 closes were above the high that stood before them.
    broke = sum(1 for i in range(1, 4) if len(bars) > 60 and bars[-i][4] > max(x[2] for x in bars[-i - 55:-i]))
    return {
        "date": bars[-1][0], "price": rd(px), "r1": rd(ret(c, 1)), "r5": rd(ret(c, 5)), "r20": rd(ret(c, 20)),
        "r60": rd(ret(c, 60)), "r120": rd(ret(c, 120)),
        "volRatio": rd(v[-1] / avg50, 2) if avg50 else None, "avgVol": int(avg50) if avg50 else None,
        "sma20": rd(s20), "sma50": rd(s50), "sma200": rd(s200),
        "rsi": rd(rsi(c), 1), "atr": rd(a), "atrPct": rd(a / px * 100) if a else None,
        "hi55": rd(hi55), "distHi55": rd((px / hi55 - 1) * 100), "brokeOut": broke,
        "hi52": rd(max(x[2] for x in bars[-252:])), "lo52": rd(min(x[3] for x in bars[-252:])),
        "support": rd(lo20), "resistance": rd(max(hi20, hi55)), "range20": rd((hi20 - lo20) / px * 100),
        "beta": rd(b), "corr": rd(corr),
    }


def screens(rows, today):
    """rows: {sym: metrics + info}. Returns ranked candidate lists for each play."""
    def ok(m, *keys):
        return all(m.get(k) is not None for k in keys)

    def top(items, key, n=TOP):
        return [s for s, _ in sorted(items, key=key, reverse=True)[:n]]

    st = {s: m for s, m in rows.items() if not m.get("etf")}
    mom = [(s, m) for s, m in st.items() if ok(m, "r20", "sma20", "sma50") and m["r20"] >= 8
           and m["price"] > m["sma20"] > m["sma50"]]
    brk = [(s, m) for s, m in st.items() if ok(m, "distHi55", "range20", "sma50")
           and m["price"] > m["sma50"] and (m["brokeOut"] >= 1 or (m["distHi55"] >= -4 and m["range20"] <= 18))]
    dip = [(s, m) for s, m in st.items() if ok(m, "sma200", "rsi", "r5", "sma50")
           and m["price"] > m["sma200"] and (m["rsi"] <= 40 or m["price"] <= m["sma50"] * 0.95) and m["r5"] < 0]
    sq = [(s, m) for s, m in st.items() if (m.get("shortPct") or 0) >= 12 or (m.get("shortRatio") or 0) >= 5]
    earn = [(s, m) for s, m in st.items() if m.get("earningsDate") and 0 <= days_until(m["earningsDate"], today) <= 14]
    movers = [(s, m) for s, m in st.items() if ok(m, "r1", "volRatio") and m["r1"] >= 5 and m["volRatio"] >= 1.3]
    income = [(s, m) for s, m in st.items() if ok(m, "iv30", "sma200") and (m.get("mktCap") or 0) >= 5e9
              and 0.30 <= m["iv30"] <= 1.0 and m["price"] >= m["sma200"] * 0.95]
    leaps = [(s, m) for s, m in rows.items() if ok(m, "sma200", "r120") and ((m.get("mktCap") or 0) >= 2e10 or m.get("etf"))
             and m["price"] > m["sma200"]]
    vol = [(s, m) for s, m in st.items() if m.get("earningsDate") and 3 <= days_until(m["earningsDate"], today) <= 35
           and m.get("iv30")]
    return {
        "momentum": top(mom, lambda x: x[1]["r20"] * min(x[1]["volRatio"] or 1, 3) ** 0.5),
        "breakout": top(brk, lambda x: (x[1]["brokeOut"], x[1]["distHi55"], x[1]["volRatio"] or 0)),
        "meanReversion": top(dip, lambda x: -(x[1]["rsi"])),
        "squeeze": top(sq, lambda x: (x[1].get("shortPct") or 0) + (x[1]["r5"] or 0) / 2),
        "earnings": sorted([s for s, _ in earn], key=lambda s: st[s]["earningsDate"])[:15],
        "sympathy": top(movers, lambda x: x[1]["r1"]),
        "income": top(income, lambda x: x[1]["iv30"]),
        "leaps": top(leaps, lambda x: x[1]["r120"]),
        "volatility": sorted([s for s, _ in vol], key=lambda s: st[s]["earningsDate"])[:10],
    }


def days_until(d, today):
    try:
        return (date.fromisoformat(d) - date.fromisoformat(today)).days
    except (TypeError, ValueError):
        return 9999


# ---------- Yahoo ----------
def universe():
    u = json.loads((ROOT / "data" / "plays-universe.json").read_text())
    theme = {}
    for name, syms in u["themes"].items():
        for s in syms:
            theme.setdefault(s, name)
    etfs = list(u.get("etfs", {}).get("list", []))
    extra = app_lists.watchlist() + app_lists.radar_picks() + app_lists.plays_symbols()
    crypto = {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "DOT", "LTC", "BNB", "SUI"}
    for s in extra:
        if s not in theme and s not in etfs and s not in crypto and "-" not in s and "/" not in s:
            theme[s] = "Watchlist & Radar"
    return theme, etfs


def frame_to_bars(df):
    rows = []
    for idx, r in df.dropna(subset=["Close"]).iterrows():
        try:
            rows.append([idx.strftime("%Y-%m-%d"), float(r["Open"]), float(r["High"]), float(r["Low"]),
                         float(r["Close"]), int(r["Volume"]) if not math.isnan(r["Volume"]) else 0])
        except (TypeError, ValueError):
            continue
    return rows


def info_for(t):
    i = t.info or {}
    ed = None
    for k in ("earningsTimestampStart", "earningsTimestamp"):
        if i.get(k):
            ed = datetime.fromtimestamp(i[k], ET).strftime("%Y-%m-%d")
            break
    sp = i.get("shortPercentOfFloat")
    return {
        "name": i.get("shortName") or i.get("longName"),
        "mktCap": i.get("marketCap"),
        "shortPct": rd(sp * 100, 1) if isinstance(sp, (int, float)) else None,
        "shortRatio": rd(i.get("shortRatio"), 1) if isinstance(i.get("shortRatio"), (int, float)) else None,
        "earningsDate": ed,
        "industry": i.get("industry"),
    }


def iv30(t, px, today):
    """At-the-money implied volatility of the expiry nearest 30 days out."""
    exps = list(t.options or [])
    e = optmath.pick_expiry(exps, today, 30, min_dte=7)
    if not e:
        return None
    ch = t.option_chain(e)
    ivs = []
    for df in (ch.calls, ch.puts):
        df = df.dropna(subset=["strike", "impliedVolatility"])
        if df.empty:
            continue
        r = df.iloc[(df["strike"] - px).abs().argsort()[:1]]
        v = float(r["impliedVolatility"].iloc[0])
        if 0.03 < v < 5:
            ivs.append(v)
    return rd(sum(ivs) / len(ivs), 3) if ivs else None


def main():
    import yfinance as yf

    fast = "--no-info" in sys.argv
    theme, etfs = universe()
    syms = sorted(set(theme) | set(etfs) | {BENCH})
    ysym = {s: s.replace(".", "-") for s in syms}
    data = yf.download([ysym[s] for s in syms], period="15mo", interval="1d", auto_adjust=True,
                       group_by="ticker", progress=False, threads=True)
    now_et = datetime.now(ET)
    today = now_et.strftime("%Y-%m-%d")
    done = (now_et.hour, now_et.minute) >= (16, 20)
    bars = {}
    for s in syms:
        try:
            b = frame_to_bars(data[ysym[s]])
        except KeyError:
            continue
        if b and b[-1][0] == today and not done:
            b = b[:-1]
        if len(b) >= 60:
            bars[s] = b
    bench = bars.get(BENCH)
    rows = {}
    for s, b in bars.items():
        m = metrics(b, bench if s != BENCH else None)
        if not m:
            continue
        m["theme"] = theme.get(s, "ETF")
        if s in etfs or s == BENCH:
            m["etf"] = True
        rows[s] = m
    if not fast:
        for s, m in rows.items():
            t = yf.Ticker(ysym[s])
            try:
                if not m.get("etf"):
                    m.update({k: v for k, v in info_for(t).items() if v is not None})
            except Exception as e:  # noqa: BLE001
                print(f"{s}: info failed: {e}")
            try:
                m["iv30"] = iv30(t, m["price"], today)
            except Exception as e:  # noqa: BLE001
                print(f"{s}: options failed: {e}")
            time.sleep(0.2)
    doc = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asOf": max((m["date"] for m in rows.values()), default=None),
        "source": "Yahoo Finance via yfinance (unofficial, free)",
        "bench": BENCH,
        "_fields": "price/support/resistance $; r1..r120 % change over 1/5/20/60/120 days; volRatio = last day's volume / 50-day average; "
                   "distHi55 % from the 55-day high (brokeOut = closes above it in the last 3 days); range20 = 20-day high-low as % of price; "
                   "atrPct = average daily range %; beta/corr vs QQQ over a year; shortPct = short interest % of float; "
                   "shortRatio = days to cover; iv30 = ~30-day at-the-money implied volatility (0.5 = 50%/yr); mktCap $.",
        "candidates": screens(rows, today),
        "stocks": rows,
    }
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"setups: {len(rows)} symbols; " + ", ".join(f"{k} {len(v)}" for k, v in doc["candidates"].items()))


if __name__ == "__main__":
    main()
