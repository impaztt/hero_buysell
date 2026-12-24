"""멈춤 규칙 알림(live/alerts.py): 알리기만 하고, 등록한 식(R3)대로 셈하는지."""
import math
import unittest

from live import alerts as A


def state(gen_eq, trades=(), pen_eq=()):
    return {"cap": 10_000_000, "acc": {"gen": {"eq": [list(x) for x in gen_eq], "trades": list(trades)},
                                       "pen": {"eq": [list(x) for x in pen_eq], "trades": []}}}


class Drawdown(unittest.TestCase):
    def test_no_alert_at_start(self):
        r = A.check(state([("20261223", 10_050_000, 0.5)]))
        self.assertEqual(r["msgs"], [])
        self.assertEqual(r["acc"]["gen"]["level"], 0)
        self.assertEqual(r["acc"]["gen"]["dd"], 0.0)

    def test_peak_is_at_least_the_starting_money(self):
        r = A.check(state([("20261223", 9_500_000, -5.0)]))             # 한 번도 오르지 못했어도 처음 돈이 고점
        self.assertEqual(r["acc"]["gen"]["peak"], 10_000_000)
        self.assertEqual(r["acc"]["gen"]["dd"], -5.0)

    def test_minus_12_and_minus_18(self):
        eq = [("20261223", 11_000_000, 10.0), ("20261224", 9_690_000, -11.9)]     # 고점 1,100만 → −11.91%
        self.assertEqual(A.check(state(eq))["acc"]["gen"]["level"], 0)
        eq[1] = ("20261224", 9_680_000, -12.0)                                    # −12.0%
        r = A.check(state(eq))
        self.assertEqual(r["acc"]["gen"]["level"], 12)
        self.assertEqual(len(r["msgs"]), 1)
        self.assertIn("자동으로는 아무것도 하지 않습니다", r["msgs"][0])
        eq[1] = ("20261224", 9_000_000, -18.2)
        self.assertEqual(A.check(state(eq))["acc"]["gen"]["level"], 18)

    def test_recovery_clears_the_alert_but_keeps_the_worst(self):
        eq = [("20261223", 11_000_000, 10.0), ("20261224", 9_000_000, -18.2), ("20261228", 10_900_000, 21.1)]
        r = A.check(state(eq))["acc"]["gen"]
        self.assertEqual(r["level"], 0)
        self.assertAlmostEqual(r["worst"], -18.18, places=2)

    def test_each_account_separately(self):
        r = A.check(state([("20261223", 10_000_000, 0.0)], pen_eq=[("20261223", 8_700_000, -13.0)]))
        self.assertEqual(r["acc"]["gen"]["level"], 0)
        self.assertEqual(r["acc"]["pen"]["level"], 12)
        self.assertNotIn("cusum", r["acc"]["pen"])                      # 누적 검사는 일반 계좌 낮 거래만


class Cusum(unittest.TestCase):
    def test_formula_one_step(self):
        n0, m0, s0 = A.HIST
        x = -2.0
        s1, s2, n = n0 * m0 + x, (n0 - 1) * s0 ** 2 + n0 * m0 ** 2 + x * x, n0 + 1
        var = (s2 - s1 * s1 / n) / (n - 1)
        S, top, sd = A.cusum([x])
        self.assertAlmostEqual(S, A.M / var * (A.M / 2 - x), places=12)
        self.assertAlmostEqual(sd, math.sqrt(var), places=12)

    def test_good_trades_keep_it_at_zero(self):
        S, top, _ = A.cusum([1.0, 0.5, 2.0, 0.4])
        self.assertEqual((S, top), (0.0, 0.0))

    def test_losing_run_rings_and_only_day_trades_count(self):
        day = [{"leg": "day", "pct": -2.0} for _ in range(20)]
        night = [{"leg": "night", "pct": -5.0} for _ in range(20)]
        quiet = A.check(state([("20261223", 10_000_000, 0.0)], trades=night))
        self.assertEqual(quiet["acc"]["gen"]["n_day"], 0)
        self.assertEqual(quiet["msgs"], [])
        loud = A.check(state([("20261223", 10_000_000, 0.0)], trades=day + night))
        self.assertEqual(loud["acc"]["gen"]["n_day"], 20)
        self.assertGreaterEqual(loud["acc"]["gen"]["cusum"], A.H)
        self.assertTrue(any("누적 검사" in m for m in loud["msgs"]))

    def test_first_ring_takes_many_trades(self):
        """한두 번의 손실로는 울리지 않는다(−2%가 이어져도 열 번은 넘어야)."""
        n = next(i for i in range(1, 60) if A.cusum([-2.0] * i)[0] >= A.H)
        self.assertGreater(n, 10)


class Empty(unittest.TestCase):
    def test_empty_ledger(self):
        self.assertEqual(A.check({"acc": {}}), {"acc": {}, "msgs": []})
        self.assertEqual(A.check({})["msgs"], [])


if __name__ == "__main__":
    unittest.main()
