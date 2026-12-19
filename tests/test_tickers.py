import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from build_tickers import parse, short_name  # noqa: E402

NASDAQ = """Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
NVDA|NVIDIA Corporation - Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust, Series 1|G|N|N|100|Y|N
ZVZZT|NASDAQ TEST STOCK|G|Y|N|100|N|N
ASTSW|AST SpaceMobile, Inc. - Warrant|G|N|N|100|N|N
File Creation Time: 1219202600:00|||||||"""
OTHER = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
BRK.B|Berkshire Hathaway Inc. Class B Common Stock|N|BRK.B|N|100|N|BRK.B
TSM|Taiwan Semiconductor Manufacturing Company Ltd.|N|TSM|N|100|N|TSM
JPM$C|JPMorgan Chase & Co. Depositary Shares representing Preferred|N|JPMpC|N|100|N|JPM-C"""


class Tickers(unittest.TestCase):
    def test_nasdaq(self):
        rows = dict(parse(NASDAQ, "Symbol"))
        self.assertEqual(rows["AAPL"], "Apple")
        self.assertEqual(rows["NVDA"], "NVIDIA")
        self.assertIn("QQQ", rows)
        self.assertNotIn("ZVZZT", rows)   # test issue
        self.assertNotIn("ASTSW", rows)   # warrant

    def test_other(self):
        rows = dict(parse(OTHER, "ACT Symbol"))
        self.assertEqual(rows["BRK.B"], "Berkshire Hathaway")
        self.assertEqual(rows["TSM"], "Taiwan Semiconductor Manufacturing")
        self.assertNotIn("JPM$C", rows)

    def test_short_name(self):
        self.assertEqual(short_name("Rocket Lab USA, Inc. - Common Stock"), "Rocket Lab USA")
        self.assertEqual(short_name("IonQ, Inc. Common Stock"), "IonQ")


if __name__ == "__main__":
    unittest.main()
