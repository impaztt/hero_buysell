"""python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import grid_sim as G     # noqa: E402
from sim import signal_sim as S   # noqa: E402

FEE = G.FEE
TICK = G.TICK


def day(*prints):
    """(09:00 뒤 몇 초, 칸) 체결 열 → prepare() 결과."""
    return S.prepare([(90000 + s, lv * TICK, 1) for s, lv in prints])


class Prepare(unittest.TestCase):
    def test_drops_midpoint_and_repeats_and_looks_one_second_ahead(self):
        rows = [(90000, 50000, 1), (90000, 50000, 9), (90000, 50002, 1), (90000, 50010, 1), (90001, 50005, 1), (90003, 50020, 1)]
        secs, lv, hi, lo, bad = S.prepare(rows)
        self.assertEqual(secs, [32400, 32400, 32401, 32403])
        self.assertEqual(lv, [10000, 10002, 10001, 10004])
        self.assertEqual(hi, [10002, 10001, 10001, 10004])      # 그 뒤 ~ 다음 초 끝까지의 최고. 없으면 자기 값
        self.assertEqual(lo, [10001, 10001, 10001, 10004])
        self.assertEqual(bad, 1)                                # 50002 = 중간가 체결


class Run(unittest.TestCase):
    def test_touch_buys_at_signal_and_sells_on_touch(self):
        d = day((0, 10000), (1, 10003), (2, 10007), (3, 10008))
        res, cap = S.run([d], up=3, g=4, n_lots=1, fill="touch")
        want = (-10003 * TICK * FEE + 4 * TICK - 10007 * TICK * FEE      # 10003 매수 → 10007 익절
                - 10007 * TICK * FEE - 10007 * TICK * FEE)               # 10007 다시 매수 → 장 끝 10007에 정리
        self.assertAlmostEqual(res[0][0], want, places=6)
        self.assertEqual(res[0][1:], (2, 1, 0, 1, 1))
        self.assertAlmostEqual(cap, 10000 * TICK)

    def test_through_pays_the_highest_print_of_the_next_second(self):
        # 10003에서 신호 → 같은 초에 10006이 찍혔으니 10006에 산 것으로 본다. 2초 뒤부터 10010 매도가 살아 있고 10012가 찍혀 팔린다.
        d = day((0, 10000), (1, 10003), (1, 10006), (2, 10004), (3, 10012), (4, 10012))
        res, _ = S.run([d], up=3, g=4, n_lots=1, fill="through")
        want = (-10006 * TICK * FEE + 4 * TICK - 10010 * TICK * FEE
                - 10013 * TICK * FEE + (10011 - 10013) * TICK - 10011 * TICK * FEE)
        self.assertAlmostEqual(res[0][0], want, places=6)
        self.assertEqual(res[0][1:], (2, 1, 0, 1, 1))

    def test_through_needs_a_print_above_the_sell_price(self):
        d = day((0, 10000), (1, 10003), (3, 10008), (4, 10009))
        through, _ = S.run([d], up=3, g=4, n_lots=1, fill="through")
        touch, _ = S.run([d], up=3, g=4, n_lots=1, fill="touch")
        self.assertAlmostEqual(through[0][0], -10004 * TICK * FEE + 4 * TICK - 10008 * TICK * FEE, places=6)   # 10008 매도는 10009가 찍혀야 체결
        self.assertEqual(through[0][1:], (1, 1, 0, 1, 0))
        self.assertEqual(touch[0][1:], (2, 1, 0, 1, 1))

    def test_no_trade_between_prints(self):
        # 10000 ↔ 10005를 오가기만 하면(매수호가 ↔ 매도호가) 그 사이 값에 살 수 없고, 10005에 산 묶음은 팔리지 않는다
        d = day((0, 10000), (1, 10005), (5, 10000), (6, 10005), (9, 10000), (10, 10005))
        res, _ = S.run([d], up=2, g=4, fill="touch", eod="carry")
        self.assertEqual(res[0][1:], (1, 0, 0, 1, 1))

    def test_buys_again_before_first_lot_is_sold(self):
        d = day((0, 10000), (1, 10002), (2, 10001), (3, 10003))
        res, _ = S.run([d], up=2, g=5, fill="touch", eod="carry")
        self.assertEqual(res[0][1:], (2, 0, 0, 2, 2))   # 10002, 10003 두 묶음을 들고 있다

    def test_stop(self):
        d = day((0, 10000), (1, 10002), (2, 9999), (3, 9990))
        touch, _ = S.run([d], up=2, g=5, stop=3, fill="touch")
        through, _ = S.run([d], up=2, g=5, stop=3, fill="through")
        self.assertEqual(touch[0][1:], (1, 0, 1, 1, 0))
        self.assertAlmostEqual(touch[0][0], -10002 * TICK * FEE + (9999 - 10002) * TICK - 9999 * TICK * FEE, places=6)
        # 보수적: 10003에 사고, 2초 뒤(9990이 찍힐 때)에야 손절 주문이 나가 한 칸 아래 9989에 팔린다
        self.assertAlmostEqual(through[0][0], -10003 * TICK * FEE + (9989 - 10003) * TICK - 9989 * TICK * FEE, places=6)

    def test_carry_counts_overnight_gap(self):
        d1 = day((0, 10000), (1, 10002))                            # 10002 한 묶음을 들고 마감
        d2 = day((0, 9990), (1, 9992), (2, 9994), (3, 9995))        # 다음 날 9992, 9994에 더 산다
        res, _ = S.run([d1, d2], up=2, g=5, fill="touch", eod="carry", fee=0.0)
        self.assertAlmostEqual(res[0][0], 0.0)
        self.assertAlmostEqual(res[1][0], ((9995 - 10002) + (9995 - 9992) + (9995 - 9994)) * TICK)
        self.assertEqual(res[1][5], 3)

    def test_carried_lot_can_be_sold_next_morning(self):
        d1 = day((0, 10000), (1, 10002))                            # 보수적: 10003에 사고 그날은 못 판다
        d2 = day((0, 10000), (1, 10010))
        res, _ = S.run([d1, d2], up=2, g=5, n_lots=1, fill="through", eod="carry")
        self.assertEqual(res[0][5], 1)
        self.assertEqual(res[1][2], 1)

    def test_log_records_every_lot(self):
        d = day((0, 10000), (1, 10003), (2, 10007), (3, 10008))
        log = []
        S.run([d], up=3, g=4, n_lots=1, fill="touch", log=log)
        t0 = 9 * 3600
        self.assertEqual(log, [(0, t0 + 1, 10003, 0, t0 + 2, 10007, "win"),       # (산 날, 산 초, 산 칸, 끝난 날, 끝난 초, 판 칸, 이유)
                               (0, t0 + 2, 10007, 0, t0 + 3, 10007, "eod")])
        log = []
        S.run([d], up=3, g=4, n_lots=1, fill="touch", eod="carry", log=log)
        self.assertEqual(log[-1], (0, t0 + 2, 10007, 0, t0 + 3, 10008, "open"))  # 넘겨 보유: 마지막 체결가로 평가

    def test_summary(self):
        d = day((0, 10000), (1, 10003), (2, 10007), (3, 10008))
        res, cap = S.run([d], up=3, g=4, n_lots=1, fill="touch")
        s = S.summarize(res, cap)
        self.assertEqual((s["days"], s["max_lots"], s["end_lots"]), (1, 1, 1))
        self.assertAlmostEqual(s["win_rate"], 50.0)
        self.assertAlmostEqual(s["total"], res[0][0] / cap * 100)


if __name__ == "__main__":
    unittest.main()
