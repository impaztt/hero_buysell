"""세 번째 독립 검토(팀 8, 2026-12-24 오후, 검토자 둘)가 찾은 것의 되풀이 시험. 키움 · 네이버에 붙지 않는다. 주문 코드는 없다.
가상 장부(live/book.py)
  a1 든 채로 종가를 받지 못한 날(잠듦 · 멈춤)의 끝 돈을 다음 장날 아침에 일봉 종가로 다시 적는다(어제의 끝 돈 = 오늘 아침 돈)
  a2 프로그램이 하루 넘게 쉬었어도 장부가 간 마지막 날의 종가로 맞춘다(가장 새 일봉이 아니라)
  a3 밤 몫을 든 휴장일에 9시 뒤에 떠도 다음 장날 아침에 '끝내지 못한 주문'이라고 하지 않는다
  a4 휴장일 아침의 '넘겨 들고 있음' 알림은 '오늘 시가에 판다'고 하지 않는다
  a6 기록 쓰기가 한 번 실패해도 알림(한도 · 거둠)은 빠지지 않는다
읽는 쪽(web/build.py · web/template.html)
  a5 장부의 알림은 화면 자료에서 잘리지 않는다 · 다시 뜬 날의 맞대기 전 큰 숫자는 '—'
실행 프로그램(live/shadow.py · live/run_shadow.sh · live/health.py · live/preflight.py · live/watch.sh)
  b1 진짜 실행은 떠 있는 시험 실행을 끝내고 뜬다 · b2 시험과 진짜는 같은 자물쇠를 쥔다 · b3 휴장일의 짧은 끊김은 REAL 한 줄에 풀리지 않는다
  b4 15:30 ~ 15:40에 죽은 날은 '죽음' 줄과 알림을 남긴다 · b5 스크립트는 뜨자마자 '띄움' 줄을 찍는다 · b6 장 전 점검은 '띄우는 중'을 안다
  b7 다시 띄우기는 '연달아' 다섯 번까지(손으로 다시 띄우면 처음부터, 30분 넘게 돈 뒤에는 처음부터)
"""
import contextlib
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from live import book as BK
from live import health as H
from live import preflight as PF
from live import shadow as SH
from web import build as WB
from tests import test_preflight as TP
from tests import test_rev3 as R3

S = SH.sec
G, P, M = "233740", "229200", 10_000_000
D0, D1, D2, D3, D4 = "20261214", "20261215", "20261216", "20261217", "20261218"     # 월 ~ 금
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIGHT = {"kq5": 2.0, "kq_prev": 1000.0, "vix": 25.0}


