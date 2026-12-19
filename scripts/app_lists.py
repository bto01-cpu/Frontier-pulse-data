"""Symbol lists that live in the app's repo (bto01-cpu/Frontier-pulse): the watchlist and
today's Radar picks. The price jobs here cover those symbols too.

Read through the GitHub contents API. Token, first found:
  MAIN_REPO_TOKEN  repo secret: fine-grained, Frontier-pulse only, Contents: Read-only.
                   Needed once the app's repo is private.
  GITHUB_TOKEN     the workflow's own token; fine while the app's repo is public.
Falls back to local data/watchlist.json / data/radar.json (handy for testing), else empty.
Only the symbols are used; nothing from these files is written here.
"""
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ.get("MAIN_REPO", "bto01-cpu/Frontier-pulse")
_cache = {}


def _fetch(path):
    if path in _cache:
        return _cache[path]
    data = None
    token = os.environ.get("MAIN_REPO_TOKEN") or os.environ.get("GITHUB_TOKEN")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/contents/{path}",
        headers={"Accept": "application/vnd.github.raw+json", "User-Agent": "frontier-pulse-data",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"app_lists: could not read {path} from {REPO}: {e}")
        try:
            data = json.loads((ROOT / path).read_text())
        except Exception:  # noqa: BLE001
            data = None
    _cache[path] = data
    return data


def watchlist():
    d = _fetch("data/watchlist.json")
    return [str(s).upper() for s in d] if isinstance(d, list) else []


def radar_picks():
    d = _fetch("data/radar.json")
    try:
        return [str(p["symbol"]).upper() for p in d.get("picks", [])]
    except Exception:  # noqa: BLE001
        return []


def plays_symbols():
    """Every symbol in the current Frontier Plays (data/plays.json in the app's repo)."""
    return [p["symbol"] for p in plays_picks()]


def plays_picks():
    """[{symbol, strategy, dte, delta, eventDate, expectedMovePct, target, play}] for every pick."""
    d = _fetch("data/plays.json")
    out = []
    try:
        for key, play in (d.get("plays") or {}).items():
            for p in play.get("picks") or []:
                if isinstance(p, dict) and p.get("symbol"):
                    out.append({**p, "symbol": str(p["symbol"]).upper(), "play": key})
    except Exception:  # noqa: BLE001
        return []
    return out
