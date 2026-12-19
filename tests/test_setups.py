import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import optmath  # noqa: E402
from build_setups import metrics, screens, rsi, beta_corr  # noqa: E402


def make_bars(closes, vol=1_000_000, last_vol=None):
    d0 = date(2026, 1, 1)
    out = []
    for i, c in enumerate(closes):
        v = last_vol if (last_vol and i == len(closes) - 1) else vol
        out.append([(d0 + timedelta(days=i)).isoformat(), c, c * 1.01, c * 0.99, c, v])
    return out


class Setups(unittest.TestCase):
    def test_rsi_extremes(self):
        self.assertEqual(rsi(list(range(1, 40))), 100.0)
        self.assertLess(rsi(list(range(40, 1, -1))), 1)

    def test_beta_of_double_moves(self):
        base = [100 * (1 + 0.01 * math.sin(i)) for i in range(200)]
        lev = [100 * (1 + 0.02 * math.sin(i)) for i in range(200)]
        b, c = beta_corr(make_bars(lev), make_bars(base))
        self.assertAlmostEqual(b, 2, delta=0.1)
        self.assertGreater(c, 0.99)

    def test_momentum_and_breakout(self):
        closes = [100 + 0.1 * i for i in range(200)] + [120 + 2 * i for i in range(30)]
        m = metrics(make_bars(closes, last_vol=3_000_000))
        self.assertGreater(m["r20"], 8)
        self.assertGreaterEqual(m["brokeOut"], 1)
        self.assertAlmostEqual(m["volRatio"], 3, delta=0.1)
        rows = {"UP": {**m, "theme": "AI"}}
        c = screens(rows, "2026-08-20")
        self.assertIn("UP", c["momentum"])
        self.assertIn("UP", c["breakout"])
        self.assertNotIn("UP", c["meanReversion"])

    def test_buy_the_dip(self):
        closes = [100 + 0.5 * i for i in range(220)] + [210 - 4 * i for i in range(8)]
        m = metrics(make_bars(closes))
        self.assertGreater(m["price"], m["sma200"])
        c = screens({"DIP": {**m, "theme": "AI"}}, "2026-08-20")
        self.assertIn("DIP", c["meanReversion"])

    def test_earnings_window(self):
        m = metrics(make_bars([100] * 100))
        rows = {"A": {**m, "earningsDate": "2026-08-25"}, "B": {**m, "earningsDate": "2026-10-25"}}
        c = screens(rows, "2026-08-20")
        self.assertEqual(c["earnings"], ["A"])


class Options(unittest.TestCase):
    def test_delta_and_price(self):
        self.assertAlmostEqual(optmath.delta(100, 100, 1, 0.3, "call"), 0.62, delta=0.02)
        c = optmath.bs_price(100, 100, 1, 0.3, "call")
        p = optmath.bs_price(100, 100, 1, 0.3, "put")
        self.assertAlmostEqual(c - p, 100 - 100 * math.exp(-optmath.RATE), places=6)  # put-call parity

    def test_pick_by_delta_otm(self):
        rows = [{"strike": k, "mid": 1, "iv": 0.5} for k in range(80, 121, 5)]
        r = optmath.pick_by_delta(rows, 100, 35 / 365, "call", 0.25)
        self.assertGreater(r["strike"], 100)
        q = optmath.pick_by_delta(rows, 100, 35 / 365, "put", 0.25)
        self.assertLess(q["strike"], 100)

    def test_expiry(self):
        ex = ["2026-01-09", "2026-01-16", "2026-02-20", "2027-01-15", "2028-01-21"]
        self.assertEqual(optmath.pick_expiry(ex, "2026-01-05", 35), "2026-02-20")
        self.assertEqual(optmath.pick_expiry(ex, "2026-01-05", 30, after="2026-01-14"), "2026-01-16")
        self.assertEqual(optmath.pick_expiry(ex, "2026-01-05", 450, min_dte=270), "2027-01-15")

    def test_income_numbers(self):
        cc = optmath.covered_call(100, {"strike": 110, "mid": 2.0, "iv": 0.5, "delta": 0.25}, 35 / 365)
        self.assertEqual(cc["income"], 200)
        self.assertEqual(cc["maxProfit"], 1200)
        self.assertEqual(cc["breakeven"], 98)
        csp = optmath.cash_secured_put(100, {"strike": 90, "mid": 1.5, "iv": 0.5}, 35 / 365)
        self.assertEqual(csp["cashNeeded"], 9000)
        self.assertEqual(csp["effectiveBuy"], 88.5)
        self.assertTrue(0 < csp["chanceAssigned"] < 50)

    def test_straddle_and_leaps(self):
        v = optmath.long_vol(100, {"strike": 100, "mid": 4, "iv": 0.6}, {"strike": 100, "mid": 4, "iv": 0.6}, 30 / 365, 12)
        self.assertEqual(v["cost"], 800)
        self.assertEqual(v["breakevenUp"], 108)
        self.assertEqual(v["profitAtMove"], 400)
        lp = optmath.leaps_call(100, {"strike": 80, "mid": 28, "iv": 0.4, "delta": 0.78}, 400 / 365, target=140)
        self.assertEqual(lp["breakeven"], 108)
        self.assertEqual(lp["profitAtTarget"], 3200)


if __name__ == "__main__":
    unittest.main()
