"""수집 프로그램의 이어 받기·저장을 가짜 서버로 확인한다. python -m unittest discover -s tests"""
import contextlib
import csv
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "collect"))
import kiwoom_tick_test as K   # noqa: E402

PAGE = 100


def day_ticks(day, n):
    """하루치 체결(시간순). 같은 1초에 여러 건이 몰리고 값이 매번 달라서 순서가 뒤바뀌면 드러난다."""
    return [(day, "%06d" % (90000 + i // 7), 50000 + 5 * (i % 13), 1 + i % 3) for i in range(n)]


def server(ticks, limit_at=None, error_at=None):
    """ticks(시간순)를 최신 → 과거로 PAGE건씩 내주는 가짜 fetch."""
    rows = [{"cntr_tm": d + t, "cur_prc": "+%d" % p, "trde_qty": str(q)} for d, t, p, q in reversed(ticks)]
    state = {"limited": False}

    def fetch(cont, nkey):
        i = int(nkey or 0)
        if i == limit_at and not state["limited"]:
            state["limited"] = True
            return "limit", [], "N", "", ""
        if i == error_at:
            return "error", [], "N", "", "서버 오류(시험)"
        return "ok", rows[i:i + PAGE], "Y" if i + PAGE < len(rows) else "N", str(i + PAGE), ""
    return fetch


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (K.HERE, K.OUT, K.GAP, K.WAIT)
        K.HERE, K.OUT, K.GAP, K.WAIT = self.tmp.name, os.path.join(self.tmp.name, "data"), 0, 0

    def tearDown(self):
        K.HERE, K.OUT, K.GAP, K.WAIT = self.saved
        self.tmp.cleanup()

    def run_collect(self, fetch, max_days=30):
        with contextlib.redirect_stdout(io.StringIO()):
            K.collect(fetch, "122630", max_days, "시험")
        with open(os.path.join(self.tmp.name, "kiwoom_tick_result.txt"), encoding="utf-8") as f:
            return f.read()

    def read(self, day):
        with open(os.path.join(K.OUT, "kiwoom_ticks_122630_%s.csv" % day), encoding="utf-8", newline="") as f:
            return [(r["time"], int(r["price"]), int(r["qty"])) for r in csv.DictReader(f)]

    def test_pages_rate_limit_and_order(self):
        days = {d: day_ticks(d, n) for d, n in (("20261214", 250), ("20261215", 330), ("20261216", 170))}
        txt = self.run_collect(server(sum(days.values(), []), limit_at=200))
        for d, ticks in days.items():
            self.assertEqual(self.read(d), [(t, p, q) for _, t, p, q in ticks])
        self.assertIn("받은 날: 3거래일 (20261214 ~ 20261216)", txt)
        self.assertIn("서버가 연속조회 끝을 알림", txt)

    def test_error_midway_drops_the_partial_day(self):
        days = {d: day_ticks(d, 250) for d in ("20261215", "20261216")}
        txt = self.run_collect(server(sum(days.values(), []), error_at=300))
        self.assertEqual(sorted(os.listdir(K.OUT)), ["kiwoom_ticks_122630_20261216.csv"])
        self.assertEqual(len(self.read("20261216")), 250)
        self.assertIn("서버 오류(시험)", txt)
        self.assertIn("20261215 은 일부만", txt)

    def test_day_with_rows_from_another_time_is_not_saved(self):
        # 2026-11-23 실제 사례: 서버가 그날 자료 중간에 다른 시간대(다음 날 오후)의 체결을 그날 날짜로 섞어 보냈다
        d14, d15, d16 = (day_ticks(d, 300) for d in ("20261214", "20261215", "20261216"))
        stray = [("20261215", "%06d" % (131258 + i // 7), 60000, 1) for i in range(100)]
        mixed = d15[:150] + stray + d15[150:]          # 과거로 받다 보면 09:00대 다음에 13:12대가 나온다
        txt = self.run_collect(server(d14 + mixed + d16))
        self.assertEqual(sorted(os.listdir(K.OUT)), ["kiwoom_ticks_122630_20261214.csv", "kiwoom_ticks_122630_20261216.csv"])
        self.assertIn("20261215 은 시각 순서가 어긋난 곳이 1군데", txt)

    def test_max_days(self):
        days = [day_ticks(d, 150) for d in ("20261214", "20261215", "20261216")]
        self.run_collect(server(sum(days, [])), max_days=1)
        self.assertEqual(sorted(os.listdir(K.OUT)), ["kiwoom_ticks_122630_20261216.csv"])


if __name__ == "__main__":
    unittest.main()
