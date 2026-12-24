"""두 번째 독립 검토(팀 8, 2026-12-24 낮)가 찾은 것의 되풀이 시험. 키움 · 네이버에 붙지 않는다. 주문 코드는 없다.
가상 장부(live/book.py)
  A1 잠들었다 다른 날 깬 프로세스의 시각(15:20 ~ 15:30)을 어제의 시계로 넣지 않는다 — 어제의 장부에 '제때 만든 종가 주문'이 생겨 어제 종가로 맞춰지지 않게
  A2 기록 쓰기 오류로 장부를 다시 읽어도 종가 단일가로 매긴 값은 그대로 둔다
  A3 밤 몫을 든 채 맞은 휴장일은 장부의 하루가 아니다
  A4 팔았어야 할 날을 넘겨 든 것은 주문이 남지 않아도 알린다
실행 프로그램(live/shadow.py · live/health.py · live/preflight.py)
  D1 자물쇠를 못 잡으면 끝난 값 4 · D2 손으로 다시 띄운 직후는 '띄우는 중' · D3 시험 실행은 기록 이름을 따로 쓴다 · D4 휴장일에 붙었다 끊기기를 되풀이하면 5분에 한 번
읽는 쪽(web/build.py)의 '또 산 날'은 tests/test_rev2_reader.py에 있다.
"""
import asyncio
import contextlib
import io
import json
import os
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
from tests.test_chaos import Day, tk, NIGHT, G, P, K
from tests.test_shadow_ops import fake_kiwoom

S = SH.sec
M = 10_000_000
D1, D2, D3, D4 = "20261215", "20261216", "20261217", "20261218"       # 화 · 수 · 목 · 금
PREV = {G: (4100.0, D1), P: (12100.0, D1)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "book.json")
        self.notes = []

    def book(self, day=D1, prev=None, night=None, closed=None, path=None):
        return BK.Book(path or self.path, day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: 1.0, night=night,
                       note=lambda kind, t, **kw: self.notes.append((kind, kw)), closed=closed)

    def alerts(self):
        return [kw["msg"] for kind, kw in self.notes if kind == "book_alert"]

    def night_lot(self, path=None, close=4100.0):
        """D1은 쉬는 날 · 밤에 산다 → 종가 단일가에 밤 몫을 산다. 15:19의 마지막 체결은 4,000원."""
        b = self.book(night=NIGHT, path=path)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.on_clock(S("151910"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), close)
        b.on_close(P, S("153012"), 12100.0)
        b.finish()
        return b


