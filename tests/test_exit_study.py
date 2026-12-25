"""매도 규칙 비교(sim/exit_study.py)와 사팔사팔의 파는 법 껍데기(sim/sapal_strats/x_exit.py). 받아 둔 자료 없이 돈다(만든 봉으로만)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sim import exit_study as X      # noqa: E402
from sim import sapal_buyday as SB   # noqa: E402
from sim import sapal_min as SM      # noqa: E402

PX, V5, TK = 10000.0, 2.0, 5          # 산 값 · 하루 폭 2%(0.5폭 = 1% = 100원) · 한 칸


def go(rule, bars, close=10050.0):
    return X.sim_exit(rule, PX, V5, TK, bars, close)


class SimExit(unittest.TestCase):
    def test_no_rule_sells_at_close(self):
        self.assertEqual(go({}, [("1000", 10000, 10100, 9000, 9500), ("close", 9500, 10060, 9400, 10050)]), (10050.0, "close", "close"))

    def test_stop_fills_one_tick_below_the_line(self):
        s, why, t = go({"stop": 0.5}, [("1000", 10000, 10050, 9890, 9950)])
        self.assertEqual((s, why, t), (9900 - TK, "stop", "1000"))

    def test_stop_through_a_gap_fills_at_the_open(self):
        s, why, _ = go({"stop": 0.5}, [("1000", 10000, 10050, 9950, 9960), ("1100", 9850, 9870, 9800, 9860)])
        self.assertEqual((s, why), (9850 - TK, "stop"))

    def test_take_needs_one_tick_through(self):
        self.assertEqual(go({"take": 1.0}, [("1000", 10000, 10200, 9990, 10100)])[1], "close")
        self.assertEqual(go({"take": 1.0}, [("1000", 10000, 10205, 9990, 10100)]), (10200.0, "take", "1000"))

    def test_stop_wins_when_both_touch_in_one_bar(self):
        self.assertEqual(go({"stop": 0.5, "take": 1.0}, [("1000", 10000, 10300, 9800, 10000)])[1], "stop")

    def test_trail_uses_highs_up_to_the_previous_bar(self):
        # 첫 봉에서 10,300까지 올랐다가 10,150으로 내려와도 그 봉에서는 팔지 않는다(선은 앞 봉까지의 고가로)
        bars = [("1000", 10000, 10300, 10150, 10250), ("1100", 10250, 10260, 10190, 10200)]
        s, why, t = go({"trail": 0.5}, bars)
        self.assertEqual((why, t), ("stop", "1100"))
        self.assertAlmostEqual(s, 10300 * 0.99 - TK)

    def test_trail_after_waits_for_the_rise(self):
        bars = [("1000", 10000, 10050, 9890, 9950), ("1100", 9950, 9990, 9700, 9750)]
        self.assertEqual(go({"trail": 0.5, "trail_after": 1.0}, bars, close=9750.0)[1], "close")
        self.assertEqual(go({"trail": 0.5}, bars, close=9750.0)[1], "stop")

    def test_time_exit_and_cut(self):
        bars = [("1000", 10000, 10100, 9950, 10080), ("1100", 10080, 10090, 9900, 9990), ("1200", 9990, 10000, 9900, 9950)]
        self.assertEqual(go({"at": "1100"}, bars), (9990 - TK, "time", "1100"))
        self.assertEqual(go({"cut_at": "1000"}, bars)[1], "close")                 # 10시에는 산 값 위라 그대로
        self.assertEqual(go({"cut_at": "1100"}, bars), (9990 - TK, "cut", "1100"))
        self.assertEqual(go({"cut_at": "1100", "cut_below": -0.5}, bars)[1], "close")  # −0.5폭(9,900)보다는 위

    def test_lock_moves_the_stop_to_breakeven(self):
        bars = [("1000", 10000, 10120, 10010, 10100), ("1100", 10100, 10110, 9990, 10020)]
        self.assertEqual(go({"lock": 0.5}, bars), (10000 - TK, "stop", "1100"))
        s, why, _ = go({"lock": 0.5, "lock_to": 0.25}, bars)
        self.assertEqual(why, "stop")
        self.assertAlmostEqual(s, 10050 - TK)
        self.assertEqual(go({"lock": 1.0}, bars)[1], "close")                       # 1.0폭(10,200)에 닿지 않았다

    def test_opening_range_low(self):
        bars = [("1000", 10000, 10100, 9950, 10050), ("1100", 10050, 10060, 9946, 10000), ("1200", 10000, 10010, 9940, 9960)]
        s, why, t = go({"orb": "1000"}, bars)                                       # 선 = 9,950 − 한 칸 = 9,945
        self.assertEqual((s, why, t), (9945 - TK, "stop", "1200"))

    def test_indicator_sells_only_with_minute_bars(self):
        ind = {"rsi1": 90.0, "rsi5": 60.0, "vwap": 10000.0, "ma60": None, "ma120": None, "vr": 1.0}
        bars = [("0931", 10000, 10060, 9990, 10050, 100, ind)]
        self.assertEqual(go({"rsi1": 85}, bars), (10050 - TK, "rsi", "0931"))
        self.assertEqual(go({"rsi5": 85}, bars)[1], "close")
        self.assertEqual(go({"rsi1": 85}, [b[:6] for b in bars])[1], "close")       # 지표가 없는 봉(1시간봉)에서는 무시
        down = [("0931", 10000, 10010, 9900, 9950, 900, dict(ind, vr=9.0))]
        self.assertEqual(go({"volsell": 8}, down), (9950 - TK, "vol", "0931"))
        self.assertEqual(go({"volsell": 8}, [down[0][:6] + (dict(ind, vr=9.0, vwap=9900.0),)])[1], "close")   # 평균가 위면 안 판다

    def test_ret_takes_the_fee_on_both_sides(self):
        self.assertAlmostEqual(X.ret(10000, 10000), -0.03, places=3)
        self.assertAlmostEqual(X.ret(10000, 10100), 1.0 - 0.03, places=2)

    def test_mix_is_the_weighted_sum(self):
        g = {"px": PX, "v5": V5, "tk": TK, "c": 10050.0}
        bars = [("1000", 10000, 10205, 9990, 10100)]
        half, _, _ = X.day_ret({"mix": [(0.5, {"take": 1.0}), (0.5, {})]}, g, bars)
        self.assertAlmostEqual(half, 0.5 * X.ret(PX, 10200) + 0.5 * X.ret(PX, 10050))


class Indicators(unittest.TestCase):
    def test_rsi(self):
        up = X.rsi_series([100 + k for k in range(20)])
        self.assertEqual(up[:14], [None] * 14)
        self.assertEqual(up[14], 100.0)
        self.assertEqual(X.rsi_series([100 - k for k in range(20)])[-1], 0.0)
        z = X.rsi_series([100, 101] * 15)
        self.assertTrue(40 < z[-1] < 60)

    def test_with_ind_keeps_the_bars_and_uses_only_the_past(self):
        first = ("0901", 100, 101, 99, 100, 10)
        bars = [("%04d" % (902 + k), 100 + k, 101 + k, 99 + k, 100 + k + 1, 10 + k) for k in range(30)]
        a = X.with_ind(first, bars)
        self.assertEqual([b[:6] for b in a], [tuple(b) for b in bars])
        b = X.with_ind(first, bars[:10] + [("0912", 1, 1, 1, 1, 99999)])
        self.assertEqual([x[6] for x in a[:10]], [x[6] for x in b[:10]])           # 뒤의 봉을 바꿔도 앞의 지표는 그대로
        self.assertAlmostEqual(a[0][6]["vwap"], (100 * 10 + (101 + 99 + 101) / 3 * 10) / 20)
        self.assertIsNone(a[0][6]["rsi1"])
        self.assertIsNone(a[10][6]["ma60"])

    def test_rule_names_are_unique(self):
        for minute in (False, True):
            names = [n for _, n, _ in X.rules(minute)]
            self.assertEqual(len(names), len(set(names)))
        self.assertEqual(X.rules()[0][2], {})


def day(closes, t0=901):
    """종가 열로 1분봉을 만든다(시가 = 앞 종가, 고 · 저 = 둘 가운데 큰 · 작은 값)."""
    bars, prev = [], closes[0]
    for k, c in enumerate(closes):
        bars.append(("%04d" % (t0 + k), prev, max(prev, c), min(prev, c), c, 100))
        prev = c
    return SM.Day("TEST", "20260105", bars)


def run(prm, closes):
    m = SM.load_strategy(os.path.join(os.path.dirname(SM.__file__), "sapal_strats", "x_exit.py"))
    d = day(closes)
    return SM.run_day(m.make(dict(m.PARAMS, **prm)), d, {d.d: d.bars})


class ScalpExit(unittest.TestCase):
    UP = [5000, 4990, 5010, 5030, 5060, 5100, 5120, 5100, 5060, 5040, 5040]     # 4,990에서 4칸 오른 5,010에 사서 5,015

    def test_same_as_base_when_only_the_limit_is_set(self):
        base = SM.load_strategy(os.path.join(os.path.dirname(SM.__file__), "sapal_strats", "m_base.py"))
        d = day(self.UP)
        want = SM.run_day(base.make(dict(base.PARAMS, up=3, g=5)), d, {d.d: d.bars})
        got = run({"inner_params": {"up": 3}, "g": 5}, self.UP)
        self.assertEqual(got, want)
        self.assertIn("limit", [t[5] for t in got[1]])

    def test_no_limit_holds_to_the_end(self):
        pnl, tr = run({"inner_params": {"up": 3}, "g": None}, self.UP)
        self.assertEqual({t[5] for t in tr}, {"eod"})

    def test_trail_sells_at_the_close_one_tick_down(self):
        pnl, tr = run({"inner_params": {"up": 3}, "g": None, "trail": 8}, self.UP)
        first = tr[0]
        self.assertEqual((first[1], first[5]), (5015, "market"))
        self.assertEqual(first[3], 5060 - 5)                       # 고점 5,120에서 8칸(40원) 아래로 내려온 분의 종가 − 한 칸

    def test_trail_waits_until_armed(self):
        flat = [5000, 4990, 5010, 5020, 5000, 4990, 4990]
        self.assertEqual(run({"inner_params": {"up": 3}, "g": None, "trail": 3, "arm": 12}, flat)[1][0][5], "eod")
        self.assertEqual(run({"inner_params": {"up": 3}, "g": None, "trail": 3}, flat)[1][0][5], "market")

    def test_stop_time_and_breakeven(self):
        down = [5000, 4990, 5010, 5000, 4980, 4960, 4960]
        t = run({"inner_params": {"up": 3}, "g": 5, "stop": 5}, down)[1][0]
        self.assertEqual((t[3], t[5]), (4980 - 5, "market"))        # 5,015에서 5칸 아래(4,990) 밑으로 끝난 첫 분
        t = run({"inner_params": {"up": 3}, "g": 5, "tmax": 2}, down)[1][0]
        self.assertEqual((t[2] - t[0], t[5]), (2, "market"))
        be = [5000, 4990, 5010, 5045, 5020, 5010, 5010]             # 5칸(5,040) 넘게 올랐다가 산 값 아래로
        t = run({"inner_params": {"up": 3}, "g": 30, "be": 5}, be)[1][0]
        self.assertEqual((t[3], t[5]), (5010 - 5, "market"))
        self.assertEqual(run({"inner_params": {"up": 3}, "g": 30, "be": 12}, be)[1][0][5], "eod")

    def test_exit_list(self):
        m = SM.load_strategy(os.path.join(os.path.dirname(SM.__file__), "sapal_strats", "x_exit.py"))
        names = [n for n, _ in SB.EXITS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(SB.EXITS[0][1], {"g": 5})
        for _, prm in SB.EXITS:
            self.assertLessEqual(set(prm), set(m.PARAMS))


class Align(unittest.TestCase):
    """분배금으로 고친 일봉과 실제 값인 장중 봉을 그날 시가에 맞춘다(팀 9가 찾은 어긋남)."""

    def test_hour_bars_are_scaled_to_the_daily_open(self):
        G = [{"d": "20240105", "o": 9950.0}]
        P = {"20240105": [("1000", 10000.0, 10100.0, 9900.0, 10050.0), ("1100", 10050.0, 10200.0, 10000.0, 10150.0)], "20240108": [("1000", 1.0, 2.0, 0.5, 1.5)]}
        A = X.align(P, G)
        self.assertAlmostEqual(A["20240105"][0][1], 9950.0)
        self.assertAlmostEqual(A["20240105"][1][4], 10150.0 * 0.995)
        self.assertEqual(A["20240105"][1][0], "1100")
        self.assertEqual(A["20240108"], P["20240108"])                   # 산 날이 아니면 그대로

    def test_minute_bars_keep_volume_and_indicators_slot(self):
        G = [{"d": "20260105", "o": 5000.0}]
        P = {"20260105": (("0900", 5050.0, 5060.0, 5040.0, 5055.0, 1000.0), [("0902", 5055.0, 5070.0, 5050.0, 5065.0, 300.0)])}
        first, bars = X.align(P, G)["20260105"]
        k = 5000.0 / 5050.0
        self.assertAlmostEqual(first[1], 5000.0)
        self.assertAlmostEqual(bars[0][2], 5070.0 * k)
        self.assertEqual((first[5], bars[0][5]), (1000.0, 300.0))        # 거래량은 그대로

    def test_same_open_changes_nothing(self):
        G = [{"d": "20240105", "o": 10000.0}]
        P = {"20240105": [("1000", 10000.0, 10100.0, 9900.0, 10050.0)]}
        self.assertEqual(X.align(P, G)["20240105"][0], ("1000", 10000.0, 10100.0, 9900.0, 10050.0))

    def test_unaligned_bars_would_bias_a_time_sale(self):
        # 실제 값이 일봉보다 0.5% 높게 적혀 있으면 '11시에 판다'가 그만큼 좋아 보인다. 맞추면 사라진다.
        g = {"d": "20240105", "o": 10000.0}
        raw = {"20240105": [("1000", 10050.0, 10050.0, 10050.0, 10050.0), ("1100", 10050.0, 10050.0, 10050.0, 10050.0)]}
        sell_raw = X.sim_exit({"at": "1100"}, 10000.0, 2.0, 5, raw["20240105"], 10000.0)[0]
        sell_fix = X.sim_exit({"at": "1100"}, 10000.0, 2.0, 5, X.align(raw, [g])["20240105"], 10000.0)[0]
        self.assertAlmostEqual(sell_raw - sell_fix, 50.0)


if __name__ == "__main__":
    unittest.main()
