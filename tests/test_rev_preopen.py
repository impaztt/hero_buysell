"""점검(팀 8 rev-new): sim/preopen_err.py — R8b(docs/handoff.md §4-60) 등록과 어긋나거나 조용히 틀리는 곳.

Registered 묶음은 지금도 통과한다(등록한 값과 글자 그대로 같은 곳). 나머지 묶음은 지금 코드에서 실패한다(문제를 보이는 시험).

  cd <복제본> && PYTHONPATH=. python3 -m unittest discover -s <이 폴더> -p 'test_rev_preopen.py' -v
"""
import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from live import shadow as SH
from sim import preopen_err as P


def line(*items):
    return json.dumps({"trnm": "REAL", "data": list(items)}) + "\n"


def oh(code, t, px, ch, qty=1000):
    return {"type": "0H", "item": code, "values": {"20": t, "10": "+%d" % px, "11": "%+d" % ch, "13": str(qty)}}


def ob(code, t, px, ch, ask, op):
    return {"type": "0B", "item": code, "values": {"20": t, "10": "+%d" % px, "11": "%+d" % ch, "27": "+%d" % ask, "28": "+%d" % (ask - 5), "16": "+%d" % op}}


def day_row(e233=-0.2, e122=-0.1, e229=0.0, e069=None, p229=True):
    """measure()가 내는 한 날의 줄(요약 · 표가 읽는 칸만). e…=None이면 그 종목의 시가를 모르는 날."""
    def cd(e, has_p=True):
        d = {"prev": 100.0, "n0h": 5 if has_p else 0}
        if has_p:
            d.update(p10=100.0, age10=1, q10=1.0)
        if e is not None:
            d.update(open=100.0, t_open=10, e10=e, k10=0.0)
        return d
    return {"day": "x", "sched": "09:00:00", "codes": {"233740": cd(e233), "122630": cd(e122), "229200": cd(e229, p229), "069500": cd(e069)}, "idx": {"kq": {}, "ks": {}}, "cost": {}}


def counted(rows):
    """summary()가 '등록한 판정까지 N / 20일'로 센 수."""
    for l in P.summary(rows):
        if "등록한 판정" in l:
            return int(l.split("까지:")[1].split("/")[0])
    raise AssertionError("세는 줄이 없음")


