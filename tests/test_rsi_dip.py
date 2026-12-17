import unittest

from sim import rsi_dip as D
from sim import ride as R

NB = R.NB


def day(prices, rsi):
    """1분봉 종가와 RSI를 주면 (시 = 고 = 저 = 종) 칸과 특징을 만든다."""
    p = list(prices) + [prices[-1]] * (NB - len(prices))
    r = list(rsi) + [50.0] * (NB - len(rsi))
    return (p, p, p, p, [100] * NB, p), (r, [0.0] * NB, [1.0] * NB)


class DipDay(unittest.TestCase):
    def test_no_oversold_no_trade(self):
        g, fe = day([10000] * 20, [50.0] * 20)
        r = D.dip_day(g, fe, 10000, 4.0)
        self.assertEqual((r["buys"], r["sells"], r["pct"]), (0, 0, 0.0))

    def test_buys_each_minute_while_oversold_then_sells_in_thirds(self):
        #        분: 0      1      2      3      4      5      6      7      8
        prices = [10000, 9900, 9800, 9800, 9900, 10000, 10100, 10200, 10200]
        rsi = [50.0, 20.0, 15.0, 30.0, 40.0, 55.0, 60.0, 80.0, 80.0]
        g, fe = day(prices, rsi)
        r = D.dip_day(g, fe, 10200, 4.0)
        kinds = [(k, what, why) for k, what, _, _, why in r["legs"]]
        self.assertEqual(kinds, [(2, "buy", "RSI 25 아래"), (3, "buy", "RSI 25 아래"), (4, "sell", "RSI 25"), (6, "sell", "RSI 50"), (8, "sell", "RSI 75")])
        self.assertEqual((r["buys"], r["sells"]), (2, 3))
        self.assertEqual(r["legs"][0][2], 9805)                 # 다음 1분봉 시가보다 한 칸 비싸게
        self.assertEqual(r["legs"][2][2], 9895)                 # 한 칸 싸게
        self.assertGreater(r["pct"], 0)
        self.assertLess(r["pct"], 1.0)                          # 10단위 중 2단위만 썼으므로 가진 돈 대비로는 작다

    def test_unit_cap(self):
        g, fe = day([10000] * 40, [50.0] + [10.0] * 39)
        r = D.dip_day(g, fe, 10000, 4.0, units=3)
        self.assertEqual(r["buys"], 3)

    def test_stop_sells_all_and_halts(self):
        prices = [10000, 9900, 9800, 9500, 9400, 9400, 9400, 9400]
        rsi = [50.0, 20.0, 15.0, 10.0, 10.0, 10.0, 10.0, 10.0]
        g, fe = day(prices, rsi)
        r = D.dip_day(g, fe, 9400, 4.0, stop=0.5, units=2)       # 두 단위를 다 산 뒤(평균 약 9,653원) 손절선 = 평균 산 값의 −2%
        self.assertEqual(r["stops"], 1)
        self.assertEqual(r["legs"][-1][4], "손절")
        self.assertLess(r["pct"], 0)
        self.assertEqual(sum(1 for x in r["legs"] if x[1] == "buy" and x[0] > r["legs"][-1][0]), 0)

    def test_cross_mode_waits_for_rebound(self):
        prices = [10000, 9900, 9800, 9800, 9900, 10000]
        rsi = [50.0, 20.0, 15.0, 30.0, 55.0, 80.0]
        g, fe = day(prices, rsi)
        r = D.dip_day(g, fe, 10000, 4.0, mode="cross", per=5)
        self.assertEqual([(x[0], x[1]) for x in r["legs"]][0], (4, "buy"))   # RSI가 25를 다시 넘은 3분 봉을 보고 4분 시가에 산다

    def test_enter_open_skips_dips_below_the_open(self):
        g, fe = day([10000, 9900, 9800, 9800, 9900], [50.0, 20.0, 15.0, 30.0, 55.0])
        self.assertEqual(D.dip_day(g, fe, 9900, 4.0, enter="open")["buys"], 0)

    def test_leftover_sold_at_close(self):
        g, fe = day([10000, 9900, 9900, 9900], [50.0, 20.0, 30.0, 40.0])
        r = D.dip_day(g, fe, 9950, 4.0)
        self.assertEqual(r["legs"][-1][4], "장 끝")


if __name__ == "__main__":
    unittest.main()
