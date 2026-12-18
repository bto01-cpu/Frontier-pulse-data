"""Short display names for data/names.json (used by the app for symbols it doesn't know).

    python3 scripts/names.py          # rebuild from data/dives/*.json, keeping existing names
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "names.json"
SUFFIX = re.compile(r"(,?\s+(Inc\.?|Incorporated|Corp\.?|Corporation|Co\.|Company|Ltd\.?|Limited|plc|PLC|N\.V\.|S\.A\.|AG|SE|PBC|"
                    r"Holdings?|Group Holdings|Class [A-C]|\(The\)))+$")


def short_name(name):
    """'Strategy Inc. (formerly MicroStrategy)' → 'Strategy'; 'Anthropic, PBC' → 'Anthropic'."""
    n = re.sub(r"\s*\([^)]*\)", "", str(name or "")).strip()
    for _ in range(3):
        n = SUFFIX.sub("", n).strip().rstrip(",").strip()
    return n[:40]


def load():
    try:
        return json.loads(OUT.read_text())
    except Exception:  # noqa: BLE001
        return {}


def save(names):
    names = {k: v for k, v in sorted(names.items()) if v}
    text = json.dumps(names, indent=0, ensure_ascii=False) + "\n"
    if not OUT.exists() or OUT.read_text() != text:
        OUT.write_text(text)
        return True
    return False


def from_dives():
    names = load()
    for f in sorted((ROOT / "data" / "dives").glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        sym, nm = d.get("symbol"), short_name(d.get("name"))
        if sym and nm and sym not in names:
            names[sym] = nm
    return names


if __name__ == "__main__":
    n = from_dives()
    print("names:", len(n), "saved" if save(n) else "unchanged")