# ---------------------------------------------------------------- A2
class CloseMarkSurvivesAReload(Base):
    def test_adopt_keeps_what_the_closing_auction_marked(self):
        """일반 계좌의 종가(4,100원)를 적은 뒤 퇴직연금의 종가를 적다가 쓰기 오류 → 다시 읽은 장부가 '본 값'(15:19의 4,000원)으로 밤 몫을 되돌리면
        그날의 끝 돈과 다음 날 아침 돈(하루 손실 한도의 기준)이 (4,000 − 4,100) × 밤 몫만큼 틀린다."""
        b = self.book(night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.on_clock(S("151910"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100.0)
        self.assertEqual(b.s["acc"]["gen"]["legs"]["night"]["mark"], 4100.0)
        b2 = self.book(night=NIGHT)                                        # ShadowDay._bk가 하는 일: 파일에서 다시 읽고 앞 장부가 알던 것을 이어받는다
        b2.adopt(b)
        g = b2.s["acc"]["gen"]["legs"]["night"]
        self.assertEqual((g["mark"], g["mark_day"]), (4100.0, D1))         # 종가로 매긴 값 그대로(15:19의 4,000원이 아니다)
        b2.on_close(P, S("153012"), 12100.0)                               # 실패한 그 일을 다시 한다
        b2.finish()
        clean = self.night_lot(path=os.path.join(self.tmp.name, "clean.json"))       # 오류 없이 간 하루
        for k in ("gen", "pen"):
            self.assertEqual(b2.s["acc"][k]["eq"], clean.s["acc"][k]["eq"], k)
            self.assertEqual(b2.s["acc"][k]["legs"], clean.s["acc"][k]["legs"], k)
        b3 = self.book(D2, prev=PREV)                                      # 다음 날 아침 돈도 같다
        c3 = self.book(D2, prev=PREV, path=os.path.join(self.tmp.name, "clean.json"))
        self.assertEqual(b3.s["acc"]["gen"]["eq0"], c3.s["acc"]["gen"]["eq0"])

    def test_before_the_close_the_last_seen_price_is_still_restored(self):
        """종가 단일가 앞에서는 전처럼 본 값으로 되돌린다(파일의 값은 마지막으로 적은 때의 것이다)."""
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        b.on_tick(G, S("100000"), 3900, 3905, 3900)                        # 값이 내렸다(메모리에서만)
        b2 = self.book()
        self.assertNotEqual(b2.s["acc"]["gen"]["legs"]["day"]["mark"], 3900)
        b2.adopt(b)
        self.assertEqual(b2.s["acc"]["gen"]["legs"]["day"]["mark"], 3900)


# ---------------------------------------------------------------- A3
class HolidayIsNotADay(Base):
    def rows(self, b, k="gen"):
        return [x[0] for x in b.s["acc"][k]["eq"]]

    def test_holiday_holding_a_night_lot_is_not_a_day(self):
        """휴장일에는 Book.finish를 부르지 않는다(체결도 지수도 없다). 밤 몫이 있으면 그날의 시가 매도 주문은 생기는데, 그것만으로 하루를 세지 않는다."""
        for cal in (None, lambda d: d == D2):                              # 달력이 없어도(일봉으로) · 있어도
            with self.subTest(calendar=cal is not None):
                path = os.path.join(self.tmp.name, "h%d.json" % (cal is not None))
                self.night_lot(path=path)
                b = self.book(D2, prev=PREV, closed=cal, path=path)        # D2는 휴장일
                b.on_clock(S("085900"))
                self.assertEqual(b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]["how"], "open")
                b.on_clock(S("103000"))                                    # 10:30에 스스로 끝난다
                b3 = self.book(D3, prev=PREV, closed=cal, path=path)       # 일봉은 D1까지(D2에는 장이 없었다)
                self.assertEqual(self.rows(b3), [D1])
                b3.on_clock(S("085900"))
                b3.on_open(G, S("090005"), 4150.0)
                b3.finish()
                self.assertEqual(self.rows(b3), [D1, D3])
                self.assertEqual(b3.finish()["acc"]["gen"]["days"], 2)

    def test_holiday_that_ran_until_the_close_is_not_a_day_when_the_calendar_says_so(self):
        """휴장일인데 프로그램이 15:40까지 돈 날(하루 내내 붙지 못함): 15:20에 시가 매도가 종가 주문으로 바뀌고 15:39에 '체결을 받지 못함'이 된다.
        달력이 휴장일이라 하고 그날의 일봉도 없으면 하루로 세지 않는다. 달력이 없으면 전처럼 센다."""
        for cal, want in ((lambda d: d == D2, [D1]), (None, [D1, D2])):
            with self.subTest(calendar=cal is not None):
                path = os.path.join(self.tmp.name, "c%d.json" % (cal is not None))
                self.night_lot(path=path)
                b = self.book(D2, prev=PREV, closed=cal, path=path)
                for t in ("085900", "152000", "153900"):
                    b.on_clock(S(t))
                self.assertEqual(b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]["st"], "fail")
                self.assertEqual(self.rows(self.book(D3, prev=PREV, closed=cal, path=path)), want)

    def test_trading_day_with_only_an_unsold_open_sell_is_still_a_day(self):
        """장날인데 시가 매도만 만들고 죽었다: 그날의 일봉이 있거나, 일봉이 없어도 달력이 장날이면 하루로 센다."""
        for name, prev, cal in (("bar", {G: (4150.0, D2), P: (12150.0, D2)}, None), ("calendar", PREV, lambda d: False)):
            with self.subTest(by=name):
                path = os.path.join(self.tmp.name, name + ".json")
                self.night_lot(path=path)
                self.book(D2, prev=PREV, path=path).on_clock(S("085900"))  # 여기서 죽었다
                self.assertEqual(self.rows(self.book(D3, prev=prev, closed=cal, path=path)), [D1, D2])