class Registered(unittest.TestCase):
    """등록한 식(§4-60 R8b 표)과 코드가 같은 곳 — 통과해야 한다."""

    def test_band_marks_and_limits(self):
        self.assertEqual(P.BAND, (0.04, 0.2))                           # 띠 a ± 0.04 · g ± 0.2
        self.assertIn(10, P.MARKS)                                      # 10초 전 값
        self.assertEqual(P.RULE, {"need_days": 20, "more_days": 40, "bias_floor": -0.05})
        self.assertEqual(P.EST, SH.EST)                                 # 지수 어림의 배수는 그림자 매매의 EST 그대로
        self.assertEqual(P.EST, {"kq": ("229200", 0.746), "ks": ("122630", 0.463)})

    def test_clear_is_the_registered_band(self):
        a, g = 0.58, 0.5
        self.assertEqual(P.clear(a + 0.04, 0.0, a, g), "buy")           # pup2 ≥ a + 0.04
        self.assertEqual(P.clear(a + 0.0399, 0.0, a, g), "wait")
        self.assertEqual(P.clear(0.0, g + 0.2, a, g), "buy")            # 간격 ≥ g + 0.2
        self.assertEqual(P.clear(0.0, g + 0.199, a, g), "wait")
        self.assertEqual(P.clear(a - 0.0401, g - 0.201, a, g), "rest")  # pup2 < a − 0.04 그리고 간격 < g − 0.2
        self.assertEqual(P.clear(a - 0.04, g - 0.201, a, g), "wait")
        self.assertEqual(P.clear(a - 0.0401, g - 0.2, a, g), "wait")

    def test_error_is_expected_over_open_minus_one_in_percent(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(P, "SH", t):
            rows = [line(oh("233740", "085950", 4515, 45)), line(oh("233740", "085951", 4999, 529)),      # 08:59:50의 값까지가 '10초 전'
                    line({"type": "0s", "item": "", "values": {"215": "3", "20": "090000"}}), line(ob("233740", "090022", 4525, 55, 4530, 4525))]
            with open(os.path.join(t, "live_record_20261223.jsonl"), "w", encoding="utf-8") as f:
                f.writelines(rows)
            c = P.measure("20261223")["codes"]["233740"]
        self.assertEqual(c["p10"], 4515)
        self.assertAlmostEqual(c["e10"], (4515 / 4525 - 1) * 100, places=4)       # 낮게 나오면 음수(12-23: −0.221%)


class TableAndCount(unittest.TestCase):
    """본 판정이 읽는 표(preopen_err.csv)와 '20일'을 세는 기준이 서로 다르다."""

    def test_table_has_every_day_that_counts_toward_the_twenty(self):
        # 069500은 체결(0B)을 받지 않아 시가를 일봉 파일에서만 안다. 본 판정(team7/c-preopen/s2_sim.py)은 e233740 · e122630 · e229200만 읽는다.
        rows = {"202612%02d" % d: day_row() for d in (23, 24, 28)}          # 세 종목의 오차는 있고 069500의 시가만 모르는 날(12-23의 실제 모양)
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "x.csv")
            P.table(rows, path)
            with open(path, encoding="utf-8") as f:
                got = [r["day"] for r in csv.DictReader(f)]
        self.assertEqual(counted(rows), 3)
        self.assertEqual(len(got), counted(rows))                          # 지금: 표 0줄 대 센 날 3일

    def test_a_day_the_main_judgment_cannot_read_is_not_counted(self):
        # 229200의 10초 전 값이 없으면 코스닥 지수 어림(EST kq = 229200 × 0.746)도, 표의 e229200도 없다. 그런 날을 20일에 넣으면 '20일이 찼다'고 한 뒤 표는 모자란다.
        rows = {"202612%02d" % d: day_row(e229=None, p229=False) for d in (23, 24)}
        self.assertEqual(counted(rows), 0)                                 # 지금: 2


class FirstTwenty(unittest.TestCase):
    """등록: '첫 20거래일'(못 가리면 40일까지). 지금은 쌓인 날 전부로 잰다."""

    def rows(self):
        days = ["202701%02d" % i for i in range(4, 30) if i not in (9, 10, 16, 17, 23, 24)]      # 20거래일
        assert len(days) == 20
        r = {d: day_row(e233=0.10 + 0.002 * (i % 3)) for i, d in enumerate(days)}                 # 첫 20일: 치우침 +0.10%
        r.update({"202702%02d" % i: day_row(e233=-3.0, e069=0.0) for i in range(1, 6)})           # 그 뒤 다섯 날: 크게 낮음
        return days, r

    def test_bias_check_uses_the_first_twenty_days(self):
        days, r = self.rows()
        first = "\n".join(P.summary({d: r[d] for d in days}))
        self.assertIn("> -0.05%", first)                                   # 첫 20일만으로는 통과
        later = "\n".join(P.summary(r))
        self.assertIn("> -0.05%", later)                                   # 닷새 뒤에 돌려도 같은 답이어야 한다. 지금: '≤'로 바뀐다

    def test_table_is_frozen_at_the_registered_days(self):
        days, r = self.rows()
        for d in days:
            r[d]["codes"]["069500"].update(open=100.0, e10=0.0)
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "x.csv")
            P.table(r, path)
            with open(path, encoding="utf-8") as f:
                got = [x["day"] for x in csv.DictReader(f)]
        self.assertEqual(got, days)                                        # 지금: 25줄(뒤의 닷새가 본 판정의 뽑기에 섞인다)


