import base64
import struct
import unittest

from web import build as B


class Packing(unittest.TestCase):
    def test_p16_keeps_two_decimals_and_marks_missing(self):
        raw = base64.b64decode(B.p16([1.234, -0.5, None]))
        self.assertEqual(struct.unpack("<3h", raw), (123, -50, -32768))

    def test_p24_packs_prices_in_three_bytes(self):
        raw = base64.b64decode(B.p24([4365, 1070000, None]))
        vals = [raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16) for i in range(0, len(raw), 3)]
        self.assertEqual(vals, [4365, 1070000, 0])

    def test_zone(self):
        self.assertEqual([B.zone(d) for d in ("20250102", "20251130", "20251201", "20261031", "20261102")], [0, 0, 1, 1, 2])


class Rules(unittest.TestCase):
    def test_tier(self):
        self.assertEqual(B.tier(0.45, 0.2), 1.0)                 # 지금 조건
        self.assertEqual(B.tier(0.55, -1.0), 0.5)                # 확률만 좋음
        self.assertEqual(B.tier(0.45, -1.0), 0.0)
        self.assertEqual(B.tier(None, 0.2), 0.0)

    def test_capped(self):
        self.assertEqual(B.capped(2.0, -1.0, 4.0, 0.1), 2.0)                 # 한도 3%에 안 닿음
        self.assertAlmostEqual(B.capped(2.0, -3.5, 4.0, 0.1), -3.1)          # 닿으면 한도에서 한 칸 불리하게
        self.assertAlmostEqual(B.capped(-9.0, -9.5, 10.0, 0.1), -5.1)        # 하루 폭이 커도 5%를 넘지 않는다
        self.assertIsNone(B.capped(None, 0, 4.0, 0.1))

    def test_fit_grade(self):
        self.assertEqual(B.fit_grade(478, 182, 187.0, 1.03, 4.3, 38.2, 95), 2)      # 뚜렷하고, 하는 날 평균도 크고, 보지 않은 기간도 플러스
        self.assertEqual(B.fit_grade(478, 182, 3.6, 0.02, 2.6, 1.0, 95), 1)         # 차이는 뚜렷해도 하는 날 평균이 0에 가까우면 약함
        self.assertEqual(B.fit_grade(478, 182, 50.0, 0.3, 2.5, -4.0, 95), 1)        # 보지 않은 기간이 마이너스면 약함
        self.assertEqual(B.fit_grade(478, 182, -5.0, -0.03, 0.4, 1.0, 95), 0)       # 하는 날의 합이 마이너스
        self.assertEqual(B.fit_grade(478, 182, 5.0, 0.03, -0.4, 1.0, 95), 0)        # 하는 날이 쉬는 날보다 못함
        self.assertEqual(B.fit_grade(100, 40, 30.0, 0.8, 3.0, 0.0, 0), -1)          # 자료가 짧음

    def test_rule_stats(self):
        r = B.rule_stats(["20250102", "20251201", "20261102"], [1.0, 0.5, 0.0], [2.03, -1.97, 5.0])
        self.assertEqual(r["s"], [1.0, 2, 50, -1.0])
        self.assertEqual((r["z"], r["zn"]), ([2.0, -1.0, 0.0], [1, 1, 0]))


class Capital(unittest.TestCase):
    def test_compound_reinvests_and_simple_does_not(self):
        from sim import capital as C
        pc = [10.0, None, -10.0, 10.0]
        c, s = C.run(pc, 100.0, 1.0, True), C.run(pc, 100.0, 1.0, False)
        self.assertAlmostEqual(c["end"], 100 * 1.1 * 0.9 * 1.1)
        self.assertAlmostEqual(s["end"], 110.0)                                # +10 −10 +10
        self.assertEqual(c["eq"][1], c["eq"][0])                               # 쉬는 날은 그대로
        self.assertAlmostEqual(c["mdd"], -10.0)
        self.assertEqual(c["mdd_at"], 2)

    def test_fraction_and_running_out(self):
        from sim import capital as C
        self.assertAlmostEqual(C.run([10.0], 100.0, 0.5, True)["end"], 105.0)
        r = C.run([-30.0, -30.0, -30.0, -30.0], 100.0, 1.0, False)             # 단리라도 가진 돈보다 많이 넣지는 못한다
        self.assertAlmostEqual(r["end"], 100 - 30 - 21 - 14.7 - 10.29)

    def test_cap_series_uses_prior_five_days(self):
        from sim import capital as C
        daily = {"2025010%d" % i: (100.0, 102.0, 98.0, 100.0, 1.0) for i in range(1, 7)}        # 하루 폭 4% → 한도 3%
        daily["20250107"] = (100.0, 101.0, 96.5, 99.0, 1.0)
        daily["20250108"] = (100.0, 101.0, 97.5, 99.0, 1.0)
        out = C.cap_series(["20250107", "20250108"], [-1.0, -1.0], daily)
        self.assertAlmostEqual(out[0], -3.0 - 1.0)                             # 저가 −3.5%가 한도 −3%를 지남. 100원이면 한 칸이 1%
        self.assertEqual(out[1], -1.0)                                         # 앞 5일 평균 폭 4.1% → 한도 3.075%, 저가 −2.5%는 안 닿음