def prev(day, g=4000.0, p=12000.0):
    return {G: (g, day), P: (p, day)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "book.json")
        self.notes = []

    def book(self, day, pv, night=None, closed=None, close_of=None, shift=(0, 0), path=None, note=None):
        return BK.Book(path or self.path, day, M, prev_close=lambda c: pv.get(c), weight=lambda c: 1.0, night=night,
                       note=note or (lambda kind, t, **kw: self.notes.append((kind, kw))), closed=closed, close_of=close_of, shift=shift)

    def alerts(self, since=0):
        return [kw["msg"] for kind, kw in self.notes[since:] if kind == "book_alert"]

    def buy_day(self, b, px=4000, pp=12000):
        """산다인 날: 9시 시가 뒤 판정 → 다음 체결의 매도호가에 낮 몫을 산다."""
        b.on_clock(S("085000"))
        for c, p in ((G, px), (P, pp)):
            b.on_open(c, S("090010"), p)
            b.on_tick(c, S("090010"), p, p + 5, p)
        b.on_decision(True, "시험", S("090014"), S("090010"))
        for c, p in ((G, px), (P, pp)):
            b.on_tick(c, S("090015"), p, p + 5, p)
        self.assertIn("day", b.s["acc"]["gen"]["legs"])

    def night_lot(self, day, pv, **kw):
        """쉬는 날 · 밤에 산다 → 종가 단일가에 밤 몫을 산다."""
        b = self.book(day, pv, night=NIGHT, **kw)
        for c, p in ((G, 4000), (P, 12000)):
            b.on_tick(c, S("151900"), p, p + 5, p)
        b.on_index("kq", S("151900"), 970.0)
        b.on_clock(S("151901"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 4000)
        b.on_close(P, S("153000"), 12000)
        b.finish()
        self.assertIn("night", b.s["acc"]["gen"]["legs"])
        return b


# ---------------------------------------------------------------- a1
class DayEndOfADaySleptThrough(Base):
    def slept(self, same_evening):
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        for c, p in ((G, 4000), (P, 12000)):
            b.on_tick(c, S("140000"), p, p + 5, p)                         # 14:00의 마지막 체결 뒤 잠듦
        if same_evening:
            b.on_clock(S("180000"))                                        # 같은 날 저녁에 깨서 끝냄
        return b.finish()

    def test_row_is_rewritten_at_the_daily_close_next_morning(self):
        """낮 몫을 든 채 잠들어 종가를 못 받았다: 깬 프로세스의 finish는 잠들기 전 값(4,000원)으로 그날의 끝 돈을 적는다.
        다음 날 아침 돈은 일봉 종가(3,400원, −15%)로 매긴다 → 고치기 전에는 그 차이(약 150만 원)가 어느 날의 손익에도 없었다."""
        for same in (True, False):
            with self.subTest(same_evening=same):
                self.path = os.path.join(self.tmp.name, "b%d.json" % same)
                r = self.slept(same)
                self.assertGreater(r["acc"]["gen"]["ret"], -1.0)           # 잠들기 전 값으로 적힌 그날의 줄
                n0 = len(self.notes)
                b = self.book(D2, prev(D1, 3400.0, 11000.0))
                for k in ("gen", "pen"):
                    a = b.s["acc"][k]
                    self.assertEqual(a["eq"][-1][0], D1)
                    self.assertEqual(a["eq"][-1][1], round(a["eq0"]), k)   # 어제의 끝 돈 = 오늘 아침 돈
                self.assertLess(b.s["acc"]["gen"]["eq"][-1][2], -14.0)
                self.assertEqual(sum("끝 돈을 일봉 종가로 다시 적음" in m for m in self.alerts(n0)), 2)
                b.on_clock(S("085000"))
                for c, p in ((G, 3400), (P, 11000)):
                    b.on_open(c, S("090010"), p)
                    b.on_tick(c, S("090011"), p, p + 5, p)
                b.on_close(G, S("153000"), 3400)
                b.on_close(P, S("153000"), 11000)
                b.finish()
                for k in ("gen", "pen"):
                    a, q = b.s["acc"][k], 1.0
                    for x in a["eq"]:
                        q *= 1 + x[2] / 100
                    cap = b.s["cap"]
                    self.assertAlmostEqual((q - 1) * 100, (a["eq"][-1][1] / cap - 1) * 100, places=2)   # 날 수익률을 곱한 값 = 실제

    def test_a_day_that_saw_its_close_is_left_alone(self):
        """종가 단일가를 받은 날: 줄을 다시 적지 않는다(일봉 종가와 받은 종가가 조금 달라도)."""
        b = self.book(D1, prev(D0), night=NIGHT)
        for c, p in ((G, 4000), (P, 12000)):
            b.on_tick(c, S("151900"), p, p + 5, p)
        b.on_index("kq", S("151900"), 970.0)
        b.on_clock(S("151901"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 4000)
        b.on_close(P, S("153000"), 12000)
        b.finish()
        rows = {k: list(b.s["acc"][k]["eq"][-1]) for k in ("gen", "pen")}
        n0 = len(self.notes)
        b2 = self.book(D2, prev(D1, 3990.0, 11990.0))                      # 일봉 종가가 받은 종가와 조금 다르다
        self.assertEqual({k: b2.s["acc"][k]["eq"][-1] for k in ("gen", "pen")}, rows)
        self.assertFalse(any("다시 적음" in m for m in self.alerts(n0)))

    def test_stale_daily_bar_does_not_rewrite(self):
        """어제의 일봉이 아직 없으면(가장 새 일봉이 그제 것) 다시 적지 않는다."""
        self.slept(True)
        row = list(self.book(D1, prev(D0)).s["acc"]["gen"]["eq"][-1])
        n0 = len(self.notes)
        b = self.book(D2, prev(D0, 3400.0, 11000.0))
        self.assertEqual(b.s["acc"]["gen"]["eq"][-1], row)
        self.assertFalse(any("다시 적음" in m for m in self.alerts(n0)))


# ---------------------------------------------------------------- a2
class TheLastDayOfTheLedgerNotTheNewestBar(Base):
    CLOSES = {(G, D1): 4100.0, (P, D1): 12100.0, (G, D2): 3600.0, (P, D2): 11000.0}

    def close_of(self, c, d):
        return self.CLOSES.get((c, d))

    def test_missed_close_is_settled_at_that_days_close_after_a_skipped_day(self):
        """D1 15:20에 종가 주문(제때)을 만들고 죽었다. D2는 통째로 돌지 않았다. D3 아침의 가장 새 일봉은 D2 것이다:
        고치기 전에는 '어제의 일봉이 없어 맞추지 못함'이라 하고, D1의 끝 돈을 D2 종가(3,600원)로 적었다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_clock(S("152000"))
        self.assertTrue(b.s["acc"]["gen"]["orders"][D1 + ":day:sell"]["insess"])
        n0 = len(self.notes)
        b3 = self.book(D3, prev(D2, 3600.0, 11000.0), close_of=self.close_of)
        a = b3.s["acc"]["gen"]
        self.assertEqual(a["legs"], {})                                     # D1 종가에 팔렸다
        self.assertEqual((a["trades"][-1]["out"], a["trades"][-1]["sell"]), (D1, 4100.0))
        self.assertEqual(a["eq"][-1][0], D1)
        self.assertEqual(a["eq"][-1][1], round(a["eq0"]))
        self.assertGreater(a["eq"][-1][2], 2.0)                             # 4,005 → 4,100
        al = self.alerts(n0)
        self.assertFalse(any("일봉이 없어" in m for m in al), al)
        self.assertEqual(sum("일봉 종가 4100원으로 맞춤" in m for m in al), 1)

    def test_without_the_lookup_it_stays_as_before(self):
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_clock(S("152000"))
        n0 = len(self.notes)
        b3 = self.book(D3, prev(D2, 3600.0, 11000.0))                       # close_of를 주지 않았다(옛 호출)
        self.assertIn("day", b3.s["acc"]["gen"]["legs"])
        self.assertTrue(any("일봉이 없어 맞추지 못함" in m for m in self.alerts(n0)))

    def test_carried_lot_is_marked_at_the_last_days_close(self):
        """종가 주문도 못 만들고 죽은 날(14:00) + 다음 날 통째로 쉼: D1의 끝 돈은 D1 종가로 적고, 넘겨 든 몫은 D3 시가에 판다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.save()
        n0 = len(self.notes)
        b3 = self.book(D3, prev(D2, 3600.0, 11000.0), close_of=self.close_of)
        a = b3.s["acc"]["gen"]
        q = a["legs"]["day"]["qty"]
        self.assertEqual(a["legs"]["day"]["mark"], 4100.0)
        self.assertEqual(a["eq"][-1], [D1, round(a["cash"] + a["keep"] + q * 4100.0), a["eq"][-1][2]])
        self.assertEqual(a["eq"][-1][1], round(a["eq0"]))
        self.assertTrue(any("팔았어야 할 날을 넘겨 들고 있음" in m for m in self.alerts(n0)))
        b3.on_clock(S("085000"))
        b3.on_open(G, S("090010"), 3600)
        self.assertEqual(b3.s["acc"]["gen"]["legs"], {})

    def test_lookup_that_fails_or_knows_nothing_falls_back(self):
        for f in (lambda c, d: None, lambda c, d: 1 / 0, lambda c, d: "4100", lambda c, d: -5):
            self.path = os.path.join(self.tmp.name, "f%d.json" % len(self.notes))
            b = self.book(D1, prev(D0))
            self.buy_day(b)
            b.save()
            b3 = self.book(D3, prev(D2, 3600.0, 11000.0), close_of=f)
            self.assertEqual(b3.s["acc"]["gen"]["legs"]["day"]["mark"], 3600.0)   # 전처럼 가장 새 일봉으로


# ---------------------------------------------------------------- a3 · a4
class Holidays(Base):
    OFF = {D2, D3}

    def cal(self, d):
        return d in self.OFF

    def test_late_start_on_a_holiday_with_a_night_lot_is_quiet_next_morning(self):
        """밤 몫을 든 휴장일에 9시 뒤(잠들었다 깸)에 뜨면 시가 매도가 '바로'로 만들어진다. 팔 수 없던 것이 정상이다."""
        for first in ("085000", "093000", "152500"):
            with self.subTest(first=first):
                self.path = os.path.join(self.tmp.name, "h%s.json" % first)
                self.night_lot(D1, prev(D0), closed=self.cal)
                n0 = len(self.notes)
                h = self.book(D2, prev(D1), closed=self.cal)
                for t in (first, "103100", "152000", "153900"):
                    if t >= first:
                        h.on_clock(S(t))
                self.assertEqual(self.alerts(n0), [])                       # 휴장일: 값이 없다는 알림도 울리지 않는다
                self.OFF = {D2}
                b = self.book(D3, prev(D1), closed=self.cal)
                self.OFF = {D2, D3}
                self.assertEqual(self.alerts(n0), [], first)
                self.assertEqual([x[0] for x in b.s["acc"]["gen"]["eq"]], [D1])   # 휴장일은 하루로 세지 않는다
                self.assertIn("night", b.s["acc"]["gen"]["legs"])
                q = b.s["acc"]["gen"]["legs"]["night"]["qty"]
                b.on_clock(S("085000"))                                     # 다음 장날: 시가 단일가에 한 번만 판다
                b.on_open(G, S("090005"), 4100)
                b.on_open(P, S("090005"), 12100)
                b.on_tick(G, S("090006"), 4100, 4105, 4100)
                for k, px in (("gen", 4100.0), ("pen", 12100.0)):
                    a = b.s["acc"][k]
                    self.assertEqual(a["legs"], {})
                    self.assertEqual([(t["leg"], t["in"], t["out"], t["sell"]) for t in a["trades"]], [("night", D1, D3, px)])
                self.assertEqual(b.s["acc"]["gen"]["trades"][0]["qty"], q)
                self.assertEqual(self.alerts(n0), [], first)

    def test_same_thing_on_a_trading_day_still_alerts(self):
        """장날인데 늦게 떠서 '바로' 매도가 체결 없이 남았다: 전처럼 알린다(달력이 장날이라고 한다)."""
        self.night_lot(D1, prev(D0), closed=lambda d: False)
        h = self.book(D2, prev(D1), closed=lambda d: False)
        h.on_clock(S("093000"))
        n0 = len(self.notes)
        self.book(D3, prev(D1), closed=lambda d: False)
        self.assertTrue(any("끝내지 못한 주문 1개(매도)" in m for m in self.alerts(n0)))

    def test_no_price_alert_still_rings_when_ticks_came_on_a_listed_holiday(self):
        """표가 틀려 장이 열린 날(체결이 왔다)에는 값이 끊긴 알림이 그대로 난다."""
        self.night_lot(D1, prev(D0), closed=self.cal)
        h = self.book(D2, prev(D1), closed=self.cal)
        h.on_clock(S("093000"))
        h.on_tick(G, S("093001"), 4000, 4005, 4000)
        n0 = len(self.notes)
        h2 = self.book(D2, prev(D1), closed=self.cal)                       # 다시 뜬 것처럼: 든 채로 값이 없다
        h2.last[G] = (S("093001"), 4000, 4005, 4000)
        h2.s["acc"]["gen"]["legs"].setdefault("night", {"qty": 1, "buy": 4000.0, "day": D1})
        h2.on_clock(S("100000"))
        self.assertTrue(any("체결이" in m and "없음" in m for m in self.alerts(n0)))

    def test_overdue_alert_does_not_promise_todays_open_on_a_holiday(self):
        """12-30에 낮 몫을 든 채 잠든 뒤 12-31 · 01-01 아침에도 '오늘 시가에 판다'고 했다."""
        b = self.book(D1, prev(D0), closed=self.cal)
        self.buy_day(b)
        b.save()
        for d, word in ((D2, "오늘은 휴장일이라 다음 장날 시가에 판다"), (D3, "오늘은 휴장일이라 다음 장날 시가에 판다"), (D4, "오늘 시가에 판다(늦게 떴으면 바로)")):
            n0 = len(self.notes)
            x = self.book(D4 if d == D4 else d, prev(D1), closed=self.cal)
            al = [m for m in self.alerts(n0) if m.startswith("일반: 팔았어야 할 날을 넘겨")]
            self.assertEqual(len(al), 1, d)
            self.assertTrue(al[0].endswith(word), al[0])
            self.assertEqual("오늘 시가에 판다" in al[0], d == D4)
            x.on_clock(S("085000"))


class HolidayEndToEnd(Base):
    def test_listed_holiday_with_a_night_lot_is_quiet_in_the_live_program(self):
        """실시간 프로그램을 처음부터 끝까지(가짜 키움 · 가짜 시계): 밤 몫을 든 채 맞은 휴장일(표에 있는 날)에는 장부의 알림이 하나도 없고, 든 것과 돈이 그대로다."""
        self.assertEqual(R3.LIVE_DAY, D2)
        self.night_lot(D1, prev(D0))
        with open(self.path, encoding="utf-8") as f:
            state = f.read()
        legs = json.loads(state)["acc"]["gen"]["legs"]

        def keep(out):
            rows = []
            for n in sorted(os.listdir(out)):
                if n.startswith("shadow_") and n.endswith(".jsonl"):
                    with open(os.path.join(out, n), encoding="utf-8") as f:
                        rows += [json.loads(x) for x in f]
            with open(os.path.join(out, "book_live.json"), encoding="utf-8") as f:
                return rows, json.load(f)
        for start, until in (("083500", "103100"), ("093000", "154000")):
            with self.subTest(start=start):
                r = R3.run_live(start, lambda now, ws: {}, holiday="시험 휴장일", pre={"book_live.json": state}, keep=keep)
                rows, book = r["extra"]
                self.assertEqual(r["rc"], 0)
                self.assertEqual([x["msg"] for x in rows if x["kind"] == "book_alert"], [])
                a = book["acc"]["gen"]
                self.assertEqual(a["legs"]["night"]["qty"], legs["night"]["qty"])
                self.assertEqual([x[0] for x in a["eq"]], [D1])            # 휴장일은 하루로 세지 않는다
                self.assertEqual(a["trades"], [])


# ---------------------------------------------------------------- a6
class AlertsSurviveOneFailedWrite(Base):
    class Log:
        def __init__(self):
            self.rows = []

        def w(self, t, kind, **kw):
            self.rows.append((kind, kw))

    def run_limit(self, fail):
        st = {"n": 0, "on": False}
        notes = []

        def note(kind, t, **kw):
            if fail and st["on"] and kind == fail and not st["n"]:
                st["n"] = 1
                raise OSError(28, "No space left on device")
            notes.append((kind, kw))
        path = os.path.join(self.tmp.name, "w%s.json" % (fail or "x"))
        mk = lambda: self.book(D1, prev(D0), path=path, note=note)          # noqa: E731
        b = mk()
        self.buy_day(b)
        sd = SH.ShadowDay.__new__(SH.ShadowDay)
        sd.book, sd.book_make, sd.bk_wait, sd.log = b, mk, 0, self.Log()
        st["on"] = True
        sd._bk("on_tick", G, S("100000"), 3150, 3155, 3150)                 # −21%: 알림(−10%) · 한도(−20%)
        sd._bk("on_tick", G, S("100001"), 3150, 3155, 3150)
        sd._bk("on_clock", S("100002"))
        return [kw["msg"] for kind, kw in notes if kind == "book_alert"], sd

    def test_limit_alerts_are_all_there_whatever_write_failed(self):
        want = None
        for fail in (None, "book_order", "book_alert", "book_fill"):
            with self.subTest(fail=fail):
                al, sd = self.run_limit(fail)
                self.assertEqual(sum("한도는" in m for m in al), 1, al)
                self.assertEqual(sum("모두 팔고 오늘은 더 사지 않음" in m for m in al), 1, al)
                a = sd.book.s["acc"]["gen"]
                self.assertTrue(a["halted"])
                self.assertEqual(a["legs"], {})                             # 팔았다(두 번 팔지 않았다)
                self.assertEqual(sum(1 for x in a["trades"]), 1)
                want = want or (round(a["cash"]), a["trades"][0]["qty"])
                self.assertEqual((round(a["cash"]), a["trades"][0]["qty"]), want)   # 돈 · 수량은 쓰기 실패와 상관없이 같다
                self.assertEqual(len(sd.log.rows), 1 if fail in ("book_order", "book_fill") else 0)   # 알림 줄을 못 적은 것은 장부를 다시 읽게 하지 않는다

    def test_tell_is_not_marked_told_until_it_is_written(self):
        bad = {"on": True}

        def note(kind, t, **kw):
            if bad["on"]:
                raise OSError("쓰기 실패")
            self.notes.append((kind, kw))
        b = BK.Book(None, D1, M, note=note)
        b.tell("x", 1, "알림 하나")                                         # 적지 못해도 밖으로 오류를 내지 않는다
        self.assertNotIn("x", b.told)
        self.assertEqual(b.owed, {"x": ["알림 하나", D1]})
        bad["on"] = False
        b2 = BK.Book(None, D1, M, note=note)
        b2.adopt(b)                                                         # 파일에서 다시 읽어 이어 가는 장부가 빚을 이어받는다
        b2.on_clock(S("100000"))
        self.assertEqual(self.alerts(), ["알림 하나"])
        self.assertEqual((b2.owed, "x" in b2.told), ({}, True))
        b2.on_clock(S("100001"))
        self.assertEqual(self.alerts(), ["알림 하나"])                      # 한 번만

    def test_an_alert_that_cannot_be_written_never_stops_the_ledger(self):
        """알림을 적는 기록만 한동안 써지지 않는다: 빚진 알림을 다시 적다가 또 실패해도 장부의 할 일은 그대로 한다(다시 읽기 세 번을 써 버리지 않는다)."""
        st = {"bad": True, "tries": 0}

        def note(kind, t, **kw):
            if kind == "book_alert" and st["bad"]:
                st["tries"] += 1
                raise OSError(5, "Input/output error")
            self.notes.append((kind, kw))
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        b._owe("x", "적지 못한 알림")
        for i in range(5):
            b.on_tick(G, S("100000") + i * 0.2, 4000, 4005, 4000)           # 같은 1초 안의 체결들: 한 번만 해 본다
        self.assertEqual(st["tries"], 1)
        b.on_clock(S("100500"))                                             # 새 알림(229200 체결이 끊김)도 적지 못한다: 빚이 하나 더 늘 뿐이다
        b.on_clock(S("152000"))                                             # 15:20의 종가 매도 주문은 그대로 만들어진다
        for k in ("gen", "pen"):
            self.assertIn(D1 + ":day:sell", b.s["acc"][k]["orders"])
        self.assertEqual(self.alerts(), [])
        self.assertIn("x", b.owed)
        n = len(b.owed)
        self.assertGreaterEqual(n, 2)
        st["bad"] = False
        b.on_clock(S("152001"))
        b.on_clock(S("152002"))
        self.assertEqual(b.owed, {})
        self.assertEqual(len(self.alerts()), n)                             # 밀린 알림이 한 번씩 모두 적힌다
        self.assertIn("적지 못한 알림", self.alerts())
        b.on_clock(S("152003"))
        self.assertEqual(len(self.alerts()), n)


# ---------------------------------------------------------------- a5 · 화면
class Reader(unittest.TestCase):
    def test_book_alerts_are_not_cut_off_the_screen_data(self):
        d = "20261229"
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "shadow_%s_live.jsonl" % d)
            rows = [{"kind": "book_alert", "t": "08:50:00", "msg": "일반: 팔았어야 할 날을 넘겨 들고 있음(…)"}]
            rows += [{"kind": "alert", "t": "09:%02d:00" % i, "msg": "프로그램 알림 %d" % i} for i in range(10)]
            rows += [{"kind": "book_alert", "t": "10:%02d:00" % i, "msg": "장부 알림 %d" % i} for i in range(7)]
            with open(f, "w", encoding="utf-8") as w:
                w.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            x = WB._sh_live([f], d, t)
            msgs = [al["msg"] for al in x["alerts"]]
            self.assertEqual(sum(m.startswith(("일반", "장부")) for m in msgs), 8)        # 장부의 알림은 모두
            self.assertEqual([m for m in msgs if m.startswith("프로그램")], ["프로그램 알림 %d" % i for i in range(4, 10)])   # 프로그램의 알림은 마지막 여섯 개
            self.assertEqual(msgs[0], rows[0]["msg"])                                  # 아침의 알림이 밀려나지 않는다 · 시각 순서 그대로
            self.assertTrue(all(set(al) == {"t", "msg"} for al in x["alerts"]))
            many = [{"kind": "book_alert", "t": "11:00:%02d" % (i % 60), "msg": "많음 %d" % i} for i in range(50)]
            with open(f, "w", encoding="utf-8") as w:
                w.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in many))
            msgs = [al["msg"] for al in WB._sh_live([f], d, t)["alerts"]]
            self.assertEqual(msgs, ["많음 %d" % i for i in list(range(10)) + list(range(30, 50))])   # 너무 많으면 앞 10 · 뒤 20

    def test_restarted_day_shows_a_dash_until_reconciled(self):
        with open(os.path.join(ROOT, "web", "template.html"), encoding="utf-8") as f:
            html = f.read()
        i = html.index("const half = L.partial && !(L.rows2 && L.rows2.length)")
        self.assertIn("if (half && r.shadow_ret != null) K2.push([`${shName(r.code)} · 그림자`, '—'", html[i:i + 700])