# ---------------------------------------------------------------- A4
class HeldPastItsDay(Base):
    OVER = "팔았어야 할 날을 넘겨 들고 있음"

    def test_a_whole_trading_day_without_the_program(self):
        """밤 몫을 든 채 다음 장날(D2)에 프로그램이 통째로 돌지 않았다: 남은 주문이 없어도 D3 아침에 알린다(D2의 일봉이 있다)."""
        q = self.night_lot().s["acc"]["gen"]["legs"]["night"]["qty"]
        self.notes.clear()
        b = self.book(D3, prev={G: (4150.0, D2), P: (12150.0, D2)})
        msg = [m for m in self.alerts() if self.OVER in m]
        self.assertEqual(len(msg), 2)                                      # 두 계좌
        self.assertIn("밤 몫 %d주 · %s에 삼" % (q, D1), msg[0])
        b.on_clock(S("085900"))
        self.assertEqual(b.s["acc"]["gen"]["orders"][D3 + ":night:sell"]["how"], "open")     # 오늘 시가에 판다

    def test_died_right_after_making_the_open_sell_then_skipped_a_day(self):
        """D2 08:59에 시가 매도를 만들고 죽은 뒤 D3도 통째로 쉬었다(검토 3 A4 나): D4 아침에는 '어제'의 일봉이 D3 것이라 '끝내지 못한 주문' 알림이 조용했다."""
        self.night_lot()
        self.book(D2, prev=PREV).on_clock(S("085900"))
        self.notes.clear()
        self.book(D4, prev={G: (4150.0, D3), P: (12150.0, D3)})
        self.assertTrue(any(self.OVER in m for m in self.alerts()), self.alerts())

    def test_missing_daily_bar_is_seen_through_the_calendar(self):
        """D2 08:59에 죽고 D3 아침에 다시 떴는데 D2의 일봉을 못 받았다(검토 3 A4 다): 달력을 받았으면 D2가 장날이었음을 알고 알린다. 달력이 없으면 조용하다(휴장일과 가릴 수 없다)."""
        for cal, told in ((lambda d: False, True), (None, False)):
            with self.subTest(calendar=cal is not None):
                path = os.path.join(self.tmp.name, "m%d.json" % (cal is not None))
                self.night_lot(path=path)
                self.book(D2, prev=PREV, closed=cal, path=path).on_clock(S("085900"))
                self.notes.clear()
                self.book(D3, prev=PREV, closed=cal, path=path)
                self.assertEqual(any(self.OVER in m for m in self.alerts()), told, self.alerts())

    def test_day_lot_carried_overnight_is_told(self):
        """낮 몫을 든 채 15:20 앞에 잠들어 종가 주문을 만들지 못했다: 다음 날 아침에 알리고 시가에 판다."""
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        self.notes.clear()
        b2 = self.book(D2, prev=PREV)
        self.assertTrue(any(self.OVER in m and "낮 몫 %d주" % q in m for m in self.alerts()), self.alerts())
        b2.on_clock(S("085900"))
        self.assertEqual(b2.s["acc"]["gen"]["orders"][D2 + ":carry:sell"]["how"], "open")

    def test_ordinary_mornings_are_quiet(self):
        """밤 몫을 산 다음 장날 아침, 그리고 휴장일을 낀 다음 장날 아침에는 알리지 않는다."""
        cal = lambda d: d == D2                                            # noqa: E731
        self.night_lot()
        self.notes.clear()
        self.book(D2, prev=PREV, closed=lambda d: False)
        self.assertEqual(self.alerts(), [])
        path = os.path.join(self.tmp.name, "h.json")
        self.night_lot(path=path)
        self.book(D2, prev=PREV, closed=cal, path=path).on_clock(S("085900"))        # 휴장일
        self.notes.clear()
        self.book(D3, prev=PREV, closed=cal, path=path)
        self.assertEqual(self.alerts(), [])

    def test_not_told_twice_when_the_left_order_alert_already_said_it(self):
        self.night_lot()
        self.book(D2, prev=PREV).on_clock(S("085900"))                    # 장날에 시가 매도를 만들고 죽음
        self.notes.clear()
        self.book(D3, prev={G: (4150.0, D2), P: (12150.0, D2)})
        self.assertTrue(any("끝내지 못한 주문 1개(매도)" in m for m in self.alerts()))
        self.assertFalse(any(self.OVER in m for m in self.alerts()))

    def test_calendar_of_the_program(self):
        self.assertIs(SH.off_day("20261225"), True)                        # 성탄절(표)
        self.assertIs(SH.off_day("20261226"), True)                        # 토요일
        self.assertIs(SH.off_day("20261224"), False)
        self.assertIs(SH.off_day("20270208"), True)                        # 어림한 설 연휴
        self.assertIsNone(SH.off_day("20280104"))                          # 표가 끝난 뒤의 평일은 모른다
        self.assertIsNone(SH.off_day("엉뚱한 값"))


