import unittest

from sim import ride as R


def flat(n=R.NB, p=10000, v=100):
    return [p] * n, [p] * n, [p] * n, [p] * n, [v] * n, [p] * n


class Features(unittest.TestCase):
    def test_rising_bars_give_high_rsi_and_positive_flow(self):
        O, H, Lo, C, V, vw = [list(x) for x in flat()]
        for k in range(30, 40):                                  # 10분 동안 봉마다 10원씩 오른다
            O[k], C[k], H[k], Lo[k] = 10000 + (k - 30) * 10, 10010 + (k - 30) * 10, 10010 + (k - 30) * 10, 10000 + (k - 30) * 10
        V[39] = 1000                                             # 마지막 봉에 거래량이 10배
        fe = R.features(["d"], {"d": (O, H, Lo, C, V, vw)})["d"]
        self.assertGreater(fe[0][39], 90)
        self.assertAlmostEqual(fe[1][39], 1.0)
        self.assertAlmostEqual(fe[2][39], 10.0)


class RideBars(unittest.TestCase):
    def setUp(self):
        self.g = [list(x) for x in flat()]
        self.fe = ([50.0] * R.NB, [0.0] * R.NB, [1.0] * R.NB)

    def signal(self, k):
        self.fe[0][k], self.fe[1][k], self.fe[2][k] = 75.0, 0.8, 3.0

    def test_no_signal_no_trade(self):
        self.assertEqual(R.ride_bars(self.g, self.fe, 10000, 4.0), [])

    def test_buys_next_bar_and_holds_to_close(self):
        self.signal(50)
        tr = R.ride_bars(self.g, self.fe, 10300, 4.0)
        self.assertEqual(len(tr), 1)
        self.assertEqual((tr[0]["k_in"], tr[0]["buy"], tr[0]["why"]), (51, 10005, "장 끝"))
        self.assertGreater(tr[0]["pct"], 2.8)

    def test_needs_volume_and_flow(self):
        self.fe[0][50] = 75.0                                    # RSI만 넘고 거래량·수급은 그대로
        self.assertEqual(R.ride_bars(self.g, self.fe, 10300, 4.0), [])

    def test_stop(self):
        self.signal(50)
        self.g[2][60] = 9700                                     # 60분에 저가 9,700: 손절선 = 10,005 × (1 − 0.5 × 4%) = 9,804.9
        tr = R.ride_bars(self.g, self.fe, 10300, 4.0)
        self.assertEqual(tr[0]["why"], "손절")
        self.assertLess(tr[0]["pct"], -2.0)

    def test_no_entry_near_close(self):
        self.signal(R.NB - 10)
        self.assertEqual(R.ride_bars(self.g, self.fe, 10300, 4.0), [])


class RideTicks(unittest.TestCase):
    def test_executes_on_first_tick_of_next_minute(self):
        g = [list(x) for x in flat()]
        fe = ([50.0] * R.NB, [0.0] * R.NB, [1.0] * R.NB)
        fe[0][10], fe[1][10], fe[2][10] = 75.0, 0.8, 3.0          # 09:10 봉에서 신호
        rows = [(90000, 10000, 1), (91030, 10000, 1), (91105, 10020, 1), (120000, 10100, 1), (151959, 10200, 1)]
        tr = R.ride_ticks(rows, g, fe, 4.0, 9 * 3600)
        self.assertEqual(len(tr), 1)
        self.assertEqual((tr[0]["buy_t"], tr[0]["buy"], tr[0]["sell"], tr[0]["why"]), (91105, 10025, 10195, "장 끝"))


if __name__ == "__main__":
    unittest.main()