# ---------------------------------------------------------------- b2 · b3
class OneConnection(unittest.TestCase):
    def held(self, who, test):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(SH, "OUT", out), mock.patch.object(SH, "server_refusal", lambda mode: None):
            held = open(os.path.join(out, "live.lock"), "a+")
            self.addCleanup(held.close)
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held.write(who)
            held.flush()
            a = types.SimpleNamespace(test=test, until="154000", mode="", capital=M, no_watch=True)
            with contextlib.redirect_stdout(io.StringIO()) as said, self.assertRaises(SystemExit) as end, \
                    mock.patch.object(SH.time, "localtime", lambda *x: time.struct_time((2026, 12, 23, 9, 0, 0, 2, 357, 0))):
                SH.live(a, [(G, 1.0)], [])
            return end.exception.code, said.getvalue(), sorted(os.listdir(out))

    def test_test_and_real_runs_share_the_lock(self):
        """실시간 연결은 키 하나에 하나다. 고치기 전에는 자물쇠 이름이 달라 시험과 진짜가 같이 붙었다."""
        for who, test, word in (("real 4242\n", True, "진짜 실행 pid 4242"), ("test 4243\n", False, "시험 실행 pid 4243"), ("real 1\n", False, "진짜 실행 pid 1"), ("", True, "live.lock)")):
            with self.subTest(holder=who, test=test):
                code, said, names = self.held(who, test)
                self.assertEqual(code, 4)
                self.assertIn(word, said)
                self.assertEqual(names, ["live.lock"])                       # 기록 · 원본 · 장부를 건드리지 않았다

    def test_lock_file_says_who_holds_it(self):
        keep = lambda out: open(os.path.join(out, "live.lock"), encoding="utf-8").read()     # noqa: E731
        r = R3.run_live("200000", lambda now, ws: {}, until="200100", test=True, keep=keep)
        self.assertRegex(r["extra"], r"^test \d+\n$")
        self.assertNotIn("live_test.lock", r["names"])
        r = R3.run_live("110000", R3.market, stop_at="110100", keep=keep)
        self.assertRegex(r["extra"], r"^real \d+\n$")
        self.assertEqual(SH.lock_owner(io.StringIO("real 77\n")), ("진짜", "77"))
        self.assertEqual(SH.lock_owner(io.StringIO("test 78\n")), ("시험", "78"))
        for junk in ("", "real", "x 1\n", "real abc\n"):
            self.assertIsNone(SH.lock_owner(io.StringIO(junk)))


