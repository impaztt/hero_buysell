"""sim/datacheck.py(자료 점검)의 시험. python -m unittest tests.test_datacheck"""
import csv
import json
import os
import tempfile
import unittest

from sim import datacheck as DC


def put(root, rel, head, body):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([head] + body)


def kr_days(n, end=(2026, 12, 22)):
    import datetime as dt
    d, out = dt.date(*end), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.strftime("%Y%m%d"))
        d -= dt.timedelta(days=1)
    return out[::-1]


def make(root, vix_last=None, pup_drop=0, scale_229200=None):
    """작은 자료 폴더: 거래일 60일, 모든 값이 맞는 상태. 인자로 하나씩 망가뜨린다."""
    days = kr_days(60)
    px = lambda i, base: base + 5 * (i % 7)
    for n, base in (("KOSDAQ", 700.0), ("KOSPI", 5000.0)):
        put(root, "long/%s.csv" % n, ["date", "o", "h", "l", "c", "v"], [[d, base + i, base + i + 9, base + i - 9, base + i + 1, 1] for i, d in enumerate(days)])
    us = sorted({DC.us_last(d) for d in days})
    if vix_last:
        us = [d for d in us if d <= vix_last]
    for n in ("VIX", "SPX", "NASDAQ", "SOX"):
        put(root, "long/%s.csv" % n, ["date", "o", "h", "l", "c", "v"], [[d, 17.0, 18.0, 16.0, 17.5, 0] for d in us])
    put(root, "long/USDKRW.csv", ["date", "c"], [[d, 1340.0] for d in days])
    for c, base in (("233740", 4500), ("229200", 11000), ("357870", 1080000), ("122630", 170000), ("069500", 70000)):
        body = [[d, px(i, base), px(i, base) + 50, px(i, base) - 50, px(i, base) + 5, 1000] for i, d in enumerate(days)]
        if c == "229200" and scale_229200:
            body = [[r[0]] + [round(x * scale_229200) for x in r[1:5]] + r[5:] if r[0] < days[30] else r for r in body]
        put(root, "etf/%s.csv" % c, ["date", "o", "h", "l", "c", "v"], body)
        put(root, "long/%s.csv" % c, ["date", "o", "h", "l", "c", "v"], body)
        put(root, "newinfo/etfday/%s.csv" % c, ["date", "open", "high", "low", "close", "volume", "foreign_pct"], [r + [0] for r in body])
    P = {d: {"pup2": 0.5, "gap": 0.1, "vol5": 2.0} for d in days[:len(days) - pup_drop]}
    with open(os.path.join(root, "pup_233740.json"), "w") as f:
        json.dump(P, f)
    with open(os.path.join(root, "rethink.json"), "w") as f:
        json.dump({"params": {"B": {"2026": {"a": 0.58, "g": 0.5}, "2027": {"a": 0.55, "g": 0.6}}}}, f)
    return days


class Calendar(unittest.TestCase):
    def test_holidays_match_the_live_table(self):
        # sim/fastpup.py의 NYSE_OFF(2026 · 2027)와 같아야 한다
        self.assertEqual(sorted(DC.nyse_holidays(2026)), "20260101 20260119 20260216 20260403 20260525 20260619 20260703 20260907 20261126 20261225".split())
        self.assertEqual(sorted(DC.nyse_holidays(2027)), "20270101 20270118 20270215 20270326 20270531 20270618 20270705 20270906 20271125 20271224".split())

    def test_new_year_on_saturday_has_no_friday_closure(self):
        self.assertNotIn("20211231", DC.nyse_holidays(2021))          # 2022-01-01이 토요일
        self.assertNotIn("20271231", DC.nyse_holidays(2027))          # 2028-01-01이 토요일
        self.assertIn("20220620", DC.nyse_holidays(2022))             # 준틴스(일요일) → 월요일

    def test_us_last(self):
        for kr, us in (("20260310", "20260309"), ("20260526", "20260522"), ("20261127", "20261125"), ("20261130", "20261127"), ("20260706", "20260702"),
                       ("20260219", "20260218"), ("20260928", "20260925"), ("20260102", "20251231"), ("20220621", "20220617")):
            self.assertEqual(DC.us_last(kr), us, kr)
        self.assertEqual(DC.us_last("20270104"), "20261231")


