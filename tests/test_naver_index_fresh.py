"""지수 받기(collect/naver_index.py): 야후가 간밤 장의 줄을 덜 준 날 다시 받고, 끝내 없으면 알린다(2026-12-23 16:03에 실제로 있었던 일). 인터넷을 쓰지 않는다."""
import datetime
import importlib.util
import os
import unittest
import zoneinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("naver_index", os.path.join(ROOT, "collect", "naver_index.py"))
NI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(NI)
NY = zoneinfo.ZoneInfo("America/New_York")
ROW = (1.0, 1.0, 1.0, 1.0, 0.0)


def ny(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=NY)


class UsDone(unittest.TestCase):
    def test_before_and_after_the_close(self):
        self.assertEqual(NI.us_done(ny("2026-12-23 02:03")), "20261222")      # 한국 12-23 16:03: 간밤(12-22) 장이 있어야 한다
        self.assertEqual(NI.us_done(ny("2026-12-23 16:14")), "20261222")
        self.assertEqual(NI.us_done(ny("2026-12-23 16:15")), "20261223")

    def test_weekend_and_holidays_are_skipped(self):
        self.assertEqual(NI.us_done(ny("2026-12-26 10:00")), "20261224")      # 토요일, 금요일은 성탄절
        self.assertEqual(NI.us_done(ny("2026-12-28 02:00")), "20261224")
        self.assertEqual(NI.us_done(ny("2026-11-27 03:00")), "20261125")      # 추수감사절 다음 날 새벽
        self.assertEqual(NI.us_done(ny("2027-01-04 01:00")), "20261231")      # 새해 첫 월요일 새벽: 1월 1일은 휴장


class Fresh(unittest.TestCase):
    def fetcher(self, ok_from):
        calls = []

        def fetch(sym):
            calls.append(sym)
            return {"20261221": ROW} if len(calls) < ok_from else {"20261221": ROW, "20261222": ROW}
        return fetch, calls

    def test_no_retry_when_the_row_is_there(self):
        fetch, calls = self.fetcher(1)
        S, late = NI.yahoo_fresh("^X", "20261222", fetch=fetch, sleep=lambda s: self.fail("기다리면 안 된다"))
        self.assertEqual((max(S), late, len(calls)), ("20261222", False, 1))

    def test_retries_until_the_row_comes(self):
        fetch, calls = self.fetcher(3)
        waits = []
        S, late = NI.yahoo_fresh("^X", "20261222", fetch=fetch, sleep=waits.append)
        self.assertEqual((max(S), late, len(calls), waits), ("20261222", False, 3, [20, 20]))

    def test_gives_up_and_says_so(self):
        fetch, calls = self.fetcher(99)
        S, late = NI.yahoo_fresh("^X", "20261222", fetch=fetch, sleep=lambda s: None)
        self.assertEqual((max(S), late, len(calls)), ("20261221", True, 4))

    def test_without_a_calendar_it_takes_what_it_gets(self):
        fetch, calls = self.fetcher(99)
        S, late = NI.yahoo_fresh("^X", None, fetch=fetch, sleep=lambda s: self.fail("기다리면 안 된다"))
        self.assertEqual((late, len(calls)), (False, 1))


if __name__ == "__main__":
    unittest.main()