class HolidayShortDrops(unittest.TestCase):
    def test_wait_rule(self):
        t = S("110000")
        self.assertEqual([SH.holiday_wait(5, t, n) for n in (0, 1, 3)], [5, 5, 5])       # 연달아 세 번까지는 평소 간격
        self.assertEqual(SH.holiday_wait(20, t, 4), 300)
        self.assertEqual(SH.holiday_wait(400, t, 4), 400)
        self.assertEqual(SH.holiday_wait(2, S("090000"), 9), 30)                       # 시가 무렵: 30초에 한 번
        self.assertEqual(SH.holiday_wait(2, S("151900"), 9), 30)
        self.assertEqual(SH.holiday_wait(60, S("085700"), 9), 60)                      # 5분 기다림이 08:58로 넘어가지 않는다
        self.assertEqual(SH.holiday_wait(5, S("085500"), 9), 180)
        self.assertEqual(SH.holiday_wait(5, S("150600"), 9), 120)
        self.assertEqual(SH.holiday_wait(5, S("095700"), 9, (3600, 0)), 60)            # 10시에 여는 날
        self.assertEqual(SH.holiday_wait(5, S("160000"), 9), 300)
        self.assertEqual(SH.busy_times((3600, 3600)), ((S("095800"), S("100500")), (S("160800"), S("163100"))))

    def test_one_real_line_before_each_drop_does_not_defeat_the_slowdown(self):
        """붙자마자 장 상태(0s) 한 줄을 주고 3초 뒤 끊는 서버: REAL이 올 때마다 tries가 0이 돼 10:30까지 608번 붙었다(검토 4 b3)."""
        got = {"n": 0}

        def zero_s(now, ws):
            if ws.n == 1:                                                  # 가짜 서버는 한 번에 5초를 본다: 첫 5초 뒤에 이 줄이 나가고, 그 뒤 2초에 끊긴다
                ws.q.append({"trnm": "REAL", "data": [{"type": "0s", "item": "", "values": {"215": "0", "20": "083000", "214": "000000"}}]})
                got["n"] += 1
            return {"drop": ws.n > 6}
        r = R3.run_live("083500", zero_s, holiday="시험 휴장일")
        self.assertEqual(r["rc"], 0)
        self.assertGreater(got["n"], 60)
        self.assertLess(len(r["tries"]), 160)
        self.assertGreater(len(r["tries"]), 60)
        r2 = R3.run_live("083500", zero_s)                                  # 표에 없는 날은 전처럼 평소 간격(끊긴 장날을 놓치지 않게)
        self.assertGreater(len(r2["tries"]), 300)

    def test_wrong_table_still_gets_the_open(self):
        """휴장일 표가 틀려 장이 열린 날 + 9시 앞에 짧은 끊김이 이어짐: 9시 무렵에는 30초 안에 다시 붙어 시가 뒤의 체결을 받는다."""
        def flow(now, ws):
            if now < S("085955"):
                return {"drop": ws.n > 2}
            return R3.market(now, ws)
        r = R3.run_live("084000", flow, holiday="잘못 적은 휴장일", stop_at="091000")
        self.assertEqual(r["rc"], 0)
        self.assertGreater(r["summary"]["ticks"], 100)
        self.assertLess(r["tries"][-1], "09:00:30", r["tries"][-6:])       # 5분에 한 번이었다면 마지막으로 붙는 때가 09:01을 넘는다
        self.assertGreaterEqual(r["tries"][-1], "08:58:00")
        self.assertLess(len([t for t in r["tries"] if t < "08:58:00"]), 12)   # 그 앞에서는 5분에 한 번


