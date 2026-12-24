"""9시 전 예상체결가 오차 재기(sim/preopen_err.py): 원본 줄에서 값 · 시각 · 오차를 바르게 뽑는지."""
import json
import os
import tempfile
import unittest

from sim import preopen_err as P


def line(*items):
    return json.dumps({"trnm": "REAL", "data": list(items)}) + "\n"


def oh(code, t, px, ch, qty=1000):
    return {"type": "0H", "item": code, "values": {"20": t, "10": "+%d" % px, "11": "%+d" % ch, "13": str(qty)}}


def ob(code, t, px, ch, ask, op):
    return {"type": "0B", "item": code, "values": {"20": t, "10": "+%d" % px, "11": "%+d" % ch, "27": "+%d" % ask, "28": "+%d" % (ask - 5), "16": "+%d" % op}}


def oj(item, t, px, ch):
    return {"type": "0J", "item": item, "values": {"20": t, "10": "+%.2f" % px, "11": "%+.2f" % ch, "16": "+%.2f" % px}}


class Measure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = P.SH
        P.SH = self.tmp.name
        self.addCleanup(self._restore)

    def _restore(self):
        P.SH = self.old
        self.tmp.cleanup()

    def write(self, day, rows, log=()):
        with open(os.path.join(self.tmp.name, "live_record_%s.jsonl" % day), "w", encoding="utf-8") as f:
            f.writelines(rows)
        with open(os.path.join(self.tmp.name, "shadow_%s_live.jsonl" % day), "w", encoding="utf-8") as f:
            for e in log:
                f.write(json.dumps(e) + "\n")

    def normal_day(self):
        rows = [line(oh("233740", "085920", 4500, 30), oh("122630", "085921", 54000, 400), oh("229200", "085922", 11900, 35)),
                line(oh("233740", "085945", 4510, 40)),                       # 10초 전에 쓸 값(나이 5초)
                line(oh("233740", "085958", 4520, 50)),                       # 1초 전에 쓸 값
                line({"type": "0s", "item": "", "values": {"215": "3", "20": "090000", "214": "000000"}}),
                line(oh("233740", "090005", 4999, 529)),                      # 장 시작 뒤 값은 '10초 전'에 들어가면 안 된다
                line(ob("122630", "090008", 54200, 600, 54205, 54200)),
                line(ob("229200", "090014", 11930, 65, 11935, 11930)),
                line(ob("233740", "090022", 4525, 55, 4530, 4525)),
                line(oj("101", "090030", 745.65, 1.38), oj("001", "090030", 5200.64, 27.23)),
                line(ob("233740", "090036", 4515, 45, 4520, 4525)),           # 판정 순간의 매도호가 4,520
                line(ob("233740", "090041", 4500, 30, 4505, 4525)),           # 5초 뒤 4,505
                line(ob("233740", "090059", 4530, 60, 4535, 4525))]           # 시작 60초 뒤에 쓸 값
        log = [{"kind": "decision", "t": "09:00:36", "go": False, "pup2": 0.5763, "gz": 0.228, "a": 0.58, "g": 0.5, "fast": {"vol5": 5.357}, "latency_s": 14.7},
               {"kind": "early_decision", "t": "09:00:22", "at": "09:00:35", "go": True, "pup2": 0.5821, "gz": 0.228, "sure": False}]
        self.write("20270104", rows, log)
        return P.measure("20270104")

    def test_expected_price_marks_and_error(self):
        r = self.normal_day()
        c = r["codes"]["233740"]
        self.assertEqual(r["sched"], "09:00:00")
        self.assertEqual((c["p30"], c["age30"]), (4500, 10))
        self.assertEqual((c["p10"], c["age10"]), (4510, 5))
        self.assertEqual((c["p1"], c["age1"]), (4520, 1))
        self.assertEqual((c["open"], c["t_open"]), (4525, 22))
        self.assertAlmostEqual(c["e10"], (4510 / 4525 - 1) * 100, places=3)
        self.assertEqual(c["k10"], -3.0)
        self.assertEqual(c["prev"], 4470)                               # 값 − 전일비
        self.assertEqual(c["n0h"], 3)                                   # 장 시작 뒤 값은 세지 않는다

    def test_index_estimate_uses_the_runner_formula(self):
        r = self.normal_day()
        kq = r["idx"]["kq"]
        self.assertAlmostEqual(kq["prev"], 744.27, places=2)
        est = 744.27 * (11900 / 11865) ** 0.746                         # 229200의 10초 전 값(85922의 11,900)
        self.assertAlmostEqual(kq["est10"], est, places=1)
        self.assertAlmostEqual(kq["err10"], (est / 745.65 - 1) * 100, places=2)

    def test_cost_after_the_decision(self):
        r = self.normal_day()
        k = r["cost"]["233740"]
        self.assertAlmostEqual(k["dec"], (4520 / 4525 - 1) * 100, places=3)
        self.assertAlmostEqual(k["dec5"], (4505 / 4525 - 1) * 100, places=3)
        self.assertAlmostEqual(k["dec30"], (4535 / 4525 - 1) * 100, places=3)     # 판정 30초 뒤(09:01:06)의 마지막 값은 09:00:59의 4,535
        self.assertAlmostEqual(k["s60"], (4535 / 4525 - 1) * 100, places=3)
        self.assertAlmostEqual(k["assumed"], 0.027 * 5.357 + 2.5 / 4525 * 100, places=3)
        self.assertEqual(r["dec"]["go"], False)
        self.assertEqual(r["early"]["go"], True)

    def test_no_quote_for_twenty_seconds_leaves_the_cost_empty(self):
        rows = [line({"type": "0s", "item": "", "values": {"215": "3", "20": "090000", "214": "000000"}}),
                line(ob("233740", "090022", 4525, 55, 4530, 4525))]
        self.write("20270106", rows, [{"kind": "decision", "t": "09:00:50", "go": True, "a": 0.58, "g": 0.5, "fast": {"vol5": 4.0}}])
        k = P.measure("20270106")["cost"]["233740"]
        self.assertNotIn("dec", k)                                      # 판정(09:00:50) 앞 20초 안에 값이 없다(끊김) → 비워 둔다
        self.assertIn("s30", k)                                         # 09:00:30에는 8초 전 값이 있다

    def test_late_connect_is_flagged_and_left_out_of_costs(self):
        rows = [line(ob("233740", "092749", 4760, 15, 4765, 4735)), line(ob("122630", "092750", 54000, 100, 54005, 53900))]
        self.write("20270105", rows, [{"kind": "decision", "t": "15:40:00", "go": False, "a": 0.58, "g": 0.5}])
        r = P.measure("20270105")
        c = r["codes"]["233740"]
        self.assertEqual(c["open"], 4735)                               # 시가 칸의 값
        self.assertTrue(c["late"])
        self.assertNotIn("233740", r["cost"])
        self.assertNotIn("p10", c)

    def test_late_open_day_uses_ten_oclock(self):
        rows = [line(oh("233740", "095950", 4510, 40)), line(ob("233740", "100012", 4525, 55, 4530, 4525))]
        self.write("20270104", rows)
        r = P.measure("20270104")
        self.assertEqual(r["sched"], "10:00:00")
        self.assertEqual(r["codes"]["233740"]["p10"], 4510)
        self.assertEqual(r["codes"]["233740"]["t_open"], 12)

    def test_missing_day(self):
        self.assertIsNone(P.measure("20270199"))

    def test_summary_waits_for_twenty_days(self):
        r = self.normal_day()
        out = "\n".join(P.summary({"20270104": r}))
        self.assertIn("1 / 20일", out)                                  # 20일 전에는 재기만 한다
        self.assertIn("일찍 판정", out)

    def test_summary_at_twenty_days_points_to_the_registered_rule(self):
        r = self.normal_day()
        rows = {"202701%02d" % i: r for i in range(4, 24)}
        out = "\n".join(P.summary(rows))
        self.assertIn("20일이 쌓였다", out)
        self.assertIn("R8b", out)
        self.assertIn("≤ -0.05%", out)                                  # 이 날의 오차는 −0.33%(3칸 낮음) → 치우침 조건 미달


