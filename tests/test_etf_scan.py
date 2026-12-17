import unittest

from sim import etf_scan as E


class PensionGuess(unittest.TestCase):
    def test_plain_equity_and_bond_etfs_are_allowed(self):
        for name in ("KODEX 200", "TIGER 미국S&P500", "KODEX 반도체", "ACE KRX금현물", "KODEX CD금리액티브(합성)", "TIGER 미국나스닥100커버드콜(합성)"):
            self.assertTrue(E.pension_ok(name), name)

    def test_leveraged_inverse_and_futures_are_not(self):
        for name in ("KODEX 레버리지", "KODEX 코스닥150레버리지", "KODEX 200선물인버스2X", "KODEX 골드선물(H)", "TIGER 미국나스닥100선물(H)", "KODEX 인버스"):
            self.assertFalse(E.pension_ok(name), name)


if __name__ == "__main__":
    unittest.main()