class Live(unittest.TestCase):
    """아직 끝나지 않은 오늘: 판단과 그때까지의 값만 보여 주고 합계에는 넣지 않는다."""

    DAILY = {"2025010%d" % i: (100.0, 102.0, 98.0, 100.0, 1.0) for i in range(1, 7)}      # 하루 폭 4% → 한도 3%, 어제 종가 100

    def test_live_row_before_and_after_the_loss_limit(self):
        from sim import capital as C
        self.assertEqual(C.live_row((2000.0, 2050.0, 1980.0, 2040.0, 9), self.DAILY), [2000.0, 2040.0, 2.0, 2.0, 3.0, None, 0])   # 전날 대비가 35% 넘게 벌어지면 비운다
        self.assertEqual(C.live_row((100.0, 101.0, 96.5, 99.0, 9), self.DAILY), [100.0, 99.0, -1.0, -4.0, 3.0, -1.0, 1])          # 저가 −3.5%가 한도 −3%를 지남. 100원이면 한 칸이 1%
        self.assertIsNone(C.live_row((0.0, 0.0, 0.0, 99.0, 0), self.DAILY))                                                      # 시가가 아직 없음

    def test_load_live_only_when_the_last_day_has_no_daily_bar(self):
        import json
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "today.json"), "w") as f:
                json.dump({"date": "20261218", "time": "09:41", "open": True, "q": {"A": [1, 2, 3, 4, 5]}}, f)
            days = ["20261217", "20261218"]
            self.assertEqual(B.load_live(d, days, [{"oc": [1.0, None]}]), ({"t": "09:41", "open": 1}, {"A": [1, 2, 3, 4, 5]}))
            self.assertEqual(B.load_live(d, days, [{"oc": [1.0, None]}, {"oc": [1.0, 0.5]}]), (None, {}))                         # 일봉을 받은 뒤에는 보통 날
            self.assertEqual(B.load_live(d, ["20261218", "20261221"], [{"oc": [1.0, None]}]), ({"t": "", "open": 0}, {}))          # 오늘 값이 다른 날 것이면 판단만

    def test_today_quotes_keep_only_the_latest_trading_day(self):
        import os
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "collect"))
        import naver_today as T
        row = lambda code, at, o, now, status="OPEN": {"itemCode": code, "localTradedAt": at, "openPriceRaw": o, "highPriceRaw": "4720", "lowPriceRaw": "4450",   # noqa: E731
                                                       "closePriceRaw": now, "accumulatedTradingVolumeRaw": "100", "marketStatus": status}
        out = T.parse([row("A", "2026-12-18T09:41:07+09:00", "4585", "4705"), row("B", "2026-12-17T15:30:00+09:00", "100", "101", "CLOSE"),
                       row("C", "2026-12-18T09:40:00+09:00", "0", "50"), {"itemCode": "D"}])
        self.assertEqual((out["date"], out["time"], out["open"]), ("20261218", "09:41", True))
        self.assertEqual(out["q"], {"A": [4585.0, 4720.0, 4450.0, 4705.0, 100.0]})                                               # 오늘 체결이 없거나 시가가 없는 종목은 뺀다
        self.assertEqual(T.parse([])["q"], {})


class TodayMinutes(unittest.TestCase):
    def test_live_minutes_keeps_session_and_closing_auction(self):
        import json, os, tempfile
        d = tempfile.mkdtemp()
        bars = [["0900", 100, 101, 99, 100, 5], ["0901", 100, 102, 100, 102, 5], ["0903", 102, 103, 101, 101, 5], ["1530", 104, 104, 104, 104, 9], ["1540", 104, 104, 104, 104, 1]]
        json.dump({"date": "20261218", "time": "15:30", "m": {"A": bars, "B": bars[:2]}}, open(os.path.join(d, "today_min.json"), "w"))
        out = B.live_minutes(d, "20261218")
        a = out["A"]
        self.assertEqual((a["t0"], a["o"], a["cl"], a["fin"], a["live"]), (540, 100, 104, 1, 1))                 # 종가는 15:30 봉, 15:40(시간외)은 뺀다
        self.assertEqual(B.dec24_for_test(a["c"]), [100, 102, 102, 101])                                       # 09:02는 빈 분이라 앞 값으로 채운다
        self.assertEqual((out["B"]["cl"], out["B"]["fin"]), (102, 0))                                          # 장중이면 지금 값, 끝나지 않음
        self.assertEqual(B.live_minutes(d, "20261219"), {})                                                    # 다른 날의 파일이면 쓰지 않는다

    def test_slip_for_today_uses_the_five_days_before(self):
        daily = {"20261211": (100.0, 102.0, 98.0, 100.0, 1), "20261214": (100.0, 102.0, 98.0, 100.0, 1), "20261215": (100.0, 102.0, 98.0, 100.0, 1),
                 "20261216": (100.0, 102.0, 98.0, 100.0, 1), "20261217": (100.0, 102.0, 98.0, 100.0, 1)}
        sl = B.slip_series(["20261217", "20261218"], daily, k=0.03, live_open=4000.0)
        self.assertAlmostEqual(sl[1], 0.03 * 4.0 + 0.5 * 5 / 4000 * 100)                                       # 하루 폭 4% × 0.03 + 호가 반 칸
        self.assertIsNone(B.slip_series(["20261218"], daily, k=0.03)[0])                                       # 시가를 모르면 비운다


if __name__ == "__main__":
    unittest.main()