class Small(unittest.TestCase):
    def test_num_and_signed(self):
        self.assertEqual(P.num("+4495"), 4495)
        self.assertEqual(P.num("--524"), 524)
        self.assertEqual(P.signed("--524"), -524)
        self.assertEqual(P.signed("+60"), 60)
        self.assertIsNone(P.num(None))

    def test_rms(self):
        self.assertAlmostEqual(P.rms([3, -4]), (12.5) ** 0.5)
        self.assertIsNone(P.rms([]))

    def test_clear_days_and_the_band(self):
        self.assertEqual(P.clear(0.63, 0.0, 0.58, 0.5), "buy")          # 오를 가능성이 기준보다 0.04 넘게 위
        self.assertEqual(P.clear(0.30, 0.75, 0.58, 0.5), "buy")         # 간격이 기준보다 0.2 넘게 위
        self.assertEqual(P.clear(0.50, 0.10, 0.58, 0.5), "rest")        # 둘 다 넉넉히 아래
        self.assertEqual(P.clear(0.5962, 0.187, 0.58, 0.5), "wait")     # 2026-12-23: 기준 바로 위 → 9시 뒤에 판정
        self.assertEqual(P.clear(0.50, 0.40, 0.58, 0.5), "wait")        # 간격이 기준 근처면 기다린다
        self.assertEqual(P.clear(0.50, 5.0, 0.58, 99.0), "rest")        # 간격 기준을 안 쓰는 해
        self.assertEqual(P.clear(0.56, None, 0.58, 99.0), "wait")

    def test_standard_error(self):
        self.assertIsNone(P.se([1.0]))
        self.assertAlmostEqual(P.se([1.0, 3.0]), 1.0)


if __name__ == "__main__":
    unittest.main()
