import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import calflags as C  # noqa: E402

# 2025-12-22(월) ~ 2026-01-06(화). 국내: 12-25 · 12-31 · 01-01 휴장. 미국: 12-25 · 01-01 휴장.
KR = ["20251222", "20251223", "20251224", "20251226", "20251229", "20251230", "20260102", "20260105", "20260106"]
US = ["20251222", "20251223", "20251224", "20251226", "20251229", "20251230", "20251231", "20260102", "20260105"]


class T(unittest.TestCase):
    def test_n_us(self):
        self.assertEqual(C.n_us(US, "20251223", "20251224"), 1)          # 보통 날
        self.assertEqual(C.n_us(US, "20251226", "20251229"), 1)          # 월요일: 금요일 미국 장 한 번
        self.assertEqual(C.n_us(US, "20251224", "20251226"), 1)          # 성탄절: 두 나라 모두 쉼 → 12-24 미국 장 한 번
        self.assertEqual(C.n_us(US, "20251230", "20260102"), 2)          # 연말 휴장: 12-30 · 12-31 미국 장 두 번
        self.assertEqual(C.n_us(US, "20260102", "20260105"), 1)

    def test_flags(self):
        F = C.flags(KR, US)
        self.assertTrue(F["20251229"]["A"])                              # 마지막 거래일 12-30의 앞 거래일
        self.assertEqual(sum(v["A"] for v in F.values()), 1)
        self.assertEqual(F["20260102"]["kind"], "C")
        self.assertEqual(F["20251226"]["kind"], "")

    def test_us_holiday(self):
        kr = ["20260116", "20260119", "20260120"]                        # 2026-01-19 미국 휴장(마틴 루서 킹의 날), 국내는 엶
        us = ["20260115", "20260116", "20260120"]
        F = C.flags(kr, us)
        self.assertEqual(F["20260119"]["kind"], "")                      # 금요일 미국 장을 처음 봄
        self.assertEqual(F["20260120"]["kind"], "B")                     # 미국이 쉰 다음 날: 새 미국 장 없음

    def test_night_len_and_today(self):
        self.assertEqual(C.night_len(KR, US, "20251230"), 2)
        self.assertEqual(C.night_len(KR, US, "20251223"), 1)
        self.assertIsNone(C.night_len(KR, US, "20260106"))
        t = C.today("20261229", ["20261224", "20261228"], ["20261223", "20261224", "20261228"])
        self.assertTrue(t["A"])
        self.assertEqual(t["n"], 1)


class ExDiv(unittest.TestCase):
    def test_unfinished_year_is_not_guessed_from_the_calendar(self):
        kr = ["20251229", "20251230", "20260102", "20261222", "20261223"]       # 12-23까지 받은 날: 12-22를 배당락일로 부르면 안 된다
        ex = C.exdiv_days(kr)
        self.assertIn("20251229", ex)
        self.assertNotIn("20261222", ex)
        self.assertIn("20261229", ex)                                         # 표(EXDIV_KNOWN)에 적은 날
        self.assertEqual(C.exdiv_missing("20261229"), "")
        self.assertIn("2027", C.exdiv_missing("20271201"))                     # 표에 없는 해의 12월: 적으라고 알린다
        self.assertEqual(C.exdiv_missing("20270615"), "")
        self.assertEqual(C.exdiv_missing("20251229", kr), "")                  # 달력에서 이미 끝난 해: 표에 없어도 달력에서 나온다

    def test_exdiv_open(self):
        ks = {"20261228": (5200.0, 5300.0), "20261229": (5240.0, 5280.0)}
        e69 = {"20261228": (81000.0, 82000.0), "20261229": (82410.0, 82100.0)}
        self.assertAlmostEqual(C.exdiv_open(ks, e69, "20261229"), 5300.0 * 82410.0 / 82000.0)
        with self.assertRaises(ValueError):
            C.exdiv_open(ks, {"20261224": (1.0, 1.0), "20261229": (1.0, 1.0)}, "20261229")   # 두 파일의 앞 줄이 다른 날


