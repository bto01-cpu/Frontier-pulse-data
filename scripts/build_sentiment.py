#!/usr/bin/env python3
"""Build data/sentiment.json: the two Fear & Greed readings for the home screen.

  Stocks: CNN Business Fear & Greed (unofficial feed that blocks phone browsers, so
          we fetch it here).
  Crypto: CoinMarketCap's CMC Crypto Fear & Greed, from CMC's keyless public API.
          The app also tries this live when you tap refresh.

Runs every 15 minutes in .github/workflows/sentiment.yml. Standard library only, so the
job starts in seconds. If a source fails, the previous reading is kept and marked stale.
"""
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "sentiment.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json",
                                               "Referer": "https://edition.cnn.com/"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def iso(ts):
    """CNN gives epoch ms or an ISO string; CMC gives ISO or epoch seconds as a string."""
    if ts is None:
        return None
    try:
        n = float(ts)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return str(ts)


def stocks():
    fg = get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata")["fear_and_greed"]
    return {"value": round(float(fg["score"]), 1), "label": fg.get("rating"), "source": "CNN",
            "asOf": iso(fg.get("timestamp")), "prevClose": fg.get("previous_close"),
            "weekAgo": fg.get("previous_1_week"), "monthAgo": fg.get("previous_1_month")}


def crypto():
    """CoinMarketCap first (keyless public API, then the data API its own website uses).
    alternative.me only as a last resort, labelled as such."""
    errors = []
    base = "https://pro-api.coinmarketcap.com/public-api/v3/fear-and-greed"
    try:
        d = get(f"{base}/latest")["data"]
        week = None
        try:
            hist = get(f"{base}/historical?start=1&limit=8")["data"]  # one value per day, newest first
            if len(hist) >= 8:
                week = float(hist[7]["value"])
        except Exception as e:
            print(f"CMC history failed: {e}")
        return {"value": float(d["value"]), "label": d.get("value_classification"), "source": "CoinMarketCap",
                "asOf": iso(d.get("update_time") or d.get("timestamp")), "weekAgo": week}
    except Exception as e:
        errors.append(f"CMC public API: {e}")
    try:
        now = int(datetime.now(timezone.utc).timestamp())
        j = get(f"https://api.coinmarketcap.com/data-api/v3/fear-greed/chart?start={now - 10 * 86400}&end={now}")["data"]
        hv = j.get("historicalValues") or {}
        cur = hv.get("now") or (j.get("dataList") or [])[-1]
        week = (hv.get("lastWeek") or {}).get("score")
        return {"value": float(cur["score"]), "label": cur.get("name"), "source": "CoinMarketCap",
                "asOf": iso(cur.get("timestamp")), "weekAgo": float(week) if week is not None else None}
    except Exception as e:
        errors.append(f"CMC data API: {e}")
    try:
        d = get("https://api.alternative.me/fng/?limit=8")["data"]
        print("CoinMarketCap unavailable, using alternative.me:", "; ".join(errors))
        return {"value": float(d[0]["value"]), "label": d[0]["value_classification"], "source": "alternative.me (CMC unavailable)",
                "asOf": iso(d[0].get("timestamp")), "weekAgo": float(d[7]["value"]) if len(d) > 7 else None}
    except Exception as e:
        errors.append(f"alternative.me: {e}")
    raise RuntimeError("; ".join(errors))


def main():
    try:
        old = json.loads(OUT.read_text())
    except Exception:
        old = {}
    out = {"generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    for key, fn in (("stocks", stocks), ("crypto", crypto)):
        try:
            out[key] = fn()
        except Exception as e:
            print(f"{key} fear & greed failed: {e}")
            prev = old.get(key)
            out[key] = {**prev, "stale": True} if prev else None
    same = {k: v for k, v in out.items() if k != "generatedAt"} == {k: v for k, v in old.items() if k != "generatedAt"}
    if same:
        print("no change in readings; leaving the file alone")  # avoids a commit every 15 minutes
        return
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
