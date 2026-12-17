"""python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import lab as L          # noqa: E402
from sim import rules as R        # noqa: E402
from sim import signal_sim as S   # noqa: E402

TICK = L.TICK
T0 = 9 * 3600


def make(prints):
    """(09:00 뒤 몇 초, 칸) 체결 열 → (prepare() 결과, 1분봉)"""
    day = S.prepare([(90000 + s // 60 * 100 + s % 60, lv * TICK, 1) for s, lv in prints])
    bars = {}
    for s, lv in prints:
        b = bars.setdefault(s // 60, [lv, lv, lv, lv, 0])
        b[1], b[2], b[3], b[4] = max(b[1], lv), min(b[2], lv), lv, b[4] + 1
    tv = [(T0 + 60 * m, b[0] * TICK, b[1] * TICK, b[2] * TICK, b[3] * TICK, b[4]) for m, b in sorted(bars.items())]
    return day, tv


PRINTS = [(0, 10000), (1, 10003), (5, 10006), (20, 10004), (40, 10012), (61, 10005), (70, 10008), (95, 10015),
          (121, 10000), (130, 10003), (150, 10010), (185, 9990), (200, 9994), (230, 10001)]


def spec(*exc, **base):
    b = {"up": 3, "g": 4, "lots": 3}
    b.update(base)
    return R.compile_rules({"base": b, "exceptions": [{"name": "r%d" % i, "when": w, "do": d} for i, (w, d) in enumerate(exc)]})


class Rules(unittest.TestCase):
    def setUp(self):
        self.day, self.tv = make(PRINTS)
        self.feats = R.minute_features(self.tv)

    def run_(self, rules, cons=False):
        return R.run_day(self.day, self.tv, self.feats, rules, cons)

    def test_without_exceptions_equals_the_plain_scalp(self):
        for cons in (True, False):
            self.assertAlmostEqual(self.run_(spec(), cons)["pnl"], L.sim_sig(self.day, 3, 4, n_lots=3, cons=cons)[0], places=6)

    def test_stop_day_after_the_first_minute(self):
        plain, stopped = self.run_(spec()), self.run_(spec(("t >= 1", {"stop_day": True})))
        first_minute = L.sim_sig(S.prepare([(90000 + s, lv * TICK, 1) for s, lv in PRINTS if s < 60]), 3, 4, n_lots=3, cons=False)[1]["buys"]
        self.assertEqual(stopped["buys"], first_minute)          # 첫 1분에 산 것까지만
        self.assertLess(stopped["buys"], plain["buys"])
        self.assertEqual(stopped["fired"]["r0"], len(self.tv) - 1)   # 마지막 봉이 끝난 뒤에는 체결이 없어 다시 보지 않는다

    def test_missing_values_never_match_and_bad_arithmetic_is_false(self):
        r = self.run_(spec(("r30 <= -1", {"stop_day": True}), ("r30 > -1", {"stop_day": True}), ("r30 + 1 > 0", {"stop_day": True})))
        self.assertEqual(sum(r["fired"].values()), 0)             # 30분이 안 지나 r30이 없다
        self.assertAlmostEqual(r["pnl"], self.run_(spec())["pnl"], places=6)

    def test_cut_all_sells_everything_at_the_minute_boundary(self):
        r = self.run_(spec(("held >= 1 and t == 3", {"cut_all": True, "stop_day": True})))
        self.assertGreaterEqual(r["cuts"], 1)
        self.assertEqual(r["left"], 0)

    def test_later_rules_override_and_params_reset_each_minute(self):
        a = self.run_(spec(("t >= 1", {"g": 2}), ("t >= 1", {"g": 9})))
        b = self.run_(spec(("t >= 1", {"g": 9})))
        self.assertAlmostEqual(a["pnl"], b["pnl"], places=6)

    def test_day_level_rule_applies_from_the_first_print(self):
        feats = [dict(f, gap=-3.0) for f in self.feats]
        r = R.run_day(self.day, self.tv, feats, spec(("gap <= -2", {"stop_day": True})), False)
        self.assertEqual((r["buys"], r["pnl"]), (0, 0.0))              # 장 시작 전에 걸러져 하나도 사지 않는다
        r = R.run_day(self.day, self.tv, feats, spec(("no_such_value < 1", {"stop_day": True})), False)
        self.assertEqual(r["buys"], self.run_(spec())["buys"])        # 없는 이름을 쓴 조건은 거짓

    def test_features(self):
        f = self.feats
        self.assertEqual((f[0]["t"], f[0]["hhmm"], f[2]["t"]), (1, 901, 3))
        self.assertAlmostEqual(f[0]["day_ret"], (10012 / 10000 - 1) * 100)
        self.assertFalse(f[0]["r5"] > -100)                        # 아직 값이 없다


class QueueFill(unittest.TestCase):
    """줄 서기 체결: 매도호가에 사고, 건 값에 매수 체결이 앞줄만큼 쌓이거나 그 값을 넘어서 찍혀야 팔린다."""
    ROWS = [(90000, 5000, 100), (90000, 5000, 20),      # 같은 초 같은 값은 하나로 합친다(수량 120)
            (90001, 5005, 50),                           # 한 칸 위: 매수 체결 → 신호, 5005에 사서 5010에 매도
            (90005, 5010, 30),                           # 매도 값에 매수 체결 30주. 신호 → 5010에 사서 5015에 매도
            (90009, 5010, 25),                           # 같은 값에 25주 더(방향은 직전을 따른다)
            (90015, 5005, 10),                           # 한 칸 아래: 매도 체결
            (90020, 5020, 5)]                            # 5015를 넘어섰다. 신호 → 5020에 사서 장 끝에 남는다

    def run_(self, queue):
        log = []
        r = R.run_day(R.prepare_q(self.ROWS), [(T0, 0, 0, 0, 0, 0)], [], R.compile_rules({"base": {"up": 1, "g": 1, "lots": 10}}), queue=queue, log=log)
        return r, log

    def test_prepare_q_merges_volume_and_infers_side(self):
        d = R.prepare_q(self.ROWS)
        self.assertEqual(d[1], [1000, 1001, 1002, 1002, 1001, 1004])
        self.assertEqual(d[5], [120, 50, 30, 25, 10, 5])
        self.assertEqual(d[6], [1, 1, 1, 1, -1, 1])

    def test_sell_fills_when_the_queue_ahead_is_eaten(self):
        r, log = self.run_(50)                           # 30 + 25주로 앞줄 50주가 사라진다
        self.assertEqual((r["buys"], r["wins"], r["left"]), (3, 2, 1))
        self.assertEqual(log[0], (T0 + 1, 1001, T0 + 9, 1002, "win"))
        self.assertEqual(log[1], (T0 + 5, 1002, T0 + 20, 1003, "win"))
        self.assertEqual(log[2][3:], (1003, "eod"))      # 마지막이 매수 체결이라 매수호가는 한 칸 아래
        gross = (1 + 1 - 1) * TICK
        fees = (1001 + 1002 + 1002 + 1003 + 1004 + 1003) * TICK * L.FEE
        self.assertAlmostEqual(r["pnl"], gross - fees, places=6)

    def test_longer_queue_waits_for_a_print_above(self):
        r, log = self.run_(100)                          # 55주로는 모자라다 → 5020이 찍힐 때 넘어서 체결
        self.assertEqual((r["buys"], r["wins"], r["left"]), (3, 2, 1))
        self.assertEqual(log[0], (T0 + 1, 1001, T0 + 20, 1002, "win"))


class Rescue(unittest.TestCase):
    """물타기와 한꺼번에 탈출: 물린 것과 새로 산 것을 한 묶음으로 합쳐 평균 산 값 + escape칸에서 한 번에 판다."""
    PRINTS = [(0, 1000), (1, 1003), (5, 1000), (20, 995), (40, 990),     # 1003에 1주 사고 물림
              (61, 990),                                                  # 1분이 끝남: RSI 조건이 서면 여기서 물타기
              (70, 995), (95, 998), (100, 999), (130, 1001)]

    def run_(self, exc, feats=None, **base):
        day, tv = make(self.PRINTS)
        b = {"up": 3, "g": 4, "lots": 3, "max_shares": 6, "escape": 1, "escape_stop": 1}      # 탈출한 뒤에는 그날 중단(물타기만 보려고)
        b.update(base)
        rules = R.compile_rules({"base": b, "exceptions": [{"name": "r%d" % i, "when": w, "do": d} for i, (w, d) in enumerate(exc)]})
        feats = feats or [{"rsi1": 15, "t": 1}, {"rsi1": 50, "t": 2}, {"rsi1": 50, "t": 3}]
        log = []
        return R.run_day(day, tv, feats, rules, False, log=log), log

    def test_add_then_escape_all_at_once(self):
        r, log = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0})])
        self.assertEqual((r["adds"], r["escapes"], r["left"], r["buys"]), (1, 1, 0, 2))
        self.assertEqual(log[0][2:], (T0 + 95, 998, "escape"))            # 평균 996.5 → 997 + 1칸 = 998에서 둘 다 판다
        gross = (998 * 2 - (1003 + 990)) * TICK
        fees = (1003 + 990 + 998 * 2) * TICK * L.FEE
        self.assertAlmostEqual(r["pnl"], gross - fees, places=6)
        self.assertAlmostEqual(r["pct"], r["pnl"] / (6 * 1000 * TICK) * 100, places=6)   # 분모는 max_shares

    def test_lower_rsi_tier_adds_more(self):
        r, _ = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0}), ("held >= 1 and rsi1 <= 15", {"add": 3.0})])
        self.assertEqual(r["buys"], 1 + 3)                                # RSI 15: 들고 있는 1주의 3배
        r, _ = self.run_([("held >= 1 and rsi1 <= 20", {"add": 9.0})])
        self.assertEqual(r["buys"], 1 + 5)                                # max_shares 6을 넘지 않는다

    def test_no_add_without_the_condition_and_pool_is_liquidated_at_the_end(self):
        r, _ = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0})], feats=[{"rsi1": 40, "t": 1}, {"rsi1": 50, "t": 2}, {"rsi1": 50, "t": 3}])
        self.assertEqual((r["adds"], r["escapes"]), (0, 0))
        r, log = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0})], escape=30)   # 탈출 값이 너무 멀다
        self.assertEqual((r["adds"], r["escapes"], r["pool_left"]), (1, 0, 2))
        self.assertEqual(log[-1][3:], (1000, "eod"))                      # 마지막 값 1001보다 한 칸 아래에 정리

    def test_cut_all_also_sells_the_pool(self):
        r, _ = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0}), ("pool >= 2 and t == 2", {"cut_all": True, "stop_day": True})], escape=30)
        self.assertEqual((r["pool_left"], r["left"], r["cuts"]), (0, 0, 2))

    def test_add_to_buys_enough_to_pull_the_average_near_the_price(self):
        r, log = self.run_([("held >= 1 and rsi1 <= 20", {"add_to": 0.3})], max_shares=20)
        # 1003에 1주, 지금 990. 평균을 990 × 1.003 = 992.97 아래로: (1003 + 990q) / (1 + q) ≤ 992.97 → q ≥ 3.38 → 4주
        self.assertEqual(r["buys"], 1 + 4)
        self.assertEqual(log[0][2:], (T0 + 70, 994, "escape"))            # 평균 992.6 → 993 + 1칸

    def test_scalping_resumes_after_escape_unless_told_to_stop(self):
        r, _ = self.run_([("held >= 1 and rsi1 <= 20", {"add": 1.0})], escape_stop=0)
        self.assertEqual(r["escapes"], 1)
        self.assertGreater(r["buys"], 2)                                  # 탈출한 뒤 다시 틱띠기를 한다


if __name__ == "__main__":
    unittest.main()
