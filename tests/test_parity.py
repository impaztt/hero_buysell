"""실시간 대 백테스트 일치 장부(sim/parity.py). 지어낸 기록으로: 같으면 조용하고, 칸이 다르면 그 칸을 말하고, 기준 옆의 날 · 지난 값의 바뀜을 알린다."""
import json
import os
import tempfile
import unittest
from unittest import mock

from sim import parity as PA

DAY, PREV = "20270105", "20270104"
PLAN = {"2027": {"a": 0.58, "g": 0.5}}


def bars(last_close, o):
    """날짜 30개(앞 29일 + 그날). 하루 폭 2%."""
    D = {}
    for i in range(29):
        d = "202612%02d" % (i + 1) if i < 28 else PREV
        D[d] = (100.0, 101.0, 99.0, 100.0)
    D[PREV] = (100.0, 101.0, 99.0, last_close)
    D[DAY] = (o, o * 1.01, o * 0.99, o)
    return D


class Case(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.files = {"233740": bars(100.0, 101.0), "122630": bars(200.0, 201.0), "229200": bars(50.0, 50.5),
                      "KOSDAQ": bars(750.0, 755.5), "KOSPI": bars(5200.0, 5210.25), "VIX": {d: (18, 19, 17, 18.0) for d in bars(1, 1) if d < DAY}}
        self.p = [mock.patch.object(PA, "SH", self.t.name), mock.patch.object(PA, "daily_of", lambda c: self.files.get(c, {})), mock.patch.object(PA, "fx_file", lambda: {PREV: 1340.0})]
        for x in self.p:
            x.start()
        self.P = {DAY: {"pup2": 0.6012, "gap": 0.995, "vol5": 2.0, "gap_other": 0.499}}

    def tearDown(self):
        for x in self.p:
            x.stop()
        self.t.cleanup()

    def log(self, rows, name="shadow_%s_live.jsonl" % DAY):
        with open(os.path.join(self.t.name, name), "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def rows(self, kq=755.5, pup2=0.6012, go=True, w=1.0, **ready):
        rd = dict({"ready": True, "base": {"233740": [PREV, 100.0], "122630": [PREV, 200.0], "kq": [PREV, 750.0], "ks": [PREV, 5200.0]},
                   "night": {"kq5": 2.0, "kq_prev": 750.0, "kq_day": PREV, "vix": 18.0, "vix_day": PREV}}, **ready)
        return [{"kind": "start", "day": DAY, "decider_ready": rd},
                {"kind": "open", "code": "233740", "price": 101.0, "t": "09:00:05"}, {"kind": "open", "code": "122630", "price": 201.0, "t": "09:00:02"},
                {"kind": "index_open", "name": "kq", "open": kq, "source": "0J"}, {"kind": "index_open", "name": "ks", "open": 5210.25, "source": "0J"},
                {"kind": "decision", "day": DAY, "go": go, "pup2": pup2, "gz": 0.498, "a": 0.58, "g": 0.5, "source": "fast", "idx_open": {"kq": kq, "ks": 5210.25},
                 "fast": {"pup2": pup2, "gap": 0.995, "vol5": 2.0}, "gap": 0.995, "vol5": 2.0},
                {"kind": "virtual_order", "side": "매수", "code": "233740", "weight": w}]

    def test_same(self):
        self.log(self.rows())
        r = PA.check_day(DAY, self.P, PLAN)
        self.assertEqual(r["bad"], [])
        self.assertTrue(r["stored"]["go"])
        self.assertEqual(r["opens"]["kq"], {"live": 755.5, "daily": 755.5, "src": "0J"})

    def test_no_log_is_none(self):
        self.assertIsNone(PA.check_day(DAY, self.P, PLAN))

    def test_index_open_and_flip(self):
        self.log(self.rows(kq=757.1, pup2=0.5761, go=False))
        bad = " / ".join(PA.check_day(DAY, self.P, PLAN)["bad"])
        self.assertIn("KOSDAQ 지수 시가", bad)
        self.assertIn("pup2", bad)
        self.assertIn("판정이 갈림", bad)

    def test_near_threshold_and_gap_leg(self):
        self.P[DAY]["pup2"] = 0.5795                                # 기준 바로 아래 · 간격 0.4975도 기준 바로 아래
        self.log(self.rows(pup2=0.5795, go=False))
        r = PA.check_day(DAY, self.P, PLAN)
        self.assertEqual(r["bad"], [])
        self.assertTrue(r["near"]["flag"])
        self.assertAlmostEqual(r["near"]["a"], -0.0005)

    def test_stale_weight(self):
        self.log(self.rows(w=0.41))                                  # 폭이 늘 2%라 일봉으로 다시 낸 비율은 1(앞 2년 자료가 60일 안 됨)
        self.assertIn("넣는 돈의 비율", " / ".join(PA.check_day(DAY, self.P, PLAN)["bad"]))

    def test_prev_close_and_inputs(self):
        ins = {"sha": "x", "made": "2027-01-05 08:36:00", "last": {"233740": [PREV, 100.0, 101.0, 99.0, 100.0], "kq": [PREV, 100.0, 101.0, 99.0, 750.0],
                                                                     "vix": ["20261228", 18, 19, 17, 18.0], "fx": [PREV, 1339.0]}}
        rows = self.rows(inputs=ins)
        rows[0]["decider_ready"]["base"]["kq"] = [PREV, 748.0]
        self.log(rows)
        bad = " / ".join(PA.check_day(DAY, self.P, PLAN)["bad"])
        self.assertIn("kq 전날 종가", bad)
        self.assertIn("VIX: 아침에는 20261228까지만", bad)            # 하루 옛 자료로 판정한 날
        self.assertNotIn("233740 20270104 줄", bad)

    def test_failed_decision_and_restart_order(self):
        self.log([{"kind": "start", "day": DAY, "decider_ready": {"ready": False, "error": "x"}}, {"kind": "decision", "go": False, "reason": "시가를 받지 못해 판정 못 함 → 쉰다"}])
        self.log(self.rows(), "shadow_%s_live_101500.jsonl" % DAY)   # 다시 켠 기록의 판정은 쓰지 않는다(처음 것이 그날의 판정)
        r = PA.check_day(DAY, self.P, PLAN)
        self.assertTrue(r["live"]["failed"])
        self.assertIn("판정이 갈림", " / ".join(r["bad"]))

    def test_night_differs(self):
        self.files["KOSDAQ"][DAY] = (755.5, 756.0, 735.0, 737.0)     # 종가 −1.73% < −1.6%, VIX 21 → 종가로는 밤 B
        self.files["VIX"][PREV] = (21, 22, 20, 21.0)
        self.log(self.rows(night={"kq5": 2.0, "kq_prev": 750.0, "kq_day": PREV, "vix": 21.0, "vix_day": PREV}) + [{"kind": "book_night", "go": False, "reason": "코스닥 -1.55%(기준 -1.60%) · VIX 21.0(기준 20)", "t": "15:19:00"}])
        self.assertIn("밤 B가 갈림", " / ".join(PA.check_day(DAY, self.P, PLAN)["bad"]))


if __name__ == "__main__":
    unittest.main()
