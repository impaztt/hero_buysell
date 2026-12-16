"""python -m unittest discover -s tests"""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import grid_sim as G   # noqa: E402
from sim import ticks as T      # noqa: E402

FEE = G.FEE
TICK = G.TICK


class UnitPath(unittest.TestCase):
    def test_fills_jumps_and_drops_repeats(self):
        self.assertEqual(G.unit_path([10, 10, 13, 11, 11]), [10, 11, 12, 13, 12, 11])

    def test_empty(self):
        self.assertEqual(G.unit_path([]), [])


class Run(unittest.TestCase):
    def test_through_two_round_trips(self):
        # 10000에서 한 묶음 사고 시작 → 9995까지 내려가면 9996 매수 체결(한 칸 지나감)
        # → 10001에서 9996 묶음이 10000에 매도 체결 → 10005에서 10000 묶음이 10004에 매도 체결
        path = G.unit_path([10000, 9995, 10005])
        res, cap = G.run([path], g=4, n_lots=100, fill="through", eod="liq")
        pnl, rt, mx, held = res[0]
        want = (-10000 * TICK * FEE - 9996 * TICK * FEE
                + 4 * TICK - 10000 * TICK * FEE
                + 4 * TICK - 10004 * TICK * FEE)
        self.assertAlmostEqual(pnl, want, places=6)
        self.assertEqual((rt, mx, held), (2, 2, 0))
        self.assertAlmostEqual(cap, 100 * 10000 * TICK)

    def test_through_needs_one_more_tick(self):
        # 9996에 닿기만 하고 돌아오면 through에서는 매수가 안 된다, touch에서는 된다
        path = G.unit_path([10000, 9996, 10000])
        r_through, _ = G.run([path], g=4, fill="through")
        r_touch, _ = G.run([path], g=4, fill="touch")
        self.assertEqual(r_through[0][2], 1)
        self.assertEqual(r_touch[0][2], 2)
        self.assertEqual(r_touch[0][1], 1)     # 9996 → 10000 왕복 1회

    def test_liquidation_loss_on_one_way_drop(self):
        # 계속 내리기만 하면 왕복 없이 물린 묶음을 종가 한 칸 아래에 던진다
        path = G.unit_path([10000, 9980])
        res, _ = G.run([path], g=4, fill="through", eod="liq")
        pnl, rt, mx, held = res[0]
        bought = [10000, 9996, 9992, 9988, 9984]          # 9980은 9979까지 가야 체결
        want = sum(-b * TICK * FEE + (9979 - b) * TICK - 9979 * TICK * FEE for b in bought)
        self.assertEqual((rt, mx, held), (0, 5, 5))
        self.assertAlmostEqual(pnl, want, places=6)

    def test_max_lots_and_multiplier(self):
        path = G.unit_path([10000, 9900])
        res, cap = G.run([path], g=4, n_lots=3, mult=2.0, fill="touch", eod="carry")
        self.assertEqual(res[0][2], 3)
        self.assertAlmostEqual(cap, (1 + 2 + 4) * 10000 * TICK)

    def test_carry_keeps_lots_next_day(self):
        d1 = G.unit_path([10000, 9990])
        d2 = G.unit_path([9990, 10010])
        res, _ = G.run([d1, d2], g=4, fill="touch", eod="carry")
        self.assertEqual(res[0][3], 3)          # 10000, 9996, 9992 보유로 마감
        self.assertEqual(res[1][1], 3)          # 다음 날 오르면서 세 묶음 모두 익절
        self.assertEqual(res[1][3], 0)

    def test_carry_counts_overnight_gap(self):
        # 세 묶음을 들고 마감(종가 9990) → 다음 날 9980에 시작해 9985로 끝나면, 그날 손익은 3묶음 × (9985 − 9990)칸
        d1 = G.unit_path([10000, 9990])
        d2 = G.unit_path([9980, 9985])
        res, _ = G.run([d1, d2], g=4, fill="touch", eod="carry", fee=0.0)
        self.assertAlmostEqual(res[0][0], (-10 - 6 - 2) * TICK)
        self.assertAlmostEqual(res[1][0], 3 * (9985 - 9990) * TICK)
        self.assertAlmostEqual(res[0][0] + res[1][0], sum(9985 - b for b in (10000, 9996, 9992)) * TICK)   # 이틀 합 = 최종 평가 손익

    def test_round_trip_net(self):
        self.assertAlmostEqual(G.round_trip_net(50000, 4), 20 - (100000 + 20) * FEE)
        self.assertLess(G.round_trip_net(50000, 3), 0.01)      # 3칸은 수수료와 거의 같다
        self.assertGreater(G.round_trip_net(50000, 4), 4)


class Ticks(unittest.TestCase):
    def test_load_and_filter_session(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "kiwoom_ticks_122630_20261215.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["time", "price", "qty"])
                w.writerows([["085959", 50000, 1], ["090000", 50000, 10], ["090001", "+50010", 3], ["151959", 50005, 2], ["152000", 50000, 9], ["153000", 50100, 99]])
            with open(os.path.join(d, "today_122630_20261215.csv"), "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([["time", "price", "qty", "ask", "bid", "acml_vol"], ["090000", 1, 1, 0, 0, 0]])
            with open(os.path.join(d, "ticks_122630_20261216.csv"), "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([["recv", "STCK_CNTG_HOUR", "STCK_PRPR", "CNTG_VOL"], ["x", "093000", "50020", "7"]])
            days = T.load_days(d, "122630")
        self.assertEqual(list(days), ["20261215", "20261216"])
        src, rows = days["20261215"]
        self.assertEqual(src, "kiwoom_ticks")                       # 같은 날이면 키움 파일 우선
        self.assertEqual(rows, [(90000, 50000, 10), (90001, 50010, 3), (151959, 50005, 2)])
        self.assertEqual(days["20261216"], ("ticks", [(93000, 50020, 7)]))
        self.assertEqual(T.to_levels(rows, 5), ([10000, 10002, 10001], 0))

    def test_midpoint_prints_are_dropped(self):
        rows = [(90000, 50000, 1), (90000, 50002, 1), (90001, 50005, 1)]       # 50002 = 중간가 체결
        self.assertEqual(T.to_levels(rows, 5), ([10000, 10001], 1))

    def test_broken_day(self):
        ok = [(90000, 50000, 1), (90001, 50600, 1), (90002, 49900, 1)]         # 1.2%, 1.4% — 실제로 있는 크기
        bad = [(90000, 46710, 1), (90001, 53855, 1), (90001, 46710, 1)]        # 다른 날 체결이 섞임
        self.assertEqual(T.broken(ok), 0)
        self.assertEqual(T.broken(bad), 2)


if __name__ == "__main__":
    unittest.main()
