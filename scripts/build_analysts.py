#!/usr/bin/env python3
"""Build data/analysts/SYM.json: Wall Street's view, for comparison with Claude's rating.

Per stock: consensus rating (1 = Strong Buy … 5 = Strong Sell) and number of analysts, the
average / median / high / low 12-month price target, and the latest call from each major firm
in the last ~120 days (rating, action, price target). Source: Yahoo Finance via yfinance, free.

Runs once each weekday morning in .github/workflows/analysts.yml. Covers the same symbols as
data/history/ (tiles, watchlist, Radar, suggested and market-map stocks); crypto and ETFs are
skipped because they have no analyst coverage. Only changed files are written.

    python scripts/build_analysts.py
"""
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "analysts"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_history import symbols  # noqa: E402  (same symbol list as the price history)
import names as namesmod  # noqa: E402  (short company names for data/names.json)

# Large, widely followed research desks. Calls from other firms still count in the consensus.
MAJOR = [
    "Goldman Sachs", "Morgan Stanley", "JP Morgan", "JPMorgan", "Bank of America", "BofA", "Citigroup", "Citi",
    "Wells Fargo", "UBS", "Barclays", "Deutsche Bank", "Jefferies", "Bernstein", "Evercore", "Wedbush",
    "Mizuho", "Piper Sandler", "Needham", "KeyBanc", "Raymond James", "TD Cowen", "Cowen", "Oppenheimer",
    "Truist", "RBC", "BMO", "Cantor Fitzgerald", "HSBC", "Macquarie", "Stifel", "Baird", "Susquehanna",
    "Loop Capital", "Rosenblatt", "Benchmark", "Citizens", "Melius", "BNP Paribas", "Redburn",
]
ACTIONS = {"up": "Upgrade", "down": "Downgrade", "init": "Initiated", "main": "Maintained", "reit": "Reiterated"}


def num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or x <= 0 else round(x, 2)


def is_major(firm):
    f = (firm or "").lower()
    return any(m.lower() in f for m in MAJOR)


def firm_calls(df, today=None, days=120, limit=10):
    """df: yfinance upgrades_downgrades (index GradeDate; Firm, ToGrade, FromGrade, Action,
    optional currentPriceTarget/priorPriceTarget). Returns the latest call per major firm."""
    if df is None or len(df) == 0:
        return []
    today = today or datetime.now(timezone.utc)
    cutoff = (today - timedelta(days=days)).date()
    seen, out = set(), []
    df = df.sort_index(ascending=False)
    for idx, r in df.iterrows():
        try:
            d = idx.date() if hasattr(idx, "date") else datetime.fromisoformat(str(idx)[:10]).date()
        except ValueError:
            continue
        if d < cutoff:
            break
        firm = str(r.get("Firm") or "").strip()
        if not firm or firm in seen or not is_major(firm):
            continue
        seen.add(firm)
        out.append({
            "date": d.isoformat(), "firm": firm,
            "rating": str(r.get("ToGrade") or "").strip(),
            "from": str(r.get("FromGrade") or "").strip(),
            "action": ACTIONS.get(str(r.get("Action") or "").lower(), str(r.get("Action") or "").title()),
            "target": num(r.get("currentPriceTarget")), "priorTarget": num(r.get("priorPriceTarget")),
        })
        if len(out) >= limit:
            break
    return out


def summarize(sym, info, calls):
    n = info.get("numberOfAnalystOpinions") or 0
    mean = num(info.get("recommendationMean"))
    if not n or mean is None:
        return None
    return {
        "symbol": sym,
        "asOf": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "source": "Yahoo Finance via yfinance",
        "rating": {"mean": round(mean, 2), "key": info.get("recommendationKey") or "", "analysts": int(n)},
        "target": {k: num(info.get(f"target{c}Price")) for k, c in
                   (("mean", "Mean"), ("median", "Median"), ("high", "High"), ("low", "Low"))},
        "priceAtBuild": num(info.get("currentPrice") or info.get("regularMarketPrice")),
        "calls": calls,
        # For the key-stats grid under the ticker chart. The app works out market cap, P/E and
        # dividend yield from these and the live price, so it needs no extra API call.
        "stats": {
            "shares": num(info.get("sharesOutstanding")),
            "eps": num(info.get("trailingEps")),
            "divRate": num(info.get("dividendRate")),
            "lastDiv": num(info.get("lastDividendValue")),
        },
    }


def main():
    import yfinance as yf

    OUT.mkdir(parents=True, exist_ok=True)
    done = written = 0
    names = namesmod.load()
    for s, y in symbols().items():
        if y.endswith("-USD"):
            continue  # crypto: no analyst coverage
        try:
            t = yf.Ticker(y)
            info = t.info or {}
            nm = namesmod.short_name(info.get("shortName") or info.get("longName"))
            if nm and s not in names:
                names[s] = nm  # also covers ETFs, for the app's name labels
            if info.get("quoteType") != "EQUITY":
                continue  # ETFs and funds: no analyst ratings
            try:
                calls = firm_calls(t.upgrades_downgrades)
            except Exception:  # noqa: BLE001
                calls = []
            doc = summarize(s, info, calls)
        except Exception as e:  # noqa: BLE001
            print(f"analysts: {s} skipped ({e})")
            continue
        finally:
            time.sleep(0.4)  # be gentle with Yahoo
        if not doc:
            continue
        done += 1
        path = OUT / f"{s}.json"
        old = json.loads(path.read_text()) if path.exists() else None
        if old and {k: v for k, v in old.items() if k != "asOf"} == {k: v for k, v in doc.items() if k != "asOf"}:
            continue
        path.write_text(json.dumps(doc, separators=(",", ":")))
        written += 1
    namesmod.save(names)
    print(f"analysts: {done} stocks covered, {written} files updated, {len(names)} names")


if __name__ == "__main__":
    main()