# ---------------------------------------------------------------- A1
class NewDayClockIsNotYesterdays(unittest.TestCase):
    """맥이 낮 몫을 든 채 잠들었다가 다음 날 15:25에 깬다. now_sec()은 시각뿐이라, 그대로 넣으면 어제의 장부가 '15:25에 종가 주문을 냈다'고 적고
    다음 프로세스가 그것을 어제의 일봉 종가로 맞춘다 — 실제로는 밤새 들고 다음 날까지 든 것이다."""

    def source(self, ws, day_of, sleep=None, n_max=60):
        got = []

        async def go(path):
            async for x in SH.live_source([G], [], "", path, S("154000"), [], (0, 0), "20261215"):
                got.append((x, day_of()))
                if len(got) >= n_max:
                    return
        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: ws, lambda *a, **kw: {}
        real = asyncio.sleep
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: S("152500")), mock.patch.object(SH, "today", day_of), mock.patch.object(SH, "REG_GAP", 0), \
                mock.patch.object(SH.asyncio, "sleep", sleep or (lambda s: real(0))):
            asyncio.run(go(os.path.join(t, "rec.jsonl")))
        return got

    def ws(self, recv):
        class WS:
            async def connect(self, api_url):
                pass

            async def send(self, pk):
                pass

            async def close(self):
                pass
        w = WS()
        w.recv = recv
        return w

    def after(self, got):
        """날이 바뀐 뒤에 나온 것 가운데 시계 · 체결."""
        return [x for x, d in got if d != "20261215" and (isinstance(x, SH.Tick) or x[0] in ("idle", "clock"))]

    def test_quiet_link_that_wakes_on_another_day_gives_no_clock(self):
        day, n = ["20261215"], [0]

        async def recv():
            n[0] += 1
            if n[0] >= 3:                                                  # 이 기다림 사이에 잠들었다 다음 날 깼다
                day[0] = "20261216"
            raise asyncio.TimeoutError
        got = self.source(self.ws(recv), lambda: day[0])
        self.assertEqual(sum(1 for x, d in got if x[0] == "idle"), 2)      # 날이 바뀌기 전의 것만
        self.assertEqual(self.after(got), [])
        self.assertEqual(got[-1][0][:2], ("event", "day_changed"))

    def test_message_that_arrives_after_the_day_changed_is_not_fed(self):
        day, n = ["20261215"], [0]
        tick = {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": {"20": "152501", "10": "4700", "15": "10", "27": "4705", "28": "4700", "290": "2", "16": "4690"}}]}

        async def recv():
            n[0] += 1
            if n[0] >= 2:
                day[0] = "20261216"
            return tick
        got = self.source(self.ws(recv), lambda: day[0])
        self.assertEqual(sum(1 for x, d in got if isinstance(x, SH.Tick)), 1)
        self.assertEqual(self.after(got), [])

    def test_waiting_to_reconnect_across_midnight_gives_no_clock(self):
        day, n, real = ["20261215"], [0], asyncio.sleep

        async def recv():
            raise ConnectionError("끊김")

        async def nap(s):
            n[0] += s >= 0.5                                               # 다시 붙기를 기다리는 1초 걸음만 센다(등록 사이의 쉼은 0초)
            if n[0] >= 4:                                                  # 그 사이에 잠들었다 다음 날 깼다
                day[0] = "20261216"
            await real(0)
        got = self.source(self.ws(recv), lambda: day[0], sleep=nap)
        self.assertGreater(sum(1 for x, d in got if x[0] == "clock"), 0)
        self.assertEqual(self.after(got), [])

    def test_finish_of_a_process_that_woke_on_another_day_leaves_the_book_alone(self):
        for moved in (False, True):
            with self.subTest(moved=moved), tempfile.TemporaryDirectory() as t:
                d = Day(self, path=os.path.join(t, "book.json"), day="20261215")
                d.buy()
                d.beat("090100", "140000", step=600)
                self.assertGreater(d.legs()["day"], 0)
                d.now = S("152500")                                        # 다음 날 15:25에 깼다
                d.d.moved = moved
                d.d.finish()
                o = d.d.book.s["acc"]["gen"]["orders"].get("20261215:day:sell")
                if moved:
                    self.assertIsNone(o)                                   # 어제의 장부에 오늘 시각의 종가 주문을 만들지 않는다
                else:
                    self.assertTrue(o["insess"])                           # 같은 날이면 전처럼: 끊긴 채 끝난 날의 15:20 일을 여기서라도 한다


# ---------------------------------------------------------------- 처음부터 끝까지(가짜 키움 · 가짜 시계)
class _Dec:
    latency, mode = 0, "fast"

    def __init__(self, *a, **k):
        self.ready, self.behind, self.D, self.fresh = {"ready": True, "night": None}, None, {}, {}

    def ok(self):
        return True

    def _start(self, day):
        pass

    def close(self):
        pass

    def gap_z(self, day, opens):
        return 0.0, {"a": 0.58, "g": 0.5}

    def prev_wrong(self, day, prev):
        return []

    def decide(self, day, opens, idx=None):
        return {"day": day, "go": False, "pup2": 0.4, "gz": 0.0, "a": 0.58, "g": 0.5, "reason": "시험", "source": "fast"}


LIVE_DAY = "20261216"                                              # 가짜 날(수요일 · 보통 장날). 시험을 돌리는 진짜 날짜(휴장일 · 10시에 여는 날 · 주말)에 매이지 않게 한다


def run_live(start, flow, until="154000", test=False, holiday=None, pre=None, stop_at=None, new_day_at=None, keep=None):
    """live/shadow.py의 live()를 가짜 키움(붙지 않는다) · 가짜 시계 · 가짜 날(LIVE_DAY)로 처음부터 끝까지 돌린다(두 번째 검토자의 틀을 줄인 것).
    flow(지금, 연결) → {"drop": 끊음, "tick": 우리 종목의 체결, "index": 지수}. 가짜 서버는 1초에 한 번 이 함수를 본다.
    new_day_at=(시각, 깬 시각): 그 시각에 잠들어 다음 날 그 시각에 깬다. keep(폴더): 끝난 뒤 폴더를 읽어 돌려줄 것."""
    clock = {"now": float(S(start)), "mono": 1000.0, "day": LIVE_DAY, "gen": 0}
    stat = {"tries": [], "ok": 0}
    day = clock["day"]

    def adv(dt):
        clock["now"] += dt
        clock["mono"] += dt
        if new_day_at and clock["day"] == day and clock["now"] >= S(new_day_at[0]):
            clock["day"], clock["now"] = "29991231", float(S(new_day_at[1]))      # 벽시계만 뛴다. 그 전의 연결은 죽는다
            clock["gen"] += 1
        if stop_at and clock["now"] >= S(stop_at):
            clock["now"] = float(S("154001"))

    def msg_tick(t):
        h = SH.hms(int(t)).replace(":", "")
        px = {G: 4700, K: 56000, P: 12000}
        return {"trnm": "REAL", "data": [{"type": "0B", "item": c, "values": {"20": h, "10": "+%d" % p, "11": "+15", "15": "10", "16": "+%d" % (p - 10), "27": "+%d" % (p + 5), "28": "+%d" % p, "290": "2"}}
                                         for c, p in px.items()]}

    def msg_index(t):
        h = SH.hms(int(t)).replace(":", "")
        return {"trnm": "REAL", "data": [{"type": "0J", "item": i, "values": {"20": h, "10": v, "11": "+1.00", "16": o}} for i, v, o in (("101", "+760.00", "+759.00"), ("001", "+5260.00", "+5255.00"))]}

    class WS:
        def __init__(self):
            self.gen, self.q, self.n = None, [], 0

        async def connect(self, api_url):
            stat["tries"].append(SH.hms(int(clock["now"])))
            adv(1.0)
            self.gen = clock["gen"]
            stat["ok"] += 1

        async def send(self, pk):
            pass

        async def recv(self):
            await real_sleep(0)
            if self.q:
                return self.q.pop(0)
            for _ in range(5):
                adv(1.0)
                if self.gen != clock["gen"]:
                    continue                                               # 잠든 사이에 죽은 연결: 아무것도 오지 않는다
                self.n += 1
                r = flow(clock["now"], self) or {}
                if r.get("drop"):
                    raise ConnectionError("서버가 끊음")
                out, t = [], int(clock["now"])
                if r.get("tick"):
                    out.append(msg_tick(t))
                if r.get("index") and t % 10 == 0:
                    out.append(msg_index(t))
                if out:
                    self.q.extend(out[1:])
                    return out[0]
            raise asyncio.TimeoutError

        async def close(self):
            pass
    k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
    k.get_ws_client = lambda mode=None: WS()
    k.describe_selection = lambda mode=None: types.SimpleNamespace(mode="real", profile="시험")
    pk.build_reg_packet = lambda items, ty, group_no, refresh: {"g": group_no}
    real_sleep = asyncio.sleep

    async def fast_sleep(s):
        if s <= 2.0:                                                       # 다시 붙기를 기다리는 1초 시계 · 등록 간격만 가짜 시계를 민다(판정 준비의 5초 · 20초는 밀지 않는다)
            adv(s)
        await real_sleep(0)

    class T:                                                               # live/shadow.py가 보는 time: monotonic · 날짜 · 요일을 가짜로(언제 돌려도 같게)
        def __getattr__(self, n):
            return getattr(time, n)

        def strftime(self, fmt, *a):
            return clock["day"] if fmt == "%Y%m%d" and not a else time.strftime(fmt, *a)

        def monotonic(self):
            return clock["mono"]

        def localtime(self, *a):
            t = time.localtime(*a)
            return time.struct_time(tuple(t[:6]) + (2,) + tuple(t[7:]))

        def sleep(self, s):
            pass
    a = types.SimpleNamespace(test=test, until=until, mode="", capital=M, no_watch=True)
    code, said = 0, io.StringIO()
    with tempfile.TemporaryDirectory() as out:
        for name, body in (pre or {}).items():
            with open(os.path.join(out, name.replace("<D>", day)), "w", encoding="utf-8") as f:
                f.write(body)
        with mock.patch.object(SH, "OUT", out), mock.patch.object(SH, "Decider", _Dec), mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: clock["now"]), mock.patch.object(SH, "today", lambda: clock["day"]), mock.patch.object(SH.asyncio, "sleep", fast_sleep), \
                mock.patch.object(SH, "time", T()), mock.patch.object(SH, "naver_index_open", lambda d, n: None), mock.patch.object(SH, "daily_of", lambda c: {}), \
                mock.patch.dict(PF.KRX_OFF, {day: holiday} if holiday else {}), mock.patch.dict(PF.LATE_OPEN, {}), contextlib.redirect_stdout(said):
            try:
                SH.live(a, [(G, 1.0), (P, 0.7)], [])
            except SystemExit as e:
                code = e.code
        names = sorted(os.listdir(out))
        s = {}
        with contextlib.suppress(OSError, ValueError), open(os.path.join(out, "summary_%s_%s.json" % (day, "test" if test else "live")), encoding="utf-8") as f:
            s = json.load(f)
        alerts = []
        for n in names:
            if n.startswith("shadow_"):
                with open(os.path.join(out, n), encoding="utf-8", errors="replace") as f:
                    for x in f:
                        if '"alert"' in x:
                            with contextlib.suppress(ValueError):          # 지우지 못한 반쪽 줄
                                alerts.append(json.loads(x).get("msg") or "")
        extra = keep(out) if keep else None
    return {"rc": code, "day": day, "end": SH.hms(int(clock["now"])), "tries": stat["tries"], "names": names, "summary": s, "alerts": alerts, "said": said.getvalue(), "extra": extra}