class Rejudge(unittest.TestCase):
    """--judge를 다시 돌릴 때 실패하면(준비 파일이 지워짐 · numpy 없음) 앞서 낸 판정 칸을 까닭 한 줄로 덮어쓴다."""

    def test_failed_rejudge_keeps_the_earlier_judge(self):
        day = "20261223"
        with tempfile.TemporaryDirectory() as t, mock.patch.object(P, "SH", t), mock.patch.object(P, "OUT", os.path.join(t, "preopen_err.json")):
            with open(os.path.join(t, "live_record_%s.jsonl" % day), "w", encoding="utf-8") as f:
                f.writelines([line(oh("233740", "085950", 4515, 45), oh("122630", "085950", 54105, 505), oh("229200", "085950", 11930, 65)),
                              line({"type": "0s", "item": "", "values": {"215": "3", "20": "090000"}}),
                              line(ob("122630", "090008", 54200, 600, 54205, 54200)), line(ob("229200", "090014", 11930, 65, 11935, 11930)), line(ob("233740", "090022", 4525, 55, 4530, 4525))])
            with open(os.path.join(t, "shadow_%s_live.jsonl" % day), "w", encoding="utf-8") as f:
                f.write(json.dumps({"kind": "decision", "t": "09:00:36", "go": False, "pup2": 0.5763, "gz": 0.228, "a": 0.58, "g": 0.5, "fast": {"vol5": 5.357}}) + "\n")
            good = {"go": True, "pup2": 0.5962, "gz": 0.187, "clear": "wait", "band": True, "same": False}
            with open(P.OUT, "w", encoding="utf-8") as f:
                json.dump({day: {"judge": good}}, f)
            with mock.patch.object(sys, "argv", ["preopen_err", "--judge"]), contextlib.redirect_stdout(io.StringIO()):
                P.main()                                                   # 준비 파일(fastpup_<날>.pkl)이 없는 채로 다시 돌림
            with open(P.OUT, encoding="utf-8") as f:
                new = json.load(f)[day]["judge"]
        self.assertEqual(new, good)                                        # 지금: {"why": "준비 파일 없음"}


class LateConnect(unittest.TestCase):
    """장 시작 알림(0s)을 못 받은 날의 장 시작 시각을 첫 체결 시각으로 어림한다 → 9시에 연 날인데 10시쯤에야 붙으면 '10시에 연 날'이 된다."""

    def test_normal_day_first_seen_after_ten_is_not_a_late_open_day(self):
        day = "20261224"                                                   # 9시에 여는 평일. 맥이 10:00:30에 붙었다
        self.assertEqual(SH.session_shift(day, "20261223"), (0, 0))        # 그림자 매매는 달력으로 안다
        with tempfile.TemporaryDirectory() as t, mock.patch.object(P, "SH", t):
            with open(os.path.join(t, "live_record_%s.jsonl" % day), "w", encoding="utf-8") as f:
                f.writelines([line(ob("233740", "100030", 4760, 15, 4765, 4735)), line(ob("233740", "100045", 4765, 20, 4770, 4735)), line(ob("233740", "100100", 4770, 25, 4775, 4735))])
            with open(os.path.join(t, "shadow_%s_live.jsonl" % day), "w", encoding="utf-8") as f:
                f.write(json.dumps({"kind": "decision", "t": "10:00:40", "go": False, "a": 0.58, "g": 0.5, "fast": {"vol5": 5.0}}) + "\n")
            r = P.measure(day)
        self.assertEqual(r["sched"], "09:00:00")                           # 지금: 10:00:00
        self.assertTrue(r["codes"]["233740"].get("late"))                  # 늦게 붙은 날로 표시하고
        self.assertNotIn("233740", r["cost"])                              # 비용 평균에서 뺀다. 지금: 10:00:30의 매도호가 ÷ 시가(+0.63%)가 '장 시작 30초 뒤'로 들어간다


if __name__ == "__main__":
    unittest.main()
