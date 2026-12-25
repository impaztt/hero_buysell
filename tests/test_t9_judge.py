"""팀 9의 공통 채점기(sim/t9/judge.py). 자료 없이 돈다."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sim.t9 import judge as J   # noqa: E402


class Judge(unittest.TestCase):
    def test_same_series_has_no_difference(self):
        rows = [("202401%02d" % (k + 1), 1.0 if k % 2 else -1.0, 1.0 if k % 2 else -1.0) for k in range(20)]
        s = J.one(rows, boot=200)
        self.assertEqual((s["diff"], s["t"], s["changed"]), (0.0, 0.0, 0))
        self.assertEqual(s["ci"], [0.0, 0.0])

    def test_difference_and_its_pieces(self):
        rows = [("2024%02d01" % (k + 1), 0.0, 1.0) for k in range(6)] + [("2025%02d01" % (k + 1), 0.0, -0.5) for k in range(6)]
        s = J.one(rows, boot=500)
        self.assertAlmostEqual(s["diff"], 3.0)
        self.assertEqual(s["half"], [6.0, -3.0])
        self.assertAlmostEqual(s["years"]["2025"]["diff"], -3.0)
        self.assertAlmostEqual(s["diff_ex10"], -1.0)            # 가장 좋았던 10일(1.0 여섯 + −0.5 넷)을 빼면
        self.assertAlmostEqual(s["diff_ex3"], 0.0)              # 3일만 빼면
        self.assertEqual(s["k20"], 2)                           # 바뀐 12일의 20%
        self.assertAlmostEqual(s["diff_ex20pct"], 1.0)
        self.assertEqual((s["worst_base"], s["worst_cand"]), (0.0, -0.5))
        self.assertAlmostEqual(s["mdd_cand"], -3.0)

    def test_split_and_threshold(self):
        rows = [("202506%02d" % (k + 1), 0.0, 0.1) for k in range(10)] + [("202507%02d" % (k + 1), 0.0, 0.1) for k in range(5)]
        j = J.judge(rows, split="20250630", tests=40, boot=100)
        self.assertEqual((j["find"]["n"], j["after"]["n"]), (10, 5))
        self.assertAlmostEqual(J.t_needed(1), 1.645, places=3)
        self.assertGreater(J.t_needed(40), 3.0)
        self.assertGreater(J.t_needed(300), J.t_needed(40))

    def test_same_volatility_baseline(self):
        # 후보 = 기준의 절반: 돈만 줄인 것과 똑같다 → 같은 흔들림의 자와 합 · 폭 · 가장 나쁜 날이 같아야 한다
        base = [2.0, -4.0, 1.0, 3.0, -2.0, 4.0]
        rows = [("202601%02d" % (k + 1), x, x / 2) for k, x in enumerate(base)]
        s = J.one(rows, boot=0)
        self.assertAlmostEqual(s["eq_k"], 0.5)
        self.assertAlmostEqual(s["eq_sum"], s["cand"])
        self.assertAlmostEqual(s["eq_mdd"], s["mdd_cand"])
        self.assertAlmostEqual(s["eq_worst"], s["worst_cand"])
        self.assertIn("× 0.50", J.line_eq(s))
        same = J.one([(d, x, x) for d, x, _ in rows], boot=0)
        self.assertIsNone(J.line_eq(same))                      # 흔들림이 같으면 줄을 내지 않는다

    def test_drawdown(self):
        self.assertEqual(J.mdd([1, -3, 2, -1]), -3.0)
        self.assertEqual(J.mdd([1, 1, 1]), 0.0)

    def test_load_skips_bad_rows(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x.csv")
            with open(p, "w", encoding="utf-8") as f:
                f.write("d,base,cand\n2024-01-03,1.0,2.0\n20240102,0.5,0.5\n나쁜 줄,,\n")
            self.assertEqual(J.load(p), [("20240102", 0.5, 0.5), ("20240103", 1.0, 2.0)])


if __name__ == "__main__":
    unittest.main()