def market(now, ws):
    return {"tick": now >= S("090000"), "index": now >= S("090000")}


class WholeRuns(unittest.TestCase):
    def test_test_run_writes_under_its_own_names(self):
        """시험 실행(--test · SHADOW_UNTIL)은 그날의 실제 기록 · 원본 · 요약과 이름이 겹치지 않는다(검토 3 D3). 장부 · 심장 박동 · 자물쇠는 전부터 따로였다."""
        r = run_live("200000", lambda now, ws: {}, until="200100", test=True)
        d = r["day"]
        self.assertEqual(r["rc"], 0)
        self.assertIn("shadow_%s_test.jsonl" % d, r["names"])
        self.assertIn("test_record_%s.jsonl" % d, r["names"])
        self.assertIn("summary_%s_test.json" % d, r["names"])
        self.assertEqual([n for n in r["names"] if "_live" in n or n.startswith("live_record")], [])
        self.assertEqual(SH.earlier_logs(os.path.join("x", "shadow_%s_live.jsonl" % d)), [])

    def test_real_run_after_a_test_run_is_not_a_restarted_day(self):
        d = LIVE_DAY
        r = run_live("110000", market, stop_at="110200", pre={"shadow_<D>_test.jsonl": '{"kind": "start"}\n', "summary_<D>_test.json": "{}"})
        self.assertIn("shadow_%s_live.jsonl" % d, r["names"])
        self.assertNotIn("restarted", r["summary"])
        self.assertFalse(any("번째로 뜬 프로세스" in m for m in r["alerts"]), r["alerts"])
        self.assertGreater(r["summary"]["ticks"], 100)

    def test_process_started_after_half_past_ten_goes_on(self):
        """장중에 죽어 10:30 뒤에 다시 뜬 프로세스(팀 8 검토 F0): 붙자마자 '장이 열리지 않은 날'로 알고 끝나지 않는다. 앞의 기록이 있다는 것을 남긴다."""
        r = run_live("110000", market, stop_at="110500", pre={"shadow_<D>_live.jsonl": '{"kind": "start"}\n'})
        self.assertEqual(r["rc"], 0)
        self.assertEqual(r["summary"]["restarted"], 1)
        self.assertGreater(r["summary"]["ticks"], 500)
        self.assertFalse(any("장이 열리지 않은 날" in m for m in r["alerts"]), r["alerts"])
        self.assertTrue(any(n.startswith("shadow_%s_live_" % r["day"]) for n in r["names"]))

    def test_holiday_whose_server_drops_every_link_is_not_hammered(self):
        """휴장일 표의 날 + 서버가 붙여 주고 3초 뒤 끊는다(검토 3 D4): 고치기 전에는 15:40까지 500번 넘게 붙었다. 네 번째 실패부터 5분에 한 번."""
        def drops(now, ws):
            return {"drop": ws.n > 3}
        r = run_live("083500", drops, holiday="시험 휴장일")
        self.assertEqual(r["rc"], 0)
        self.assertLess(len(r["tries"]), 160)                              # 5분에 한 번(시가 · 장 끝 무렵에만 30초에 한 번: 검토 4 b3 뒤 87 → 131번)
        self.assertGreater(len(r["tries"]), 60)                            # 끝내지는 않는다: 표가 틀려 장이 열리면 받는다
        self.assertGreaterEqual(r["end"], "15:40:00")

    def test_holiday_table_wrong_market_open_is_still_recorded(self):
        r = run_live("083500", market, holiday="시험 휴장일", stop_at="091000")
        self.assertGreater(r["summary"]["ticks"], 500)
        self.assertLessEqual(len(r["tries"]), 6)                           # 9시 전의 조용한 25분은 5분 듣고 끊은 뒤 곧 다시 붙는다(가짜 서버는 장 전에 아무것도 주지 않는다). 체결이 온 뒤로는 다시 붙지 않는다
        self.assertLess(r["tries"][-1], "09:00:00")                        # 9시의 시가를 놓치지 않는다: 조용해서 우리가 끊은 연결에는 5분 기다림을 넣지 않는다

    def test_process_that_woke_on_another_day_does_not_touch_yesterdays_book(self):
        """낮 몫을 든 채 14:01에 잠들어 다음 날 15:25에 깬다(검토 3 A1): 어제의 장부에 종가 주문을 만들지 않고, 날이 바뀌었다고 남기고 끝난다."""
        d = LIVE_DAY
        with tempfile.TemporaryDirectory() as t:
            b = BK.Book(os.path.join(t, "b.json"), d, M, prev_close=lambda c: None, weight=lambda c: 1.0)
            b.on_tick(G, S("090010"), 4700, 4705, 4700)
            b.on_decision(True, "시험", S("090030"), S("090005"))
            b.on_tick(G, S("090031"), 4700, 4705, 4700)
            q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
            with open(os.path.join(t, "b.json"), encoding="utf-8") as f:
                state = f.read()

        def book(out):
            with open(os.path.join(out, "book_live.json"), encoding="utf-8") as f:
                return json.load(f)
        r = run_live("140000", market, pre={"book_live.json": state}, new_day_at=("140100", "152500"), keep=book)
        a = r["extra"]["acc"]["gen"]
        self.assertEqual(r["rc"], 0)
        self.assertEqual(a["legs"]["day"]["qty"], q)                       # 그대로 들고 있다(새 날의 프로그램이 판다)
        self.assertEqual([i for i in a["orders"] if i.endswith(":sell")], [])       # 15:25의 '제때 만든 종가 주문'이 없다
        self.assertTrue(any("날이 바뀐 뒤에 끝남" in m for m in r["alerts"]), r["alerts"])
        self.assertTrue("15:25:00" <= r["end"] < "15:26:00", r["end"])    # 깬 뒤 몇 초 안에 끝난다


