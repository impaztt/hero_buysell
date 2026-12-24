"""가상 계좌 장부(live/book.py, 주문 없음)의 독립 검토(팀 8, 2026-12-24)가 찾은 다섯 가지의 되풀이 시험.
모두 죽거나 · 늦게 켜거나 · 기록 쓰기가 실패한 길이다. 키움 · 네이버에 붙지 않는다.
  1 종가 단일가 앞에 만든 주문은 15:39 전에 죽어도 다음 날 아침 일봉 종가로 맞춘다
  2 기록 쓰기가 실패해 장부를 다시 읽은 뒤에는 실패한 그 일을 다시 한다(시가 매도 · 낮 판정을 잃지 않는다)
  3 시계(소수 초)로 만든 매도가 같은 초의 체결을 건너뛰지 않는다
  4 하루를 끝내지 못한 날의 끝 돈 줄은 다음 날 아침에 채운다
  5 밤에 산다고 적은 뒤 15:20을 넘겨 다시 켜지면 남은 계좌는 사지 않고 알린다
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from live import book as BK
from tests.test_chaos import Day, tk, NIGHT, G, P, K
from live import shadow as SH

S = SH.sec
M = 10_000_000
D1, D2, D3 = "20261215", "20261216", "20261217"
PREV = {G: (4100.0, D1), P: (12100.0, D1)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "book.json")
        self.notes = []

    def book(self, day=D1, prev=None, night=None):
        return BK.Book(self.path, day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: 1.0, night=night,
                       note=lambda kind, t, **kw: self.notes.append((kind, kw)))

    def alerts(self):
        return [kw["msg"] for kind, kw in self.notes if kind == "book_alert"]

    def buy(self, b, gp=4000, pp=12000, at="090030"):
        b.on_tick(G, S("090010"), gp, gp + 5, gp)
        b.on_tick(P, S("090010"), pp, pp + 5, pp)
        b.on_decision(True, "시험", S(at), S("090005"))
        b.on_tick(G, S(at) + 1, gp, gp + 5, gp)
        b.on_tick(P, S(at) + 1, pp, pp + 5, pp)

    def night_lot(self):
        """D1은 쉬는 날 · 밤에 산다 → 종가 단일가 4,100원 · 12,100원에 밤 몫을 산다."""
        b = self.book(night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.on_clock(S("151910"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100.0)
        b.on_close(P, S("153010"), 12100.0)
        b.finish()
        return b.s["acc"]["gen"]["legs"]["night"]["qty"]


class SettleWithoutThe1539Mark(Base):
    def test_close_sell_left_new_is_settled_next_morning(self):
        """15:20에 종가 주문을 만들고 15:25에 죽어 다시 뜨지 않았다(15:39의 '받지 못함' 표시가 없다) → 그래도 어제의 일봉 종가로 맞춘다."""
        b = self.book()
        self.buy(b)
        q, cash0 = b.s["acc"]["gen"]["legs"]["day"]["qty"], b.s["acc"]["gen"]["cash"]
        b.on_clock(S("152000"))
        o = b.s["acc"]["gen"]["orders"][D1 + ":day:sell"]
        self.assertEqual((o["st"], o["how"], o.get("insess")), ("new", "close", True))     # 만들 때 적는다
        b2 = self.book(D2, prev=PREV)                                                       # finish도 15:39의 시계도 없이 다음 날
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["legs"], {})
        self.assertAlmostEqual(a["cash"], cash0 + q * 4100 * (1 - BK.FEE), places=6)
        t = a["trades"][-1]
        self.assertEqual((t["leg"], t["in"], t["out"], t["sell"], t["qty"]), ("day", D1, D1, 4100.0, q))
        self.assertTrue(any("일봉 종가 4100원으로 맞춤" in m for m in self.alerts()))
        self.assertEqual(a["eq"][-1][:2], [D1, round(a["cash"])])                           # 어제의 끝 돈 줄도 생긴다(검토 4)
        b2.on_clock(S("085500"))
        self.assertEqual(a["orders"], {})

    def test_night_buy_left_new_is_settled(self):
        b = self.book(night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.on_clock(S("151910"))
        o = b.s["acc"]["gen"]["orders"][D1 + ":night:buy"]
        self.assertEqual((o["st"], o["how"], o.get("insess")), ("new", "close", True))
        b2 = self.book(D2, prev=PREV)                                                       # 종가 단일가를 못 본 채 죽었다
        a = b2.s["acc"]["gen"]
        self.assertEqual((a["legs"]["night"]["qty"], a["legs"]["night"]["day"], a["legs"]["night"]["buy"]), (o["qty"], D1, 4100.0))
        b2.on_clock(S("085500"))
        self.assertEqual(list(a["orders"]), [D2 + ":night:sell"])                           # 오늘 시가에 판다

    def test_close_order_made_after_1530_is_not_settled_but_is_told(self):
        """15:10에 죽었다가 15:35에 다시 떠서 만든 종가 주문은 실제로도 나가지 못했다 → 맞추지 않는다. 말없이 지우지 않고 알린다."""
        b = self.book()
        self.buy(b)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        b.on_clock(S("153500"))
        o = b.s["acc"]["gen"]["orders"][D1 + ":day:sell"]
        self.assertEqual((o["st"], o["how"], o.get("insess")), ("new", "close", None))
        self.notes.clear()
        b2 = self.book(D2, prev=PREV)                                                       # 15:39 전에 또 죽었다
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["legs"]["day"]["qty"], q)
        self.assertTrue(any("끝내지 못한 주문 1개(매도)" in m and "맞추지 않는다" in m for m in self.alerts()))
        self.assertFalse(any("맞춤" in m for m in self.alerts()))
        b2.on_clock(S("085500"))
        self.assertEqual(a["orders"][D2 + ":carry:sell"]["how"], "open")

    def test_holiday_leaves_the_open_sell_quietly(self):
        """밤 몫을 든 채 맞은 휴장일: 시가 매도는 팔 수 없어 남는다. 다음 장날 아침에 '끝내지 못한 주문'이라고 알리지 않는다(그날의 일봉이 없다)."""
        q = self.night_lot()
        b = self.book(D2, prev=PREV)                                                        # D2는 휴장일: 붙어 있다가 10:30에 스스로 끝낸다
        b.on_clock(S("085900"))
        self.assertEqual(b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]["how"], "open")
        b.on_clock(S("103000"))
        b.finish()
        self.notes.clear()
        b3 = self.book(D3, prev=PREV)                                                       # 일봉은 여전히 D1까지다(D2에는 장이 없었다)
        self.assertEqual(self.alerts(), [])
        a = b3.s["acc"]["gen"]
        self.assertEqual(a["legs"]["night"]["qty"], q)
        b3.on_clock(S("085900"))
        self.assertEqual(a["orders"][D3 + ":night:sell"]["how"], "open")                    # 오늘 시가에 판다

    def test_open_sell_left_on_a_trading_day_is_told(self):
        """장이 열린 날(그날의 일봉이 있다)인데 시가 매도가 남았다 = 프로그램이 시가 전에 죽어 다시 뜨지 못했다 → 알린다."""
        self.night_lot()
        b = self.book(D2, prev=PREV)
        b.on_clock(S("085900"))                                                             # 여기서 죽었다
        self.notes.clear()
        self.book(D3, prev={G: (4150.0, D2), P: (12150.0, D2)})
        self.assertTrue(any("어제(%s) 끝내지 못한 주문 1개(매도)" % D2 in m for m in self.alerts()))

    def test_sell_turned_into_a_close_order_in_time_is_settled_and_late_is_not(self):
        for at, settled in (("152500", True), ("153500", False)):
            with self.subTest(at=at):
                self.setUp()
                q = self.night_lot()
                b = self.book(D2, prev=PREV, night=NIGHT)                                   # 10시에 처음 켰다: 밤 몫을 '바로' 팔려 하지만 체결이 오지 않는다
                b.on_clock(S("100000"))
                o = b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]
                self.assertEqual(o["how"], "now")
                b.on_clock(S(at))                                                           # 15:20 뒤의 첫 시계에서 종가 주문으로 돌린다
                self.assertEqual((o["how"], o.get("insess")), ("close", True if settled else None))
                b.on_clock(S("153905"))
                self.assertEqual((o["st"], o.get("insess")), ("fail", True if settled else None))
                b3 = self.book(D3, prev={G: (4200.0, D2), P: (12200.0, D2)})
                a = b3.s["acc"]["gen"]
                if settled:
                    self.assertEqual(a["legs"], {})
                    self.assertEqual((a["trades"][-1]["out"], a["trades"][-1]["sell"]), (D2, 4200.0))
                else:
                    self.assertEqual(a["legs"]["night"]["qty"], q)                          # 들고 넘어왔다 → 오늘 시가에 판다


class OrderTimeIsFloored(Base):
    def test_sell_made_by_a_fractional_clock_fills_before_the_buy_of_the_same_second(self):
        """늦게 켠 날: 09:03:10.7의 시계가 밤 몫의 매도를 만들고 같은 초에 판정이 난다. 매도의 때가 올림(09:03:11)이면
        09:03:10의 체결에서 매수가 먼저 셈돼 가진 현금만큼만(반쯤) 산다."""
        for frac in (0.2, 0.7):
            with self.subTest(frac=frac):
                self.setUp()
                self.night_lot()
                b = self.book(D2, prev=PREV)
                now = S("090310") + frac
                b.on_clock(now)
                self.assertEqual(b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]["at"], S("090310"))
                b.on_tick(G, S("090310"), 4100, 4105, 4100)                                 # 판정 앞의 체결(장부가 값을 안다). 매도가 여기서 셈된다
                b.on_tick(P, S("090310"), 12100, 12105, 12100)
                b.on_decision(True, "시험", S("090310"), S("090005"))
                b.on_tick(G, S("090310"), 4100, 4105, 4100)
                b.on_tick(P, S("090310"), 12100, 12105, 12100)
                for k in ("gen", "pen"):
                    a = b.s["acc"][k]
                    o = a["orders"][D2 + ":day:buy"]
                    self.assertEqual((o["st"], o["filled"]), ("done", o["qty"]), k)         # 다 샀다
                    self.assertNotIn("night", a["legs"])


class MissingDayRow(Base):
    def test_day_that_never_reached_finish_gets_its_row_next_morning(self):
        b = self.book()
        self.buy(b)
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100.0)
        b.on_close(P, S("153010"), 12100.0)
        e1 = b.s["acc"]["gen"]["cash"]                                                      # 다 팔았다. finish 전에 죽는다
        self.assertEqual(b.s["acc"]["gen"]["eq"], [])
        b2 = self.book(D2, prev=PREV)
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["eq"], [[D1, round(e1), round((e1 / M - 1) * 100, 3)]])
        b2.finish()
        self.assertEqual([x[0] for x in a["eq"]], [D1, D2])
        self.assertEqual(a["eq"][-1][2], 0.0)

    def test_holiday_without_decision_or_orders_is_not_a_day(self):
        b = self.book()                                                                     # 휴장일: 켜졌지만 판정도 주문도 없다. finish를 부르지 않는다
        b.on_clock(S("090000"))
        b2 = self.book(D2, prev=PREV)
        self.assertEqual(b2.s["acc"]["gen"]["eq"], [])
        b2.on_decision(False, "쉰다", S("090030"), S("090005"))                              # 쉬는 날(판정은 났다): finish 없이 죽어도 하루로 센다
        b3 = self.book(D3, prev={G: (4200.0, D2), P: (12200.0, D2)})
        self.assertEqual(b3.s["acc"]["gen"]["eq"], [[D2, M, 0.0]])

    def test_a_row_written_by_finish_is_not_doubled(self):
        b = self.book()
        self.buy(b)
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100.0)
        b.on_close(P, S("153010"), 12100.0)
        b.finish()
        b2 = self.book(D2, prev=PREV)
        self.assertEqual([x[0] for x in b2.s["acc"]["gen"]["eq"]], [D1])


class NightAfterRestart(Base):
    def test_back_after_1520_with_a_saved_go_tells_and_does_not_buy(self):
        b = self.book(night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        real, n = BK.Book.save, [0]

        def die_after_first(me):                                                            # 밤 판정을 적은 직후 죽는다(계좌별 주문을 만들기 전)
            real(me)
            n[0] += 1
            if n[0] == 1:
                raise KeyboardInterrupt
        with mock.patch.object(BK.Book, "save", die_after_first):
            with self.assertRaises(KeyboardInterrupt):
                b.on_clock(S("151910"))
        b2 = self.book(night=NIGHT)                                                         # 15:20:05에 다시 떴다
        self.assertTrue(b2.s["night"]["go"])
        b2.on_clock(S("152005"))
        a = b2.s["acc"]
        self.assertEqual((a["gen"]["buy_night"], a["pen"]["buy_night"]), (True, True))
        self.assertEqual(a["gen"]["orders"], {})
        self.assertEqual(sum("밤에 산다였지만 사지 않음(밤 판정 뒤 다시 켜져 15:20을 넘김)" in m for m in self.alerts()), 2)
        b2.on_clock(S("152006"))
        self.assertEqual(sum("밤에 산다였지만" in m for m in self.alerts()), 2)             # 한 번만 알린다

    def test_back_inside_the_minute_still_buys(self):
        b = self.book(night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.s["night"] = {"go": True, "why": "시험", "at": S("151910")}
        b.save()
        b2 = self.book(night=NIGHT)                                                         # 15:19:30에 다시 떴고 체결을 본다
        b2.on_tick(G, S("151930"), 4000, 4005, 4000)
        b2.on_tick(P, S("151930"), 12000, 12005, 12000)
        b2.on_clock(S("151931"))
        self.assertIn(D1 + ":night:buy", b2.s["acc"]["gen"]["orders"])
        self.assertFalse(any("밤에 산다였지만" in m for m in self.alerts()))


class OpenSellIsNeverLeft(Base):
    def test_open_sell_still_there_after_the_open_is_sold_at_once(self):
        """시가 처리(on_open)가 빠진 채 그 종목의 시가 뒤 체결을 봤다 → 시가 주문을 '바로'로 돌려 다음 체결에 판다."""
        q = self.night_lot()
        b = self.book(D2, prev=PREV)
        b.on_clock(S("085900"))
        o = b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]
        self.assertEqual(o["how"], "open")
        b.on_clock(S("090001"))
        self.assertEqual(o["how"], "open")                                                  # 아직 그 종목의 체결을 못 봤다: 시가 단일가를 기다린다
        b.on_tick(G, S("090008"), 4150, 4155, 4150)                                         # on_open 없이 체결만 왔다
        b.on_clock(S("090009"))
        self.assertEqual(o["how"], "now")
        self.assertTrue(any("시가에 팔지 못한 매도를 바로 판다" in m for m in self.alerts()))
        b.on_tick(G, S("090010"), 4150, 4155, 4145)
        self.assertEqual((o["st"], o["px"], o["filled"]), ("done", 4145, q))

    def test_normal_open_is_untouched(self):
        q = self.night_lot()
        b = self.book(D2, prev=PREV)
        b.on_clock(S("085900"))
        b.on_open(G, S("090008"), 4150.0, True)
        b.on_tick(G, S("090008"), 4150, 4155, 4150)
        b.on_clock(S("090009"))
        o = b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]
        self.assertEqual((o["st"], o["how"], o["px"], o["filled"]), ("done", "open", 4150.0, q))
        self.assertEqual(self.alerts(), [])

    def test_open_sell_left_until_1520_goes_to_the_close(self):
        self.night_lot()
        b = self.book(D2, prev=PREV)
        b.on_clock(S("085900"))
        b.on_clock(S("152001"))                                                             # 하루 내내 그 종목의 체결이 없었다
        o = b.s["acc"]["gen"]["orders"][D2 + ":night:sell"]
        self.assertEqual((o["how"], o.get("insess")), ("close", True))
        b.on_close(G, S("153010"), 4200.0)
        self.assertEqual((o["st"], o["px"]), ("done", 4200.0))


class ReloadDoesTheFailedCallAgain(unittest.TestCase):
    """기록 쓰기 실패 → 장부를 파일에서 다시 읽음. 다시 켠 것과 달리 이 프로세스는 시가 · 판정을 다시 부르지 않으므로 실패한 그 일을 다시 한다(검토 2)."""

    def day(self, path, day, **kw):
        d = Day(self, path=path, day=day, **kw)
        d.d.book_make = lambda: BK.Book(path, day, M, prev_close=lambda c: None, weight=lambda c: 1.0, night=None,
                                        note=lambda kind, t, **k: d.log.w(t, kind, **k), shift=(d.d.off, d.d.off_c))
        return d

    def fail_nth(self, n):
        real, c = BK.Book.save, [0]

        def save(me):
            c[0] += 1
            if c[0] == n:
                raise OSError(5, "Input/output error")
            real(me)
        return mock.patch.object(BK.Book, "save", save)

    def night_lot(self, path):
        b = BK.Book(path, D1, M, prev_close=lambda c: None, weight=lambda c: 1.0, night=NIGHT)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151905"), 740.0)
        b.on_clock(S("151910"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100.0)
        b.on_close(P, S("153010"), 12100.0)
        b.finish()
        return b.s["acc"]["gen"]["legs"]["night"]["qty"]

    def test_open_fill_write_error_still_sells_at_the_open(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            q = self.night_lot(path)
            d = self.day(path, D2, go=False, prev=PREV)
            d.at("085900")                                                                  # 시가 주문을 만든다
            self.assertEqual(d.d.book.s["acc"]["gen"]["orders"][D2 + ":night:sell"]["how"], "open")
            with self.fail_nth(1):                                                          # 시가 체결을 적다가 실패
                d.at("090005", tk(K, "090005", 56000, 56000.0), tk(G, "090005", 4700.0, 4700.0), tk(P, "090005", 12000.0, 12000.0))
            self.assertIsNotNone(d.d.book)
            self.assertEqual(sum("다시 읽어 이어 간다" in m for m in d.log.msgs()), 1)
            a = d.d.book.s["acc"]["gen"]
            self.assertEqual(a["legs"], {})
            o = a["orders"][D2 + ":night:sell"]
            self.assertEqual((o["st"], o["how"], o["px"], o["filled"]), ("done", "open", 4700.0, q))   # 시가에, 한 번만
            self.assertEqual(len([x for x in a["trades"] if x["out"] == D2]), 1)

    def test_decision_write_error_still_buys(self):
        for n in (1, 2):                                                                    # 판정을 적다가 / 첫 낮 매수 주문을 적다가
            with self.subTest(n=n), tempfile.TemporaryDirectory() as t:
                path = os.path.join(t, "book.json")
                d = self.day(path, D1)
                d.at("090005", tk(K, "090005", 56000, 56000.0), tk(G, "090005", 4700.0, 4700.0), tk(P, "090005", 12000.0, 12000.0))
                with self.fail_nth(n):
                    d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
                self.assertIsNotNone(d.d.book)
                self.assertTrue(d.d.book.s["decision"]["go"])
                d.at("090031", tk(G, "090031", 4700.0, 4700.0), tk(P, "090031", 12000.0, 12000.0), ("idle", S("090031")))
                for k in ("gen", "pen"):
                    o = d.d.book.s["acc"][k]["orders"][D1 + ":day:buy"]
                    self.assertEqual((o["st"], o["filled"]), ("done", o["qty"]), k)
                self.assertEqual(sum("다시 읽어 이어 간다" in m for m in d.log.msgs()), 1)

    def test_what_is_not_in_the_file_is_carried_over(self):
        """다시 읽어도 본 값 · 걸린 멈춤 · 이미 한 알림은 잃지 않는다."""
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = self.day(path, D1)
            d.buy()
            d.d.book.stop_buys("시험 멈춤", S("100000"))
            d.d.book.stop_buys("멈춤 파일(STOP)")
            d.d.book.tell("x", None, "한 번만")
            last, idx = dict(d.d.book.last), dict(d.d.book.idx)
            with self.fail_nth(1):
                d.at("152000")                                                              # 종가 주문을 적다가 실패 → 다시 읽고 그 일을 다시 한다
            b = d.d.book
            self.assertEqual((b.last, b.idx, b.nobuy, b.pause), (last, idx, "멈춤 파일(STOP)", (S("100000"), "시험 멈춤")))
            self.assertIn("x", b.told)
            self.assertEqual(b.s["acc"]["gen"]["orders"][D1 + ":day:sell"]["st"], "new")    # 같은 시계에서 종가 주문이 만들어졌다

    def test_marks_follow_the_last_seen_price_after_a_reload(self):
        """가진 것의 평가 값은 체결마다 메모리에서만 바뀐다(파일의 값은 마지막으로 적은 때의 것). 다시 읽은 뒤 본 값으로 되돌리지 않으면
        밤 몫의 크기와 하루 손실 한도가 옛 값으로 셈된다(쓰기 오류 한 번에 밤 몫이 9주 달라졌다)."""
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = self.day(path, D1)
            d.buy()                                                                         # 4,705원에 샀다(파일의 평가 값은 이때의 것)
            d.beat("090100", "100000", g=4600.0)                                            # 값이 내렸다(메모리에서만)
            self.assertEqual(d.d.book.s["acc"]["gen"]["legs"]["day"]["mark"], 4600.0)
            with open(path, encoding="utf-8") as f:
                self.assertNotEqual(json.load(f)["acc"]["gen"]["legs"]["day"]["mark"], 4600.0)
            eq = d.d.book._eq(d.d.book.s["acc"]["gen"])
            with self.fail_nth(1):
                d.at("152000")
            b = d.d.book
            self.assertEqual(b.s["acc"]["gen"]["legs"]["day"]["mark"], 4600.0)
            self.assertEqual(b._eq(b.s["acc"]["gen"]), eq)


if __name__ == "__main__":
    unittest.main()