# ---------------------------------------------------------------- b1 · b2 · b4 · b5 · b7: 띄우는 스크립트를 가짜 도구로 돌린다
STUBS = {
    "date": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
if [ "${1:-}" = "-r" ] || [ "${1:-}" = "-j" ]; then exec /bin/date "$@"; fi
exec /bin/date -j -r "$(cat "$CTL/now")" "$@"
''',
    "sleep": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
n=${1%.*}; echo $(( $(cat "$CTL/now") + n )) > "$CTL/now"
echo "sleep $1" >> "$CTL/calls.log"
''',
    "python3": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "live.notify" ]; then
  shift 2
  { printf 'notify'; for a in "$@"; do printf ' [%s]' "$a"; done; printf '\\n'; } >> "$CTL/notify.log"
  exit 0
fi
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "live.preflight" ] && { [ "${3:-}" = "--holiday" ] || [ "${3:-}" = "--hours" ]; }; then
  cd "@ROOT@" && exec /usr/bin/python3 -m live.preflight "$3" "$4"
fi
if [ "${1:-}" = "-c" ]; then exit 0; fi
echo "python3 UNEXPECTED $*" >> "$CTL/calls.log"; exit 99
''',
    "uvx": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
if [ "$*" = "--from kwcli kiwoomcli auth refresh" ]; then echo "만료 시각: 내일 08:36"; exit 0; fi
case "$*" in
  "--from kwcli python -m live.shadow live"*)
    echo "$(/bin/date -j -r "$(cat "$CTL/now")" +%T) live${*#--from kwcli python -m live.shadow live}" >> "$CTL/calls.log"
    /bin/ps -o command= -p $PPID >> "$CTL/parent.log" 2> /dev/null      # 이 프로그램을 띄운 스크립트의 명령줄(시험이면 끝에 --test)
    line="$(head -1 "$CTL/runs")"; tail -n +2 "$CTL/runs" > "$CTL/runs.tmp"; mv "$CTL/runs.tmp" "$CTL/runs"
    [ -z "$line" ] && line="154005 0"
    set -- $line; to="$1"; rc="$2"
    day="$(/bin/date -j -r "$(cat "$CTL/now")" +%Y%m%d)"
    case "$to" in
      +*) echo $(( $(cat "$CTL/now") + ${to#+} )) > "$CTL/now" ;;
      *_*) /bin/date -j -f "%Y%m%d_%H%M%S" "$to" +%s > "$CTL/now" ;;
      *) /bin/date -j -f "%Y%m%d %H%M%S" "$day $to" +%s > "$CTL/now" ;;
    esac
    exit "$rc" ;;
esac
echo "uvx UNEXPECTED $*" >> "$CTL/calls.log"; exit 98
''',
    "uv": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
case "$*" in
  *"python -c pass") exit 0 ;;
  *"-m sim.fastpup --prepare")
    echo $(( $(cat "$CTL/now") + 15 )) > "$CTL/now"
    D="$(/bin/date -j -r "$(cat "$CTL/now")" +%Y%m%d)"; mkdir -p collect/data/shadow; head -c 2000000 /dev/zero > "collect/data/shadow/fastpup_$D.pkl"
    echo "준비 끝: $D · 가짜"; exit 0 ;;
esac
exit 97
''',
    "pmset": '''#!/bin/bash
echo "Now drawing from 'AC Power'"
''',
    "caffeinate": '''#!/bin/bash
exit 0
''',
    "pgrep": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
echo "pgrep $*" >> "$CTL/calls.log"
if [ -s "$CTL/pgrep_seq" ]; then
  line="$(head -1 "$CTL/pgrep_seq")"; tail -n +2 "$CTL/pgrep_seq" > "$CTL/pgrep_seq.tmp"; mv "$CTL/pgrep_seq.tmp" "$CTL/pgrep_seq"
  [ "$line" = "-" ] && exit 1
  echo "$line"; exit 0
fi
[ -s "$CTL/pgrep_out" ] || exit 1
cat "$CTL/pgrep_out"
''',
    "ps": '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
pid="${@: -1}"
case "$*" in
  *"command="*) cat "$CTL/ps_cmd_$pid" 2> /dev/null ;;
  *) cat "$CTL/ps_lstart_$pid" 2> /dev/null ;;
