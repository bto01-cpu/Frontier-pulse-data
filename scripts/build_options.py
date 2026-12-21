#!/usr/bin/env python3
"""Build data/options.json: live numbers for the option plays in Frontier Plays (yfinance, no key).

Claude's plays (data/plays.json in the app's repo) name the stock, the strategy and its
settings (days to expiry, target delta, event date, expected move, LEAPS target). This
script picks the actual expiry and strikes from Yahoo's option chain and works out the
premium (mid of bid/ask), income, yield, breakevens, chances and expected profit for one
contract. Quotes are about 15 minutes delayed.

    python scripts/build_options.py           # covered calls + cash-secured puts (every 30 min in market hours)
    python scripts/build_options.py --all     # also LEAPS and straddles/strangles (once a day after the close)

Entries that aren't recomputed in a run are kept, so LEAPS/volatility numbers stay until the
next daily run. Plays that are no longer in plays.json are dropped.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_lists  # noqa: E402
import optmath  # noqa: E402

OUT = ROOT / "data" / "options.json"
ET = ZoneInfo("America/New_York")
INCOME = {"covered-call", "cash-secured-put"}
DAILY = {"long-straddle", "long-strangle", "leaps-call"}
DEFAULTS = {
    "covered-call": {"dte": 35, "delta": 0.25},
    "cash-secured-put": {"dte": 35, "delta": 0.25},
    "long-straddle": {"dte": 30},
    "long-strangle": {"dte": 30, "delta": 0.30},
    "leaps-call": {"dte": 450, "delta": 0.75},
}


def key(p):
    return f"{p['symbol']}:{p['strategy']}"


def chain_rows(df):
    rows = []
    for _, r in df.iterrows():
        try:
            m = optmath.mid(float(r.get("bid") or 0), float(r.get("ask") or 0), float(r.get("lastPrice") or 0))
            if not m:
                continue
            bid, ask = float(r.get("bid") or 0), float(r.get("ask") or 0)
            rows.append({"strike": float(r["strike"]), "mid": m, "iv": float(r.get("impliedVolatility") or 0),
                         "bid": bid, "ask": ask, "oi": int(r.get("openInterest") or 0) if r.get("openInterest") == r.get("openInterest") else 0,
                         "spreadPct": round((ask - bid) / m * 100, 1) if bid > 0 and ask > 0 else None})
        except (TypeError, ValueError):
            continue
    return rows


def flags(rows, expiry, earnings):
    out = []
    for r in rows:
        if r.get("spreadPct") is not None and r["spreadPct"] > 15:
            out.append(f"Wide bid/ask spread at the ${r['strike']:g} strike ({r['spreadPct']:.0f}% of the price): use a limit order near the mid")
        if r.get("oi", 0) < 100:
            out.append(f"Thin trading at the ${r['strike']:g} strike (open interest {r.get('oi', 0)})")
    if earnings and expiry and earnings <= expiry:
        out.append(f"Earnings ({earnings}) fall before this expiry: bigger moves either way")
    return out


def compute(p, t, today, earnings):
    """One play → its numbers, or None if the chain doesn't fit."""
    strat = p["strategy"]
    cfg = {**DEFAULTS[strat], **{k: p[k] for k in ("dte", "delta") if isinstance(p.get(k), (int, float))}}
    S = float(t.fast_info["last_price"])
    exps = list(t.options or [])
    if strat == "leaps-call":
        expiry = optmath.pick_expiry(exps, today, cfg["dte"], min_dte=270)
    elif strat in ("long-straddle", "long-strangle") and p.get("eventDate"):
        expiry = optmath.pick_expiry(exps, today, cfg["dte"], after=p["eventDate"], min_dte=2)
    else:
        expiry = optmath.pick_expiry(exps, today, cfg["dte"], min_dte=5)
    if not expiry:
        return None
    from datetime import date
    T = max((date.fromisoformat(expiry) - date.fromisoformat(today)).days, 1) / 365
    ch = t.option_chain(expiry)
    calls, puts = chain_rows(ch.calls), chain_rows(ch.puts)
    out = {"symbol": p["symbol"], "strategy": strat, "expiry": expiry, "days": round(T * 365), "price": round(S, 2)}
    used = []
    if strat == "covered-call":
        r = optmath.pick_by_delta(calls, S, T, "call", cfg["delta"])
        if not r:
            return None
        out.update(optmath.covered_call(S, r, T)); used = [r]
    elif strat == "cash-secured-put":
        r = optmath.pick_by_delta(puts, S, T, "put", cfg["delta"])
        if not r:
            return None
        out.update(optmath.cash_secured_put(S, r, T)); used = [r]
    elif strat == "long-straddle":
        c = optmath.nearest_strike(calls, S)
        q = next((x for x in puts if c and x["strike"] == c["strike"]), None) or optmath.nearest_strike(puts, S)
        if not c or not q:
            return None
        out.update(optmath.long_vol(S, c, q, T, p.get("expectedMovePct"))); used = [c, q]
    elif strat == "long-strangle":
        c = optmath.pick_by_delta(calls, S, T, "call", cfg["delta"])
        q = optmath.pick_by_delta(puts, S, T, "put", cfg["delta"])
        if not c or not q:
            return None
        out.update(optmath.long_vol(S, c, q, T, p.get("expectedMovePct"))); used = [c, q]
    elif strat == "leaps-call":
        r = optmath.pick_by_delta(calls, S, T, "call", cfg["delta"])
        if not r:
            return None
        out.update(optmath.leaps_call(S, r, T, p.get("target"))); used = [r]
    out["iv"] = round(sum(x["iv"] for x in used) / len(used), 3)
    # A year-plus LEAPS always spans several reports, so the earnings warning only matters for short options.
    out["notes"] = flags(used, expiry, None if strat == "leaps-call" else earnings)
    return out


def main():
    import yfinance as yf

    every = "--all" in sys.argv
    now = datetime.now(ET)
    if not every and (now.weekday() >= 5 or not (9 * 60 + 30 <= now.hour * 60 + now.minute <= 16 * 60 + 5)):
        print("options: market closed, nothing to refresh"); return
    today = now.strftime("%Y-%m-%d")
    picks = [p for p in app_lists.plays_picks() if p.get("strategy") in DEFAULTS]
    try:
        old = json.loads(OUT.read_text())
    except Exception:  # noqa: BLE001
        old = {}
    try:
        earn = {s: m.get("earningsDate") for s, m in json.loads((ROOT / "data" / "setups.json").read_text())["stocks"].items()}
    except Exception:  # noqa: BLE001
        earn = {}
    keep = {key(p) for p in picks}
    plays = {k: v for k, v in (old.get("plays") or {}).items() if k in keep}
    done = 0
    for p in picks:
        k = key(p)
        if p["strategy"] in DAILY and not every and k in plays:
            continue
        try:
            r = compute(p, yf.Ticker(p["symbol"].replace(".", "-")), today, earn.get(p["symbol"]))
        except Exception as e:  # noqa: BLE001
            print(f"{k}: failed: {e}")
            continue
        if r:
            r["updatedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            plays[k] = r
            done += 1
    doc = {"generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "Yahoo Finance option chains via yfinance (about 15 min delayed). Mid prices; one contract = 100 shares.",
           "plays": plays}
    if plays == old.get("plays"):
        print("options: no change"); return
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"options: {done} of {len(picks)} plays updated")


if __name__ == "__main__":
    main()
