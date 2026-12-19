"""Option maths for Frontier Plays (stdlib only, so it is easy to test).

Black-Scholes with a flat risk-free rate and no dividends: good enough to pick strikes by
delta and to estimate chances. Prices come from Yahoo's chain (mid of bid/ask); these
functions only turn them into strikes, probabilities and profit figures for one contract
(100 shares).
"""
import math

RATE = 0.04  # rough US short rate; small effect over a few months


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _d1d2(S, K, T, iv, r=RATE):
    if S <= 0 or K <= 0 or T <= 0 or iv <= 0:
        return None
    v = iv * math.sqrt(T)
    d1 = (math.log(S / K) + (r + iv * iv / 2) * T) / v
    return d1, d1 - v


def delta(S, K, T, iv, kind):
    d = _d1d2(S, K, T, iv)
    if not d:
        return None
    return ncdf(d[0]) if kind == "call" else ncdf(d[0]) - 1


def bs_price(S, K, T, iv, kind, r=RATE):
    d = _d1d2(S, K, T, iv, r)
    if not d:
        return None
    d1, d2 = d
    if kind == "call":
        return S * ncdf(d1) - K * math.exp(-r * T) * ncdf(d2)
    return K * math.exp(-r * T) * ncdf(-d2) - S * ncdf(-d1)


def prob_above(S, X, T, iv, r=RATE):
    """Chance (risk-neutral, lognormal) that the price ends above X at T."""
    d = _d1d2(S, X, T, iv, r)
    if not d:
        return None
    return ncdf(d[1])


def mid(bid, ask, last):
    """Mid price; falls back to last trade when there is no two-sided quote."""
    bid, ask = bid or 0, ask or 0
    if bid > 0 and ask > 0 and ask >= bid:
        return (bid + ask) / 2
    return last if last and last > 0 else None


def pick_by_delta(rows, S, T, kind, target):
    """rows: [{strike, iv, ...}]. Returns the row whose |delta| is closest to target, on the
    out-of-the-money side for income trades (calls above S, puts below S) when target < 0.5."""
    best, gap = None, 9
    for r in rows:
        iv = r.get("iv") or 0
        if iv <= 0.01 or iv > 5:
            continue
        if target < 0.5 and ((kind == "call" and r["strike"] <= S) or (kind == "put" and r["strike"] >= S)):
            continue
        d = delta(S, r["strike"], T, iv, kind)
        if d is None:
            continue
        g = abs(abs(d) - target)
        if g < gap:
            best, gap = {**r, "delta": round(d, 3)}, g
    return best


def nearest_strike(rows, X):
    return min(rows, key=lambda r: abs(r["strike"] - X)) if rows else None


def pick_expiry(expiries, today, dte, after=None, min_dte=None):
    """expiries: ['YYYY-MM-DD', ...]. Picks the one closest to `dte` days out, or the first on
    or after the `after` date (an event) when given. min_dte drops anything sooner."""
    from datetime import date
    t0 = date.fromisoformat(today)
    days = [(e, (date.fromisoformat(e) - t0).days) for e in expiries]
    days = [(e, n) for e, n in days if n >= (min_dte or 1)]
    if not days:
        return None
    if after:
        later = [(e, n) for e, n in days if e >= after]
        if later:
            return later[0][0]
    return min(days, key=lambda x: abs(x[1] - dte))[0]


def r2(x):
    return None if x is None else round(x, 2)


def covered_call(S, row, T):
    p = row["mid"]
    K = row["strike"]
    iv = row["iv"]
    days = max(T * 365, 1)
    assign = prob_above(S, K, T, iv)
    profit_chance = prob_above(S, S - p, T, iv)
    return {
        "strike": K, "premium": r2(p), "income": r2(p * 100),
        "yieldPct": r2(p / S * 100), "annualPct": r2(p / S * 100 * 365 / days),
        "maxProfit": r2((K - S + p) * 100), "breakeven": r2(S - p),
        "chanceCalled": r2(assign * 100) if assign is not None else None,
        "chanceProfit": r2(profit_chance * 100) if profit_chance is not None else None,
        "sharesCost": r2(S * 100), "delta": row.get("delta"),
    }


def cash_secured_put(S, row, T):
    p = row["mid"]
    K = row["strike"]
    iv = row["iv"]
    days = max(T * 365, 1)
    above = prob_above(S, K, T, iv)
    profit_chance = prob_above(S, K - p, T, iv)
    return {
        "strike": K, "premium": r2(p), "income": r2(p * 100), "cashNeeded": r2(K * 100),
        "yieldPct": r2(p / K * 100), "annualPct": r2(p / K * 100 * 365 / days),
        "maxProfit": r2(p * 100), "effectiveBuy": r2(K - p), "discountPct": r2((S - (K - p)) / S * 100),
        "chanceAssigned": r2((1 - above) * 100) if above is not None else None,
        "chanceProfit": r2(profit_chance * 100) if profit_chance is not None else None,
        "delta": row.get("delta"),
    }


def long_vol(S, call, put, T, move_pct=None):
    """Straddle (same strike) or strangle (two strikes)."""
    cost = call["mid"] + put["mid"]
    up, down = call["strike"] + cost, put["strike"] - cost
    iv = (call["iv"] + put["iv"]) / 2
    pa, pb = prob_above(S, up, T, iv), prob_above(S, down, T, iv)
    out = {
        "callStrike": call["strike"], "putStrike": put["strike"], "premium": r2(cost), "cost": r2(cost * 100),
        "breakevenUp": r2(up), "breakevenDown": r2(down),
        "movePct": r2(min(up - S, S - down) / S * 100),
        "chanceProfit": r2((pa + 1 - pb) * 100) if pa is not None and pb is not None else None,
    }
    if move_pct:
        m = abs(move_pct) / 100 * S
        pay = max(S + m - call["strike"], 0) + max(put["strike"] - (S + m), 0)
        out["profitAtMove"] = r2((pay - cost) * 100)
    return out


def leaps_call(S, row, T, target=None):
    p = row["mid"]
    K = row["strike"]
    out = {
        "strike": K, "premium": r2(p), "cost": r2(p * 100), "sharesCost": r2(S * 100),
        "breakeven": r2(K + p), "breakevenPct": r2((K + p - S) / S * 100),
        "leverage": r2((row.get("delta") or 0) * S / p) if p else None, "delta": row.get("delta"),
    }
    iv = row.get("iv")
    pc = prob_above(S, K + p, T, iv) if iv else None
    out["chanceProfit"] = r2(pc * 100) if pc is not None else None
    if target:
        out["target"] = target
        out["profitAtTarget"] = r2((max(target - K, 0) - p) * 100)
        out["returnAtTarget"] = r2((max(target - K, 0) - p) / p * 100) if p else None
        out["sharesReturnAtTarget"] = r2((target - S) / S * 100)
    return out
