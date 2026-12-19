#!/usr/bin/env python3
"""Build data/tickers.json: every US-listed stock and ETF with a short name, for the app's
search (match by symbol, company name or a close spelling). Weekly, by
.github/workflows/tickers.yml. Source: Nasdaq Trader's free symbol directory (all Nasdaq,
NYSE and other US exchange listings, no key). Standard library only.

Keeps the old file if the download fails, so search never loses its list.
"""
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "tickers.json"
URLS = [
    "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
]
# Not things anyone searches for as a company: warrants, units, rights, preferreds, notes.
SKIP = re.compile(r"\b(warrants?|units?|rights?|preferred|depositary shares? representing|notes due|debentures|"
                  r"subordinated|% (?:fixed|series)|series [a-z] (?:cumulative|preferred)|when issued)\b", re.I)
SYMBOL = re.compile(r"^[A-Z][A-Z0-9.]{0,6}$")
# Trailing words to drop from names: "Apple Inc. - Common Stock" -> "Apple".
TAIL = re.compile(r"\s*(?:-\s*)?(?:class [a-z] )?(?:common stock|ordinary shares?|common shares?|shares of beneficial interest|"
                  r"american depositary shares?|ads|capital stock|subordinate voting shares)\b.*$", re.I)
CORP = re.compile(r"[,\s]+(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|holdings?|group|n\.?v|s\.?a|ag|se|l\.?p|llc)\.?$", re.I)


def short_name(name):
    n = TAIL.sub("", name).strip(" -,")
    for _ in range(3):
        m = CORP.sub("", n).strip(" -,")
        if m == n or len(m) < 2:
            break
        n = m
    return n[:60]


def parse(text, sym_col):
    """Rows of a pipe-delimited Nasdaq Trader file -> [(symbol, short name)]."""
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    head = lines[0].split("|")
    out = []
    for line in lines[1:]:
        if line.startswith("File Creation Time"):
            continue
        row = dict(zip(head, line.split("|")))
        sym, name = row.get(sym_col, "").strip(), row.get("Security Name", "").strip()
        if row.get("Test Issue", "N") == "Y" or not SYMBOL.match(sym) or not name or SKIP.search(name):
            continue
        out.append((sym, short_name(name) or sym))
    return out


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "frontier-pulse-tickers/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def main():
    rows = {}
    try:
        for url, col in zip(URLS, ("Symbol", "ACT Symbol")):
            for sym, name in parse(fetch(url), col):
                rows.setdefault(sym, name)
    except Exception as e:  # noqa: BLE001
        print(f"tickers: download failed ({e}); keeping the old list")
        return 0
    if len(rows) < 3000:
        print(f"tickers: only {len(rows)} symbols, looks wrong; keeping the old list")
        return 0
    doc = {"asOf": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "source": "Nasdaq Trader symbol directory",
           "list": [f"{s}|{n}" for s, n in sorted(rows.items())]}
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get("list") == doc["list"]:
        print(f"tickers: {len(rows)} symbols, unchanged")
        return 0
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"tickers: wrote {len(rows)} symbols")
    return 0


if __name__ == "__main__":
    sys.exit(main())