# ---------------------------------------------------------------- D1 · D2 · 그 밖
class Small(unittest.TestCase):
    def test_reload_waits_only_in_the_live_program(self):
        """장부를 다시 읽기 전의 쉼은 실시간 프로그램에서만(live()가 0.2로 둔다): 받아 둔 틱을 다시 흘릴 때 · 시험에서는 쉬지 않는다."""
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = Day(self, path=path, day=D1)
            self.assertEqual(d.d.bk_wait, 0.0)
            d.d.book_make = lambda: BK.Book(path, D1, M, prev_close=lambda c: None, weight=lambda c: 1.0, note=lambda kind, t, **k: d.log.w(t, kind, **k))
            d.d.bk_wait, slept, real, n = 0.2, [], BK.Book.save, [0]

            def save(me):
                n[0] += 1
                if n[0] in (1, 2):
                    raise OSError(5, "Input/output error")
                real(me)
            with mock.patch.object(BK.Book, "save", save), mock.patch.object(SH.time, "sleep", slept.append):
                d.buy()
            self.assertEqual([round(x, 1) for x in slept], [0.2, 0.4])
            self.assertIsNotNone(d.d.book)

    def test_manual_relaunch_after_an_early_end_reads_as_starting(self):
        """일찍 끝난 날에 손으로 다시 띄운 직후(망 · 토큰 · 준비): 프로그램은 아직 없고 띄우는 스크립트는 떠 있다 → 또 띄우라고 하지 않는다(검토 3 D2)."""
        day = "20261223"
        with tempfile.TemporaryDirectory() as root:
            sh = os.path.join(root, "collect", "data", "shadow")
            os.makedirs(sh)
            with open(os.path.join(sh, "run_%s.txt" % day), "w", encoding="utf-8") as f:
                f.write("== 08:35:40 그림자 매매 시작(주문 없음, 시세만 받음)\n== 10:31:04 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n== 10:41:02 1초 판정 준비 1번째\n")
            now = S("104120")
            ts = time.mktime(time.strptime(day, "%Y%m%d")) + now
            s = H.status(root, day, ts, now, [], 2, True)
            self.assertEqual(s["state"], "wait")
            self.assertIn("띄우는 중", s["msg"])
            s = H.status(root, day, ts, now, [], 2, False)                 # 스크립트도 없으면 전처럼
            self.assertEqual(s["state"], "down")
            self.assertIn("다시 띄운다", s["todo"])

    def test_empty_holiday_argument_does_not_run_the_whole_check(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(PF.main(["--holiday", ""]), 1)
        self.assertEqual(out.getvalue(), "")

    def test_launcher_reads_four_as_already_running(self):
        """끝난 값 4(자물쇠를 다른 프로세스가 쥠)는 죽음으로 세지 않고, '장중에 끝남'으로 알리지도 않고, '끝' 줄도 남기지 않는다(검토 3 D1)."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "live", "run_shadow.sh"), encoding="utf-8") as f:
            sh = f.read()
        i, j, k = sh.index('if [ "$RC" -eq 4 ]; then'), sh.index('if [ "$RC" -eq 3 ]'), sh.index("그림자 매매가 장중에 죽음")
        self.assertLess(i, j)                                              # 다른 갈래(모의 서버 · 죽음)보다 먼저 본다
        self.assertLess(j, k)
        self.assertIn("DUP=1\n      break", sh[i:j])
        self.assertIn('[ -n "${DUP:-}" ] || echo "== $(date +%T) 끝', sh)
        t = sh.index('EXTRA="--test --until $SHADOW_UNTIL"')
        self.assertIn('LOG="$DIR/run_${D}_test.txt"', sh[t:t + 200])         # 시험 실행은 스크립트의 출력도 따로(D3): 그날의 run_<날>.txt 에 '끝' 줄을 남기지 않는다


if __name__ == "__main__":
    unittest.main()