class Steps(unittest.TestCase):
    def test_one_step(self):
        seg = DC.steps([("d%02d" % i, 0.9986 if i < 5 else 1.0) for i in range(10)])
        self.assertEqual([(s[0], s[1], s[3]) for s in seg], [("d00", "d04", 5), ("d05", "d09", 5)])

    def test_rounding_noise_is_not_a_step(self):
        self.assertEqual(len(DC.steps([("a", 1.0), ("b", 1.00004), ("c", 0.99997)])), 1)


class Run(unittest.TestCase):
    def test_clean_data_passes_and_writes_fingerprint(self):
        with tempfile.TemporaryDirectory() as t:
            make(t)
            ok, lines = DC.run(t)
            self.assertTrue(ok, lines)
            self.assertTrue(os.path.exists(os.path.join(t, DC.STATE)))
            ok, lines = DC.run(t)                                     # 다음 날: 지문과 같음
            self.assertTrue(ok, lines)
            self.assertTrue(any("어제 남긴 지문과 같음" in s for s in lines), lines)

    def test_stale_vix_fails(self):
        with tempfile.TemporaryDirectory() as t:
            days = make(t)
            make(t, vix_last=DC.us_last(DC.us_last(days[-1])))        # 간밤 장이 빠짐
            ok, lines = DC.run(t, save=False)
            self.assertFalse(ok)
            self.assertTrue(any(s.startswith("★") and "long/VIX" in s for s in lines), lines)

    def test_missing_judgment_day_fails(self):
        with tempfile.TemporaryDirectory() as t:
            make(t, pup_drop=1)
            ok, lines = DC.run(t, save=False)
            self.assertFalse(ok)
            self.assertTrue(any("판단 값이 없는 날 1" in s for s in lines), lines)

    def test_shrunk_file_fails(self):
        with tempfile.TemporaryDirectory() as t:
            make(t)
            DC.run(t)
            p = os.path.join(t, "newinfo", "etfday", "233740.csv")
            with open(p) as f:
                rs = list(csv.reader(f))
            with open(p, "w", newline="") as f:
                csv.writer(f).writerows([rs[0]] + rs[11:])
            ok, lines = DC.run(t, save=False)
            self.assertFalse(ok)
            self.assertTrue(any("줄이 줄었다" in s for s in lines), lines)

    def test_readjusted_history_is_a_note_not_a_failure(self):
        with tempfile.TemporaryDirectory() as t:
            make(t)
            DC.run(t)
            make(t, scale_229200=0.9986)                              # 세 파일 모두 같은 비율로 다시 받음
            ok, lines = DC.run(t, save=False)
            self.assertTrue(ok, lines)
            self.assertTrue(any("한 비율로 고쳐짐" in s and s.startswith("  참고") for s in lines), lines)

    def test_changed_past_judgment_fails(self):
        with tempfile.TemporaryDirectory() as t:
            days = make(t)
            DC.run(t)
            p = os.path.join(t, "pup_233740.json")
            with open(p) as f:
                P = json.load(f)
            P[days[-10]]["pup2"] = 0.60                               # 지난 날의 값이 바뀌고 기준 0.58을 넘어감
            with open(p, "w") as f:
                json.dump(P, f)
            ok, lines = DC.run(t, save=False)
            self.assertFalse(ok)
            self.assertTrue(any("지난 날의 판단 값이 바뀜: 1일" in s and "뒤집힌 날 1" in s for s in lines), lines)

    def test_cboe_flip_fails(self):
        with tempfile.TemporaryDirectory() as t:
            days = make(t)
            us = DC.us_last(days[-1])
            os.makedirs(os.path.join(t, "ref"))
            with open(os.path.join(t, "ref", "VIX_cboe.csv"), "w") as f:
                f.write("DATE,OPEN,HIGH,LOW,CLOSE\n%s/%s/%s,20,21,19,20.4\n" % (us[4:6], us[6:], us[:4]))
            ok, lines = DC.run(t, save=False)                         # 야후 17.5 대 Cboe 20.4: 문턱 20을 사이에 둠
            self.assertFalse(ok)
            self.assertTrue(any("문턱" in s and s.startswith("★") for s in lines), lines)


if __name__ == "__main__":
    unittest.main()
