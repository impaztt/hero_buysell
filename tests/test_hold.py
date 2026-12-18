import unittest

from sim import hold as H


def rows(seq):
    """[(HHMMSS, 가격)] → 체결 목록(수량 100)"""
    return [(t, p, 100) for t, p in seq]


class HoldDay(unittest.TestCase):
    def test_open_to_close(self):
        r = rows([(90000, 10000), (100000, 10100), (153000, 10200)])
        pct, how = H.hold_day(r)
        self.assertEqual(how, "close")
        self.assertAlmostEqual(pct, (10200 - 5) / 10000 * 100 - 100 - 0.03)

    def test_stop(self):
        r = rows([(90000, 10000), (100000, 9700), (153000, 10200)])
        pct, how = H.hold_day(r, stop=2.0)
        self.assertEqual(how, "stop")
        self.assertAlmostEqual(pct, (9700 - 5) / 10000 * 100 - 100 - 0.03)


class PlanDay(unittest.TestCase):
    def test_plain_hold_is_one_trade(self):
        r = rows([(90000, 10000), (100000, 10100), (153000, 10200)])
        pct, tr = H.plan_day(r)
        self.assertEqual(len(tr), 1)
        self.assertEqual(tr[0]["why"], "종가")
        self.assertAlmostEqual(pct, H.hold_day(r)[0])

    def test_late_entry_pays_one_tick(self):
        r = rows([(90000, 10000), (90010, 10050), (90040, 10060), (153000, 10200)])
        pct, tr = H.plan_day(r, after=30)
        self.assertEqual(tr[0]["buy"], 10065)

    def test_hard_stop(self):
        r = rows([(90000, 10000), (93000, 9600), (153000, 10200)])
        pct, tr = H.plan_day(r, vol5=4.0, stop_k=0.75)            # 손절선 9,700
        self.assertEqual([x["why"] for x in tr], ["손절"])
        self.assertEqual(tr[0]["sell"], 9595)

    def test_vwap_exit_then_reentry(self):
        seq = [(90000, 10000)] + [(90000 + m * 100, 10000) for m in range(1, 31)]          # 30분 동안 평균가 10,000
        seq += [(93100, 9850), (93200, 9850), (93300, 9850)]      # 평균가보다 1% 넘게 아래 → 다음 체결에 판다
        seq += [(94000, 10100), (94100, 10100), (94200, 10150), (153000, 10300)]            # 평균가 위로 → 다시 산다
        pct, tr = H.plan_day(rows(seq), vol5=4.0, vexit=(30, 1.0), reent=2)
        self.assertEqual([x["why"] for x in tr], ["평균가", "종가"])
        self.assertEqual(tr[0]["sell"], 9845)                    # 09:32 체결가 9,850보다 한 칸 아래
        self.assertEqual(tr[1]["buy"], 10105)                    # 09:41 체결가 10,100보다 한 칸 위
        self.assertLess(tr[0]["pct"], 0)
        self.assertGreater(tr[1]["pct"], 0)

    def test_no_reentry_without_budget(self):
        seq = [(90000, 10000)] + [(90000 + m * 100, 10000) for m in range(1, 31)]
        seq += [(93100, 9850), (93200, 9850), (93300, 9850), (94000, 10100), (94100, 10100), (153000, 10300)]
        pct, tr = H.plan_day(rows(seq), vol5=4.0, vexit=(30, 1.0), reent=0)
        self.assertEqual(len(tr), 1)


class PlanBars(unittest.TestCase):
    def bars(self, closes):
        c = list(closes)
        return c, c, c, c, [100] * len(c), [10000.0] * len(c)     # 시 = 고 = 저 = 종, 평균가는 10,000으로 고정

    def test_plain_hold(self):
        pct, legs = H.plan_bars(self.bars([10000] * 100), 10000, 10200)
        self.assertEqual([x["why"] for x in legs], ["종가"])
        self.assertAlmostEqual(pct, 2.0 - 0.03)

    def test_exit_below_average_then_reentry(self):
        closes = [10000] * 31 + [9850] * 5 + [10100] * 300
        pct, legs = H.plan_bars(self.bars(closes), 10000, 10300, vol5=4.0, stop_k=0.75, vexit=(30, 1.0), reent=2)
        self.assertEqual([x["why"] for x in legs], ["평균가", "종가"])
        self.assertEqual((legs[0]["k_out"], legs[0]["sell"]), (32, 9845))     # 31분 봉을 보고 32분 시가에 한 칸 싸게
        self.assertEqual((legs[1]["k_in"], legs[1]["buy"]), (37, 10105))      # 36분 봉이 평균가 위 → 37분 시가에 한 칸 비싸게

    def test_hard_stop(self):
        closes = [10000] * 10 + [9600] * 200
        pct, legs = H.plan_bars(self.bars(closes), 10000, 9600, vol5=4.0, stop_k=0.75)
        self.assertEqual(legs[0]["why"], "손절")
        self.assertEqual(legs[0]["sell"], 9595)


if __name__ == "__main__":
    unittest.main()