class Aligned(unittest.TestCase):
    """맞춘 정의(R14): 미국 재료를 한국 달력에 맞춘다. 실제 값과 같은지는 팀 8의 저장된 값과 맞댔다(2026년 239일 모두 같음)."""

    def ext(self):
        us = {"20260115": (100.0, 0, 0, 101.0), "20260116": (101.0, 0, 0, 103.0), "20260120": (104.0, 0, 0, 106.0), "20260121": (106.0, 0, 0, 110.0)}
        kq = {d: (1.0, 0, 0, 1.0) for d in ("20260116", "20260119", "20260120", "20260121", "20260122")}
        E = {n: (dict(us), sorted(us)) for n in ("nq", "sox", "spx", "vix")}
        E["kq"] = (kq, sorted(kq))
        return E

    def base(self, EXT, FX, FXK, d, idx_open=None):
        return [9.0] * 19, 9.0, {"kq": 0.0, "ks": 0.0}

    def test_no_us_session_means_zero(self):
        f, nq, _ = C.aligned_more(self.base)(self.ext(), {}, [], "20260120")       # 앞 거래일 01-19, 그 사이 미국 장 없음(01-19 휴장)
        self.assertEqual((f[0], f[1], f[3], f[4], f[6], f[7], f[10], nq), (0.0,) * 8)
        self.assertEqual((f[2], f[5], f[8], f[9], f[11]), (9.0,) * 5)              # 5일 등락 · VIX 값 · 국내 재료는 그대로

    def test_one_session_is_the_usual_value(self):
        import math
        f, nq, _ = C.aligned_more(self.base)(self.ext(), {}, [], "20260121")       # 앞 거래일 01-20, 미국 01-20 장 한 번
        self.assertAlmostEqual(f[0], math.log(106.0 / 103.0) * 100)
        self.assertAlmostEqual(f[1], math.log(106.0 / 104.0) * 100)
        self.assertAlmostEqual(nq, f[0])

    def test_two_sessions_are_added(self):
        import math
        E = self.ext()
        del E["kq"][0]["20260121"]                                                 # 한국이 01-21에 쉬었다면 01-22 아침에는 미국 장 두 번(01-20 · 01-21)
        E["kq"] = (E["kq"][0], sorted(E["kq"][0]))
        f, _, _ = C.aligned_more(self.base)(E, {}, [], "20260122")
        self.assertAlmostEqual(f[0], math.log(110.0 / 103.0) * 100)                # 두 장을 더한 전날 대비
        self.assertAlmostEqual(f[1], math.log(110.0 / 104.0) * 100)                # 첫 장의 시가 → 마지막 종가


class Record(unittest.TestCase):
    def setUp(self):
        import contextlib
        import io
        import tempfile
        quiet = contextlib.redirect_stdout(io.StringIO())                          # record()가 찍는 줄은 시험 출력에 섞지 않는다
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "long"))
        self.write("KOSDAQ", ["20261223", "20261224", "20261228", "20261229", "20261230", "20270104"])
        self.write("SPX", ["20261222", "20261223", "20261224", "20261228", "20261229", "20261230", "20261231"])
        for c in ("233740", "122630", "KOSPI"):
            self.write(c, ["20261228", "20261229", "20261230", "20270104"])

    def write(self, name, days):
        with open(os.path.join(self.tmp, "long", name + ".csv"), "w", encoding="utf-8") as f:
            f.write("date,o,h,l,c,v\n" + "".join("%s,10,11,9,10,1\n" % d for d in days))

    def fake(self, day, opens, flag, long_dir, cache=None):
        self.calls.append((day, dict(flag)))
        out = {"official": {"pup2": 0.59, "go": True, "ks": opens["ks"]}, "rule": {"a": 0.58, "g": 0.5}}
        if flag["A"]:
            out["exdiv"] = {"pup2": 0.56, "go": False, "ks": 10.1}
        if flag["kind"]:
            out["aligned"] = {"pup2": 0.60, "go": True, "ks": opens["ks"]}
        return out

    def book(self):
        import json
        with open(os.path.join(self.tmp, "shadow", "calflags.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_plain_day_writes_only_the_flag(self):
        self.calls = []
        r = C.record("20261228", data=self.tmp, values=self.fake)
        self.assertEqual((r["A"], r["kind"], r["n"], self.calls), (False, "", 1, []))
        self.assertNotIn("official", self.book()["20261228"])

    def test_exdiv_day_records_two_values_and_the_split(self):
        self.calls = []
        C.record("20261228", data=self.tmp, values=self.fake)
        r = C.record("20261229", data=self.tmp, values=self.fake)
        self.assertTrue(r["A"])
        self.assertEqual((r["official"]["go"], r["exdiv"]["go"], r["same"]), (True, False, False))
        self.assertIn("판정이 갈림", C.say(r))
        self.assertEqual(self.book()["20261228"]["night_n"], 1)                    # 어젯밤이 건넌 미국 장 수를 채운다

    def test_long_break_is_C_and_fills_the_long_night(self):
        self.calls = []
        C.record("20261230", data=self.tmp, values=self.fake)
        r = C.record("20270104", data=self.tmp, values=self.fake)                  # 12-30 종가 → 01-04: 미국 12-30 · 12-31 두 번
        self.assertEqual((r["kind"], r["n"], r["same"]), ("C", 2, True))
        self.assertIn("aligned", r)
        self.assertEqual(self.book()["20261230"]["night_n"], 2)

    def test_failure_keeps_the_flag_and_does_not_raise(self):
        def boom(*a, **k):
            raise RuntimeError("네이버가 응답하지 않음")
        r = C.record("20261229", data=self.tmp, values=boom)
        self.assertIn("RuntimeError", r["error"])
        self.assertTrue(self.book()["20261229"]["A"])

    def test_day_without_daily_rows_is_skipped(self):
        self.assertIsNone(C.record("20261225", data=self.tmp, values=self.fake))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "shadow", "calflags.json")))


if __name__ == "__main__":
    unittest.main()
