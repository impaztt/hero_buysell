"""python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import lab as L          # noqa: E402
from sim import signal_sim as S   # noqa: E402

TICK, FEE = L.TICK, L.FEE


def day(*prints):
    return S.prepare([(90000 + s, lv * TICK, 1) for s, lv in prints])


class Lab(unittest.TestCase):
    def test_sim_sig_without_conditions_equals_signal_sim(self):
        d = day((0, 10000), (1, 10003), (1, 10006), (2, 10004), (3, 10012), (4, 10012), (6, 9990), (9, 9996), (12, 10020), (15, 10001))
        for fill, cons in (("through", True), ("touch", False)):
            for stop in (0, 6):
                want = S.run([d], 3, 4, 3, stop, fill, "liq")[0][0][0]
                self.assertAlmostEqual(L.sim_sig(d, 3, 4, n_lots=3, stop=stop, cons=cons)[0], want, places=6)

    def test_pool_adds_then_sells_everything_at_average_plus_g(self):
        # 10003에 1주 → 10칸 아래 9993에 2주 추가(평균 9996.33) → 평균 + 5칸을 올림한 10002에 3주 전부 매도
        d = day((0, 10000), (1, 10003), (2, 9990), (3, 10002))
        pnl, info = L.sim_pool(d, up=3, g=5, step=10, mult=2.0, max_adds=3, cons=False)
        cost = 10003 + 2 * 9993
        self.assertAlmostEqual(pnl, (3 * 10002 - cost) * TICK - cost * TICK * FEE - 3 * 10002 * TICK * FEE, places=6)
        self.assertEqual((info["cycles"], info["peak"], info["left"]), (1, 3.0, 0.0))
        self.assertAlmostEqual(L.sim_pool2(d, 3, 5, 10, 2.0, 3, cons=False)[0], pnl, places=6)
        self.assertEqual(L.pool_units(2.0, 3), 15)

    def test_pool_runs_out_of_adds_and_is_liquidated_at_the_close(self):
        d = day((0, 10000), (1, 10003), (2, 9990), (3, 9980), (4, 9900))
        pnl, info = L.sim_pool2(d, up=3, g=5, step=10, mult=2.0, max_adds=1, cons=False)
        cost = 10003 + 2 * 9993
        self.assertAlmostEqual(pnl, (3 * 9899 - cost) * TICK - cost * TICK * FEE - 3 * 9899 * TICK * FEE, places=6)
        self.assertEqual(info["left"], 3.0)
        self.assertLess(info["worst"], (3 * 9900 - cost) * TICK + 1)

    def test_pool_bars(self):
        # 한 칸 5원. 10005에 1주 → 9985에 2주 → 9965에 4주(끝까지 탐) → 9990까지 올라와도 못 팔고 9985에 정리
        pnl, cycles, full, worst, cuts = L.pool_bars([(10000, 10000, 9950, 9990)], 5, 5, 4, 2.0, 2, "hl")
        cost = 10005 + 2 * 9985 + 4 * 9965
        self.assertAlmostEqual(pnl, 7 * 9985 - cost - cost * FEE - 7 * 9985 * FEE, places=6)
        self.assertEqual((cycles, full, cuts), (0, True, 0))
        self.assertAlmostEqual(worst, -cost * FEE + 7 * 9950 - cost, places=6)

    def test_defence_variants_equal_the_plain_ones_when_switched_off(self):
        d = day((0, 10000), (1, 10003), (2, 9990), (3, 9980), (5, 9995), (8, 10004), (9, 10010), (12, 9900))
        for cons in (True, False):
            self.assertAlmostEqual(L.sim_pool3(d, 3, 5, 10, 2.0, 2, cons)[0], L.sim_pool2(d, 3, 5, 10, 2.0, 2, cons)[0], places=6)
        bars = [(10000, 10020, 9950, 9990), (9990, 10060, 9985, 10050), (10050, 10055, 9800, 9820)]
        for order in ("hl", "lh"):
            self.assertAlmostEqual(L.pool_bars2(bars, 5, 5, 4, 2.0, 3, order)[0], L.pool_bars(bars, 5, 5, 4, 2.0, 3, order)[0], places=6)

    def test_stop_after_full_ends_the_day(self):
        # 끝까지 탄 뒤(추가 1번) 빠져나오면 그날은 다시 들어가지 않는다
        d = day((0, 10000), (1, 10003), (2, 9990), (3, 10002), (5, 10000), (6, 10004), (9, 10020))
        again = L.sim_pool3(d, 3, 5, 10, 2.0, 1, cons=False)
        once = L.sim_pool3(d, 3, 5, 10, 2.0, 1, cons=False, stop_after_full=True)
        self.assertEqual((again[1], once[1]), (2, 1))

    def test_carry_keeps_a_stuck_pool_overnight(self):
        B = {"d1": [(11053, 11053, 10900, 10900)], "d2": [(10900, 10950, 10800, 10800)]}
        r = L.pool_carry(B, 5, 4, 2.0, 1)
        self.assertEqual((r["pools"], r["open_qty"]), (1, 3.0))      # 첫날 산 덩어리를 그대로 들고 있다
        self.assertLess(r["open"], 0)
        self.assertEqual(r["realized"], 0.0)

    def test_rest_mask_and_blocked_buys(self):
        # 30분 동안 잔잔하다가 31번째 1분에 직전 저가를 깨고 내려간다 → 그 1분이 끝난 뒤부터 cool분 동안 쉰다
        tv = [(9 * 3600 + 60 * i, 10000, 10010, 9990, 10000, 100) for i in range(31)] + [(9 * 3600 + 60 * 31, 10000, 10000, 9900, 9905, 100)]
        mask, trig, per_bar = L.rest_mask(tv, rules=("lowbreak",), cool=10)
        t_end = 9 * 3600 + 60 * 32
        self.assertEqual(trig, [t_end])
        self.assertEqual((mask[t_end - 1], mask[t_end], mask[t_end + 599], mask[t_end + 600]), (0, 1, 1, 0))
        self.assertFalse(any(per_bar))          # 조건을 만든 봉 자체는 쉬는 봉이 아니다(끝난 뒤에야 안다)
        d = day((0, 10000), (1, 10003), (2, 10007), (3, 10008))
        blocked = bytearray(86400)
        for k in range(9 * 3600, 9 * 3600 + 3):
            blocked[k] = 1                          # 9:00:00 ~ 9:00:02 동안 쉼 → 10003 신호는 건너뛰고 10007 신호에 산다
        r = L.sim_sig(d, 3, 4, n_lots=1, cons=False, blocked=blocked)
        self.assertEqual(r[1]["buys"], 0)       # 10007(+4초 뒤 신호 없음): 쉬는 동안의 신호만 있었다
        r2 = L.sim_sig(d, 3, 4, n_lots=1, cons=False)
        self.assertEqual(r2[1]["buys"], 2)
        self.assertEqual(L.sim_pool3(d, 3, 5, 10, 2.0, 1, cons=False, blocked=blocked)[1], 0)

    def test_scalp_rescue_without_events_equals_the_plain_scalp(self):
        d = day((0, 10000), (1, 10003), (1, 10006), (2, 10004), (3, 10012), (4, 10012), (6, 9990), (9, 9996), (12, 10020), (15, 10001))
        for cons in (True, False):
            self.assertAlmostEqual(L.sim_scalp_rescue(d, [], 3, 4, n_lots=3, cons=cons)[0], L.sim_sig(d, 3, 4, n_lots=3, cons=cons)[0], places=6)

    def test_scalp_rescue_pools_stuck_lots_and_escapes(self):
        # 10003, 10006 두 주가 물린다 → 9:00:10에 타점: 9980에서 2배(4주)를 더 사서 6주 평균 9988.17 → +3칸인 9992에 전부 매도
        d = day((0, 10000), (1, 10003), (2, 10000), (3, 10006), (5, 9990), (10, 9980), (20, 9992), (21, 9950))
        ev = [(9 * 3600 + 10, "turn", 31.0)]
        pnl, info = L.sim_scalp_rescue(d, ev, 3, 20, n_lots=5, k=2.0, g_exit=3, min_under=10, min_lots=2, cons=False)
        # 탈출한 그 체결(9992)이 저점 9980에서 12칸 위라 틱띠기 신호이기도 하다 → 1주를 다시 사고, 장 끝에 9949에 정리된다
        cost = 10003 + 10006 + 4 * 9980
        want = ((6 * 9992 - cost) * TICK - (cost + 6 * 9992) * TICK * FEE
                - 9992 * TICK * FEE + (9949 - 9992) * TICK - 9949 * TICK * FEE)
        self.assertEqual((info["buys"], info["wins"], info["rescues"], info["escapes"], info["left"], info["peak"]), (3, 0, 1, 1, 1, 6.0))
        self.assertAlmostEqual(pnl, want, places=6)

    def test_rsi_events(self):
        # 15분 동안 내리기만 하면 RSI = 0, 그 뒤 크게 오르면 기준 위로 되돌아온다
        tv = [(9 * 3600 + 60 * i, 0, 0, 0, 10000 - 10 * i, 1) for i in range(16)] + [(9 * 3600 + 60 * 16, 0, 0, 0, 10200, 1)]
        ev = L.rsi_events(tv, tf=1, n=14, th=30)
        self.assertEqual([(e[0], e[1]) for e in ev], [(9 * 3600 + 60 * 17, "turn")])

    def test_sim_sig2_equals_sim_sig_without_options_and_handles_stuck_lots(self):
        d = day((0, 10000), (1, 10003), (1, 10006), (2, 10004), (3, 10012), (4, 10012), (6, 9990), (9, 9996), (12, 10020), (15, 10001))
        for cons in (True, False):
            self.assertAlmostEqual(L.sim_sig2(d, 3, 4, n_lots=3, cons=cons)[0], L.sim_sig(d, 3, 4, n_lots=3, cons=cons)[0], places=6)
            self.assertAlmostEqual(L.sim_sig2(d, 3, 4, n_lots=3, cons=cons, stop=6)[0], L.sim_sig(d, 3, 4, n_lots=3, cons=cons, stop=6)[0], places=6)
        # 본전 탈출: 10003에 산 것이 20칸 내려간 뒤에는 매도 주문을 10003 + 1칸으로 낮춘다 → 10004가 찍히면 팔린다(원래 목표 10023에는 못 감)
        e = day((0, 10000), (1, 10003), (5, 9980), (9, 10004), (12, 9900))
        keep = L.sim_sig2(e, 3, 20, n_lots=1, cons=False)
        be = L.sim_sig2(e, 3, 20, n_lots=1, cons=False, be_under=20, be_g=1)
        self.assertEqual((keep[1]["wins"], keep[1]["left"]), (0, 1))
        self.assertEqual((be[1]["be"], be[1]["buys"]), (1, 2))          # 탈출한 뒤 같은 체결이 신호라 한 번 더 산다
        # 손절한 뒤 쉬기: 손절하고 나면 정한 시간 동안 다시 사지 않는다
        f = day((0, 10000), (1, 10003), (5, 9990), (6, 9994), (7, 9998), (30, 9950))
        self.assertEqual(L.sim_sig2(f, 3, 20, cons=False, stop=10)[1]["buys"], 3)
        self.assertEqual(L.sim_sig2(f, 3, 20, cons=False, stop=10, cut_cool=600)[1]["buys"], 1)

    def test_oracle_is_zero_on_a_one_way_fall(self):
        self.assertEqual(L.oracle(day((0, 10000), (1, 9990), (2, 9980))), 0.0)
        self.assertGreater(L.oracle(day((0, 10000), (5, 10100), (9, 10000), (14, 10100))), 0.0)


if __name__ == "__main__":
    unittest.main()