esac
''',
}
REAL_CMD = "/x/bin/python -m live.shadow live"
TEST_CMD = "/x/bin/python -m live.shadow live --test --until 091000"


@unittest.skipUnless(sys.platform == "darwin" and os.path.exists("/bin/date"), "맥의 date · bash 3.2로 띄우는 스크립트를 돌린다")
class LauncherBox(unittest.TestCase):
    """띄우는 스크립트를 가짜 도구만 보이는 곳에서 돌리는 틀(시험은 아래 Launcher와 tests/test_rev5.py에 있다)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w = os.path.realpath(self.tmp.name)
        for d in ("repo/live", "stubs", "ctl", "home"):
            os.makedirs(os.path.join(self.w, d))
        with open(os.path.join(ROOT, "live", "run_shadow.sh"), encoding="utf-8") as f:
            sh = f.read()
        self.assertEqual(len(re.findall(r"(?m)^export PATH=.*$", sh)), 1)
        sh = re.sub(r"(?m)^export PATH=.*$", 'export PATH="%s:/usr/bin:/bin:/usr/sbin:/sbin"' % os.path.join(self.w, "stubs"), sh)   # 가짜 도구만 보게(진짜 uvx · 키움 · 알림 센터를 건드리지 않는다)
        self.put("repo/live/run_shadow.sh", sh, 0o755)
        for name, body in STUBS.items():
            self.put("stubs/" + name, body.replace("@ROOT@", ROOT), 0o755)
        for name in ("runs", "calls.log", "notify.log", "pgrep_out"):
            self.put("ctl/" + name, "")
        self.dummies = []

    def tearDown(self):
        for p in self.dummies:
            if p.poll() is None:
                p.kill()
            p.wait()

    def put(self, rel, text, mode=0o644):
        p = os.path.join(self.w, rel)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(p, mode)

    def get(self, rel):
        try:
            with open(os.path.join(self.w, rel), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def dummy(self, cmd, born="Mon Dec 28 08:31:00 2026"):
        """떠 있는 그림자 매매 흉내: 진짜로 떠 있는 프로세스(sleep)의 pid를 쓴다 → 스크립트의 kill이 엉뚱한 프로세스에 가지 않는다."""
        p = subprocess.Popen(["/bin/sleep", "120"])
        self.dummies.append(p)
        self.put("ctl/ps_cmd_%d" % p.pid, cmd + "\n")
        self.put("ctl/ps_lstart_%d" % p.pid, born + "\n")
        return p

    def alive(self, p):
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return True
        return False

    def run_sh(self, start, runs="", **env):
        now = subprocess.run(["/bin/date", "-j", "-f", "%Y%m%d %H%M%S", start, "+%s"], capture_output=True, text=True, check=True).stdout.strip()
        self.put("ctl/now", now + "\n")
        self.put("ctl/runs", runs)
        self.put("ctl/calls.log", "")                                       # 한 시험에서 여러 번 돌려도 그 실행의 것만 본다
        self.put("ctl/notify.log", "")
        e = dict({"HOME": os.path.join(self.w, "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "ko_KR.UTF-8"}, **env)
        r = subprocess.run(["/bin/bash", os.path.join(self.w, "repo", "live", "run_shadow.sh")], env=e, capture_output=True, text=True, timeout=60)
        d = start[:8]
        return {"rc": r.returncode, "log": self.get("repo/collect/data/shadow/run_%s.txt" % d), "tlog": self.get("repo/collect/data/shadow/run_%s_test.txt" % d),
                "notify": self.get("ctl/notify.log"), "calls": self.get("ctl/calls.log").splitlines(), "err": r.stderr}

    def lives(self, r):
        return [x for x in r["calls"] if " live" in x and not x.startswith(("pgrep", "sleep"))]


class Launcher(LauncherBox):
    # ---- b1
    def test_real_run_takes_over_from_a_test_run(self):
        """08:35의 진짜 실행인데 08:31에 띄운 시험 실행이 떠 있다: 고치기 전에는 '이미 돌고 있음'으로 그만둬 그날의 판정 · 장부 · 원본이 통째로 없었다."""
        p = self.dummy(TEST_CMD)
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 083500")
        self.assertEqual(r["rc"], 0, r["err"])
        self.assertIn("시험 실행이 떠 있어 끝내고 진짜 실행을 띄운다(pid %d)" % p.pid, r["log"])
        self.assertFalse(self.alive(p))
        self.assertEqual(len(self.lives(r)), 1)
        self.assertNotIn("--test", self.lives(r)[0])
        self.assertNotIn("이미 돌고 있음", r["log"])

    def test_test_run_does_not_start_while_the_real_one_runs(self):
        p = self.dummy(REAL_CMD)
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 100000", SHADOW_UNTIL="100500")
        self.assertEqual(r["rc"], 0)
        self.assertIn("진짜 실행이 돌고 있어 시험은 띄우지 않는다(pid %d)" % p.pid, r["tlog"])
        self.assertTrue(self.alive(p))
        self.assertEqual(self.lives(r), [])
        self.assertEqual(r["log"], "")                                      # 그날의 진짜 실행 기록은 건드리지 않는다

    def test_same_kind_already_running_is_left_alone(self):
        for cmd, env, key in ((REAL_CMD, {}, "log"), (TEST_CMD, {"SHADOW_UNTIL": "100500"}, "tlog")):
            with self.subTest(cmd=cmd):
                p = self.dummy(cmd)
                self.put("ctl/pgrep_out", "%d\n" % p.pid)
                r = self.run_sh("20261228 100000", **env)
                self.assertIn("이미 돌고 있음(pid %d)" % p.pid, r[key])
                self.assertTrue(self.alive(p))
                self.assertEqual(self.lives(r), [])
                self.assertNotIn("띄움", r[key])

    def test_process_left_from_another_day_is_still_replaced(self):
        p = self.dummy(REAL_CMD, born="Thu Dec 24 08:35:20 2026")
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 083500")
        self.assertIn("20261224 에 뜬 그림자 매매가 남아 있어 끝내고 새로 띄운다(pid %d)" % p.pid, r["log"])
        self.assertFalse(self.alive(p))
        self.assertEqual(len(self.lives(r)), 1)

    # ---- b2
    def test_lock_held_by_a_test_run_is_taken_over_once(self):
        """두 스크립트가 준비하는 사이에 시험 쪽 프로그램이 먼저 붙었다(끝난 값 4): 진짜 실행은 시험을 끝내고 한 번 더 띄운다."""
        p = self.dummy(TEST_CMD)
        self.put("ctl/pgrep_seq", "-\n%d\n" % p.pid)                       # 처음 볼 때는 아직 없었다 → 끝난 값 4 뒤에 보니 시험 실행이 있다
        r = self.run_sh("20261228 083500", "+3 4\n154005 0\n")
        self.assertIn("시험 실행이 연결을 쥐고 있어 끝내고 진짜 실행을 띄운다(pid %d" % p.pid, r["log"])
        self.assertFalse(self.alive(p))
        self.assertEqual(len(self.lives(r)), 2)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
        self.assertEqual(r["notify"], "")

    def test_lock_held_by_another_real_run_ends_quietly(self):
        p = self.dummy(REAL_CMD)
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % p.pid)                  # 처음에는 없었다 · 시험 실행도 아니다 · 자물쇠를 쥔 진짜 실행이 돌고 있다
        r = self.run_sh("20261228 083500", "+3 4\n")
        self.assertIn("이미 도는 그림자 매매가 있어 이 실행은 그만둔다", r["log"])
        self.assertNotRegex(r["log"], r"(?m)^== \d\d:\d\d:\d\d 끝")
        self.assertEqual((len(self.lives(r)), r["notify"]), (1, ""))
        self.assertTrue(self.alive(p))

    def test_lock_whose_holder_is_gone_is_tried_once_more(self):
        """끝난 값 4인데 도는 그림자 매매가 하나도 없다(자물쇠를 쥐었던 시험 실행이 그새 끝났다): 그만두면 그날은 아무것도 돌지 않는다."""
        r = self.run_sh("20261228 083500", "+3 4\n154005 0\n")
        self.assertIn("자물쇠를 쥐었던 그림자 매매가 그새 끝남 — 한 번 더 띄운다", r["log"])
        self.assertEqual(len(self.lives(r)), 2)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
        r = self.run_sh("20261229 083500", "+3 4\n+3 4\n+3 4\n")           # 그래도 4면 한 번만: 되풀이해 붙지 않는다
        self.assertEqual(len(self.lives(r)), 2)
        self.assertIn("자물쇠는 잡혀 있는데 진짜 그림자 매매가 보이지 않음", r["log"])   # 말없이 그만두지 않는다(검토 5 c5. tests/test_rev5.py)

    def test_test_run_never_kills_for_the_lock(self):
        p = self.dummy(TEST_CMD)
        self.put("ctl/pgrep_seq", "-\n%d\n" % p.pid)
        r = self.run_sh("20261228 100000", "+3 4\n", SHADOW_UNTIL="100500")
        self.assertIn("이미 도는 그림자 매매가 있어 이 실행은 그만둔다", r["tlog"])
        self.assertTrue(self.alive(p))

    # ---- b4
    def test_death_between_the_close_and_the_end_is_logged_and_told(self):
        r = self.run_sh("20261228 083500", "153100 1\n")
        self.assertRegex(r["log"], r"(?m)^!! 15:31:00 그림자 매매가 장 끝 무렵에 죽음\(끝난 값 1\)")
        self.assertRegex(r["log"], r"(?m)^== 15:31:00 끝\(장 끝 무렵에 죽음\)\. ")
        self.assertIn("[warn]", r["notify"])
        self.assertIn("[died-late]", r["notify"])
        self.assertEqual(len(self.lives(r)), 1)                             # 다시 띄우지는 않는다
        with tempfile.TemporaryDirectory() as root:
            sh = os.path.join(root, "collect", "data", "shadow")
            os.makedirs(sh)
            with open(os.path.join(sh, "run_20261228.txt"), "w", encoding="utf-8") as f:
                f.write(r["log"])
            day0 = time.mktime(time.strptime("20261228", "%Y%m%d"))
            s = H.status(root, "20261228", day0 + S("153200"), S("153200"), [], 0, False)
            self.assertEqual(s["state"], "done")
            self.assertIn("장 끝 무렵에 프로그램이 죽음", s["msg"])

    def test_normal_end_has_no_death_mark(self):
        r = self.run_sh("20261228 083500", "154005 0\n")
        self.assertRegex(r["log"], r"(?m)^== 15:40:05 끝\. 장 뒤")
        self.assertNotIn("죽음", r["log"])
        self.assertEqual(r["notify"], "")

    # ---- 고치지 않은 길도 같은 가짜 도구로 한 번씩(다시 띄우는 고리를 고쳤으므로)
    def test_day_rollover_relaunches_for_the_new_day(self):
        """잠들었다 다음 날 08:40에 깨서 끝난 값 0으로 끝남: 새 날의 실행으로 다시 띄운다(연달아 죽은 횟수 · 겹침 표시를 넘기지 않는다)."""
        r = self.run_sh("20261228 083500", "20261229_084000 0\n154005 0\n")
        self.assertEqual(r["rc"], 0, r["err"])
        self.assertRegex(r["log"], r"(?m)^== 08:40:00 끝\. ")
        new = self.get("repo/collect/data/shadow/run_20261229.txt").splitlines()
        self.assertEqual(new[0], "08:40:00 날이 바뀌어(20261228 → 20261229) 새 날로 다시 띄운다")
        self.assertRegex(new[1], r"^== 08:40:00 띄움\(pid \d+\)$")
        self.assertRegex(new[-1], r"^== 15:40:05 끝\. ")
        self.assertEqual(len(self.lives(r)), 2)
        self.assertEqual(r["notify"], "")

    def test_end_before_the_close_on_listed_and_unlisted_days(self):
        r = self.run_sh("20261225 083500", "103000 0\n")
        self.assertRegex(r["log"], r"(?m)^== 10:30:00 휴장일 표에 있는 날\(.+\) — 프로그램이 스스로 끝냄$")
        self.assertEqual(r["notify"], "")
        r = self.run_sh("20261228 083500", "103000 0\n")
        self.assertRegex(r["log"], r"(?m)^!! 10:30:00 휴장일 표에 없는 날인데 장중에 끝남: ")
        self.assertIn("[crit]", r["notify"])
        self.assertIn("[closed]", r["notify"])
        self.assertEqual(len(self.lives(r)), 1)                             # 다시 띄우지는 않는다

    def test_mock_server_registration_waits_and_tells_once(self):
        """끝난 값 3(키움 등록이 모의 서버): 죽은 것으로 세지 않고 1분마다 다시 본다. 알림은 한 번."""
        r = self.run_sh("20261228 083500", "+5 3\n+5 3\n154005 0\n")
        self.assertEqual(len(self.lives(r)), 3)
        self.assertEqual(r["notify"].count("[server]"), 1)
        self.assertEqual([x for x in r["calls"] if x.startswith("sleep 60")], ["sleep 60", "sleep 60"])
        self.assertNotIn("장중에 죽음", r["log"])
        self.assertRegex(r["log"], r"(?m)^== 15:40:05 끝\. ")
        self.assertFalse(os.path.exists(os.path.join(self.w, "repo/collect/data/shadow/restart_20261228")))

    def test_test_run_writes_its_own_log_and_never_restarts(self):
        r = self.run_sh("20261226 100000", "+30 1\n", SHADOW_UNTIL="100500")    # 토요일에도 시험은 돈다
        self.assertEqual(r["log"], "")                                       # 그날의 진짜 기록(run_<날>.txt)은 건드리지 않는다
        self.assertRegex(r["tlog"].splitlines()[0], r"^== 10:00:00 띄움\(pid \d+\)$")
        self.assertEqual(len(self.lives(r)), 1)
        self.assertTrue(self.lives(r)[0].endswith("live --test --until 100500"), self.lives(r))
        self.assertRegex(r["tlog"], r"(?m)^== 10:00:\d\d 끝\. ")
        self.assertEqual(r["notify"], "")                                    # 시험이 죽어도 알리지 않고 다시 띄우지도 않는다

    def test_not_started_outside_its_hours(self):
        for start, word in (("20261226 083500", "주말이라 돌리지 않음"), ("20261228 154100", "장이 끝난 뒤라 돌리지 않음"), ("20261228 033000", "08:00 전이라 돌리지 않음")):
            r = self.run_sh(start)
            self.assertIn(word, r["log"])
            self.assertNotIn("띄움", r["log"])
            self.assertEqual(self.lives(r), [])

    # ---- b5
    def test_start_line_comes_first(self):
        r = self.run_sh("20261228 083500", "154005 0\n")
        lines = r["log"].splitlines()
        self.assertRegex(lines[0], r"^== 08:35:00 띄움\(pid \d+\)$")

    # ---- b7
    def test_manual_relaunch_after_a_bad_morning_restarts_again(self):
        """아침에 여섯 번 죽어 그만둔 날: 고치고 10:00에 손으로 띄웠는데 13:00에 한 번 죽으면, 고치기 전에는 '7번째 — 여섯 번째라 다시 띄우지 않는다'였다."""
        os.makedirs(os.path.join(self.w, "repo", "collect", "data", "shadow"))
        self.put("repo/collect/data/shadow/restart_20261228", "6\n")
        r = self.run_sh("20261228 100000", "130000 1\n154005 0\n")
        self.assertIn("그림자 매매가 장중에 죽음(끝난 값 1) — 연달아 1번째(오늘 7번째)", r["log"])
        self.assertIn("그림자 매매 다시 시작(연달아 1번째)", r["log"])
        self.assertEqual(len(self.lives(r)), 2)
        self.assertIn("10초 뒤 다시 띄운다", r["notify"])
        self.assertNotIn("died-final", r["notify"])

    def test_six_quick_deaths_in_a_row_stop_with_growing_waits(self):
        r = self.run_sh("20261228 100000", "+3 1\n" * 6)
        self.assertEqual(len(self.lives(r)), 6)
        self.assertEqual([x for x in r["calls"] if x.startswith("sleep") and x != "sleep 2"], ["sleep %d" % n for n in (10, 20, 40, 60, 60)])
        self.assertIn("연달아 6번째(오늘 6번째)", r["log"])
        self.assertIn("연달아 6번째라 다시 띄우지 않는다", r["notify"])
        self.assertEqual(r["notify"].count("[died-final]"), 1)
        self.assertEqual(r["notify"].count("[died]"), 5)

    def test_deaths_far_apart_never_stop_the_restarts(self):
        r = self.run_sh("20261228 090000", "+2000 1\n" * 7 + "154005 0\n")
        self.assertEqual(len(self.lives(r)), 8)
        self.assertEqual(r["log"].count("연달아 1번째"), 14)                # 죽음 줄 · 다시 시작 줄이 일곱 번씩
        self.assertIn("연달아 1번째(오늘 7번째)", r["log"])
        self.assertNotIn("died-final", r["notify"])
        self.assertRegex(r["log"], r"(?m)^== 15:40:05 끝\. ")


# ---------------------------------------------------------------- b1 · b5 · b6: 생존 확인 · 장 전 점검
class Fake2(TP.Fake):
    def launching(self):
        return self.v.get("launching")


class Checks(TP.Base):
    late_files = TP.Network.late_files
    conn = TP.Network.conn
    late = TP.Late.late

    def test_test_runs_are_not_counted(self):
        self.assertEqual(PF.shadow_pid("4242 /x/bin/python -m live.shadow live"), 4242)
        self.assertEqual(PF.shadow_pid("4242 /x/bin/python3.13 -W ignore -m live.shadow live --until 154000"), 4242)
        for line in ("4243 /x/bin/python -m live.shadow live --test --until 091000", "4244 python -m live.shadow live --until 091000 --test",
                     "4245 uvx --from kwcli python -m live.shadow live", "4246 vim live/shadow.py"):
            self.assertIsNone(PF.shadow_pid(line), line)

        class R:
            stdout = "4243 /x/bin/python -m live.shadow live --test --until 091000\n4242 /x/bin/python -m live.shadow live\n"

        def run(cmd, **kw):
            return R() if cmd[0] == "pgrep" else types.SimpleNamespace(stdout="Wed Dec 23 08:35:20 2026\n")
        self.assertEqual(H.procs(run), [(4242, "20261223")])

    def test_relaunch_after_an_early_end_reads_as_launching(self):
        """일찍 끝난 날에 손으로 다시 띄운 직후: 옛 '끝' 줄의 시각을 띄운 때로 읽어 '20분째 뜨지 않음'이라 했다. 스크립트가 뜨자마자 '띄움' 줄을 찍는다."""
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        self.w("collect/data/shadow/run_20261223.txt", "== 09:10:00 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n== 09:30:05 띄움(pid 812)\n")
        s = H.status(self.root, "20261223", day0 + S("093010"), S("093010"), [], 2, True)
        self.assertEqual(s["state"], "wait")
        self.assertIn("띄우는 중", s["msg"])
        s = H.status(self.root, "20261223", day0 + S("094000"), S("094000"), [], 2, True)     # 그 뒤로 10분째 프로그램이 없다
        self.assertEqual(s["state"], "down")
        self.assertIn("9분째", s["msg"])

    def test_preflight_knows_launching(self):
        """08:35:10, 스크립트가 준비 중: '떠 있지 않음 → 손으로 띄운다' · '판정 준비 파일이 없음'이 아니다. 울리지 않고(standing) 다음 1분에 다시 본다."""
        with mock.patch.object(TP, "Fake", Fake2):
            self.late_files(run="== 08:50:05 띄움(pid 812)\n", pkl=False, rec_age=None)
            rows, code, raw = self.late(now_s=S("085010"), pids=[], launching=True)
            self.assertEqual((self.st(rows, "프로그램"), self.st(rows, "판정 준비"), self.st(rows, "시세 받기")), (PF.WARN, PF.WARN, PF.WARN))
            self.assertTrue(all(rows[k].get("standing") for k in ("프로그램", "판정 준비", "시세 받기")))
            self.assertIn("띄우는 중", rows["프로그램"]["msg"])
            self.assertNotIn("손으로 띄운다", rows["프로그램"]["todo"])
            rows, code, raw = self.late(now_s=S("085700"), pids=[], launching=True)             # '띄움' 뒤 7분째 프로그램이 없다: 걸린 것이다
            self.assertEqual(self.st(rows, "프로그램"), PF.FAIL)
            rows, code, raw = self.late(now_s=S("085010"), pids=[], launching=False)            # 스크립트도 없다
            self.assertEqual((self.st(rows, "프로그램"), self.st(rows, "판정 준비")), (PF.FAIL, PF.FAIL))
            rows, code, raw = self.late(now_s=S("085010"), pids=[])                             # 모른다(None): 전처럼
            self.assertEqual(self.st(rows, "프로그램"), PF.FAIL)

    def test_watchdog_retries_the_late_check_while_launching(self):
        with open(os.path.join(ROOT, "live", "watch.sh"), encoding="utf-8") as f:
            sh = f.read()
        i = sh.index('python3 -m live.preflight --stage late --notify')
        self.assertIn('[ "$?" -eq 5 ] && mv -f "$DIR/preflight_${D}_late.txt" "$DIR/preflight_${D}_late_wait.txt"', sh[i:i + 600])
        with open(os.path.join(ROOT, "live", "preflight.py"), encoding="utf-8") as f:
            py = f.read()
        self.assertIn('if stage == "late" and getattr(pf, "launching_now", False):\n        return 5', py)


if __name__ == "__main__":
    unittest.main()
