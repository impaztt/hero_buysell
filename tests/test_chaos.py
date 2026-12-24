"""고장 넣기 시험(팀 8 chaos, 2026-12-23)에서 찾은 것의 되풀이 시험. 키움 · 네이버에 붙지 않는다. 주문 코드는 없다.
어겨서는 안 되는 것: 든 것은 장 끝에 판다 · 한도에서 판다 · 다시 켜도 그날 할 일을 한다 · 정규장 밖 체결로 판정하지 않는다 · 이상한 메시지에 죽지 않는다.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from live import book as BK
from live import shadow as SH

S = SH.sec
G, P, K = "233740", "229200", "122630"
NIGHT = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **k):
        self.rows.append((t, kind, k))

    def msgs(self):
        return [r[2].get("msg") or "" for r in self.rows if r[1] in ("alert", "book_alert")]


class _Dec:
    latency, mode = 0, "fast"

    def __init__(self, go=True):
        self.go, self.ready = go, {"ready": True}

    def ok(self):
        return True

    def gap_z(self, day, opens):
        return 0.0, {"a": 0.58, "g": 0.5}

    def prev_wrong(self, day, prev):
        return []

    def decide(self, day, opens, idx=None):
        return {"day": day, "go": self.go, "pup2": 0.6, "gz": 0.0, "a": 0.58, "g": 0.5, "reason": "시험", "source": "fast"}


def tk(c, hhmmss, px, op=None, bid=None, sess="2"):
    return SH.Tick(c, S(hhmmss), float(px), 10, float(px) + SH.tick_size(px), float(px if bid is None else bid), sess, op, None)


class Day:
    def __init__(self, test, go=True, day="20261215", path=None, night=None, prev=None, start="085900", daily=None):
        self.log, self.now = _Log(), S(start)
        ps = [mock.patch.object(SH, "now_sec", lambda: self.now), mock.patch.object(SH, "naver_index_open", lambda d, n: None)]
        if daily:
            ps.append(mock.patch.object(SH, "daily_of", daily))
        for p in ps:
            p.start()
            test.addCleanup(p.stop)
        self.d = SH.ShadowDay(day, [(G, 1.0), (P, 0.7)], [], _Dec(go), SH.Guard({}), self.log, live=True)
        self.d.book = BK.Book(path, day, 10_000_000, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: 1.0, night=night,
                              note=lambda kind, t, **kw: self.log.w(t, kind, **kw), shift=(self.d.off, self.d.off_c))

    def at(self, hhmmss, *xs):
        self.now = S(hhmmss)
        for x in xs or [("idle", self.now)]:
            self.d.feed(x)

    def buy(self, g=4700.0, p=12000.0):
        self.at("090005", tk(K, "090005", 56000, 56000.0), tk(G, "090005", g, g), tk(P, "090005", p, p))
        self.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        self.at("090031", tk(G, "090031", g, g), tk(P, "090031", p, p), ("idle", S("090031")))

    def beat(self, frm, to, g=4700.0, step=30):
        for t in range(S(frm), S(to) + 1, step):
            h = SH.hms(t).replace(":", "")
            self.at(h, tk(K, h, 56000.0), tk(G, h, g), tk(P, h, 12000.0), ("idle", t))

    def legs(self, k="gen"):
        return {n: g["qty"] for n, g in self.d.book.s["acc"][k]["legs"].items()}


class SellsAlwaysFinish(unittest.TestCase):
    def test_limit_sell_left_at_1520_goes_to_the_close(self):
        """한도 −20%에 15:19:50에 닿고 다음 체결이 없이 15:20이 되어도 종가 단일가에 판다"""
        d = Day(self)
        d.buy()
        d.beat("090100", "151800")
        px, t = 4700.0, S("151830")
        for _ in range(9):                                             # 2.5%씩 아홉 번(값 튐 3%에 안 걸리게)
            px = float(round(px * 0.975))
            h = SH.hms(t).replace(":", "")
            d.at(h, tk(G, h, px), tk(K, h, 56000.0), ("idle", t))
            t += 10
        self.assertTrue(d.d.book.s["acc"]["gen"]["halted"])
        self.assertEqual(d.legs(), {"day": 2125})                     # 아직 못 팔았다
        d.at("152000")
        d.at("153010", tk(G, "153010", 3700.0, 4700.0), ("idle", S("153010")))
        self.assertEqual(d.legs(), {})

    def test_night_leg_with_program_started_after_1520_sells_at_the_close(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = Day(self, go=False, path=path, night=NIGHT)
            d.buy()
            d.beat("090100", "151900")
            d.at("151910", tk(G, "151910", 4700.0), tk(P, "151910", 12000.0), ("index", "kq", S("151910"), 745.0, 760.0), ("idle", S("151910")))
            d.at("152000")
            d.at("153010", tk(G, "153010", 4690.0, 4700.0), tk(P, "153010", 11990.0, 12000.0), ("idle", S("153010")))
            d.d.finish()
            self.assertEqual(d.legs(), {"night": 1063})
            d2 = Day(self, go=False, path=path, day="20261216", prev={G: 4690.0, P: 11990.0}, start="152100")
            d2.at("152100")
            d2.at("153010", tk(G, "153010", 4800.0, 4700.0), tk(P, "153010", 12100.0, 12000.0), ("idle", S("153010")))
            self.assertEqual((d2.legs(), d2.legs("pen")), ({}, {}))

    def test_dead_link_to_the_end_is_told(self):
        """15:10부터 끝까지 시계(idle)가 한 번도 안 와도 하루 끝에 '못 팔았다'가 남는다"""
        d = Day(self)
        d.buy()
        d.beat("090100", "151000")
        d.now = S("154000")
        d.d.finish()
        self.assertTrue(any("받지 못함" in m for m in d.log.msgs()))


class RestartKeepsTheDay(unittest.TestCase):
    def _crash_after(self, where, go_night=False):
        """장부의 save()가 where 줄에서 끝난 직후 죽고 같은 초에 다시 켠다 → 끝 상태"""
        class Crash(BaseException):
            pass
        real, hit = BK.Book.save, [False]

        def save(b):
            real(b)
            import sys
            if not hit[0] and sys._getframe(1).f_code.co_name == where:
                hit[0] = True
                raise Crash()
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = Day(self, path=path, night=NIGHT if go_night else None)
            ev = [("090005", [tk(K, "090005", 56000, 56000.0), tk(G, "090005", 4700, 4700.0), tk(P, "090005", 12000, 12000.0)]),
                  ("090030", [("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030"))]),
                  ("090031", [tk(G, "090031", 4700, 4700.0), tk(P, "090031", 12000, 12000.0), ("idle", S("090031"))])]
            ev += [(SH.hms(x).replace(":", ""), [tk(K, SH.hms(x).replace(":", ""), 56000.0, 56000.0), tk(G, SH.hms(x).replace(":", ""), 4700.0, 4700.0), tk(P, SH.hms(x).replace(":", ""), 12000.0, 12000.0), ("idle", x)])
                   for x in range(S("090100"), S("151901"), 30)]
            ev += [("151910", [tk(G, "151910", 4700.0, 4700.0), tk(P, "151910", 12000.0, 12000.0), ("index", "kq", S("151910"), 745.0, 760.0), ("idle", S("151910"))])]
            with mock.patch.object(BK.Book, "save", save):
                for h, xs in ev:
                    try:
                        d.at(h, *xs)
                    except Crash:
                        d = Day(self, path=path, night=NIGHT if go_night else None, start=h)
                        d.at(h, *xs)                                   # 판정 · 시계는 다시 켠 프로그램이 다시 만든다
            self.assertTrue(hit[0])
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
            return {k: ({n: g["qty"] for n, g in a["legs"].items()}, a.get("keep_q")) for k, a in s["acc"].items()}

    def test_dies_between_decision_and_order(self):
        self.assertEqual(self._crash_after("on_decision"), {"gen": ({"day": 2125}, None), "pen": ({"day": 583}, None)})

    def test_dies_between_night_judgement_and_orders(self):
        out = self._crash_after("_night", go_night=True)
        self.assertEqual((out["gen"][1], out["pen"][1]), (1062, 416))   # 밤 몫만큼은 팔지 않기로(keep_q) 적혔다

    def test_morning_outage_with_night_leg_buys_full_size(self):
        """밤 몫을 든 채 '산다'인 아침에 시가 단일가를 놓쳐도 낮 매수 크기는 밤 몫을 판 돈까지 본다"""
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = Day(self, go=False, path=path, night=NIGHT)
            d.buy()
            d.beat("090100", "151900")
            d.at("151910", tk(G, "151910", 4700.0), tk(P, "151910", 12000.0), ("index", "kq", S("151910"), 745.0, 760.0), ("idle", S("151910")))
            d.at("152000")
            d.at("153010", tk(G, "153010", 4700.0, 4700.0), tk(P, "153010", 12000.0, 12000.0), ("idle", S("153010")))
            d.d.finish()
            d2 = Day(self, path=path, day="20261216", prev={G: 4700.0, P: 12000.0})
            d2.at("085900")
            d2.at("090041", tk(K, "090041", 56050.0, 56000.0), tk(G, "090041", 4705.0, 4700.0), ("idle", S("090041")))
            d2.at("090050", ("index", "kq", S("090050"), 761.0, 760.0), ("index", "ks", S("090050"), 5262.0, 5260.0), ("idle", S("090050")))
            d2.at("090052", tk(P, "090052", 12005.0, 12000.0), ("idle", S("090052")))
            d2.at("090053", tk(G, "090053", 4705.0, 4700.0), tk(P, "090053", 12005.0, 12000.0), ("idle", S("090053")))
            self.assertGreater(d2.legs("pen").get("day", 0), 570)      # 고치기 전에는 167주


class OddInputs(unittest.TestCase):
    def test_off_hours_tick_does_not_turn_a_late_open_day_into_a_normal_day(self):
        daily = lambda c: {"202612%02d" % i: (4700.0, 4800.0, 4600.0, 4700.0) for i in range(17, 31)}     # noqa: E731
        d = Day(self, day="20270104", daily=daily)                    # 10시에 여는 날
        self.assertEqual(d.d.off, 3600)
        d.at("093005", tk(G, "093005", 4700.0, 4700.0, sess="1"), tk(K, "093006", 56000.0, 56000.0, sess="1"), ("idle", S("093005")))
        self.assertEqual((d.d.off, d.d.opens), (3600, {}))
        d.at("100005", tk(K, "100005", 56300.0, 56300.0), tk(G, "100005", 4750.0, 4750.0), tk(P, "100005", 12100.0, 12100.0), ("idle", S("100005")))
        d.at("100030", ("index", "kq", S("100030"), 762.0, 762.0), ("index", "ks", S("100030"), 5270.0, 5270.0), ("idle", S("100030")))
        d.at("100031", tk(G, "100031", 4750.0, 4750.0), tk(P, "100031", 12100.0, 12100.0), ("idle", S("100031")))
        self.assertTrue(d.legs().get("day"))

    def test_tick_stamped_in_the_future_is_not_the_close(self):
        d = Day(self)
        d.buy()
        d.beat("090100", "110000")
        d.at("110001", tk(G, "153000", 4600.0, 4700.0))
        self.assertEqual((d.legs(), d.d.closing), ({"day": 2125}, {}))

    def test_tick_stamped_in_the_past_does_not_make_a_gap(self):
        d = Day(self)
        d.buy()
        d.beat("090100", "110000")
        d.at("110001", tk(G, "105500", 4700.0))
        d.at("110030", tk(G, "110030", 4700.0), tk(K, "110030", 56000.0), ("idle", S("110030")))
        self.assertIsNone(d.d.book.nobuy)

    def test_odd_bid_does_not_trip_the_loss_limit(self):
        d = Day(self)
        d.buy()
        d.beat("090100", "100000")
        d.at("100001", tk(G, "100001", 4700.0, bid=3700.0), tk(G, "100002", 4700.0, bid=-4700.0))
        self.assertFalse(d.d.book.s["acc"]["gen"]["halted"])

    def test_zero_price_first_tick_does_not_set_prev_close(self):
        d = Day(self)
        d.at("090003", SH.Tick(G, S("090003"), 0.0, 0, None, None, "2", 0.0, 15.0))
        self.assertNotIn(G, d.d.prev)

    def test_parse_real_never_raises(self):
        good = {"20": "100000", "10": "+4700", "11": "+15", "15": "10", "16": "+4700"}
        for m in ({"trnm": "REAL", "data": [123]}, {"trnm": "REAL", "data": "abc"}, {"trnm": "REAL", "data": {"type": "0B"}}, {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": [1]}]},
                  {"trnm": "REAL", "data": [{"type": "0B", "item": [G], "values": good}]}, {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": dict(good, **{"15": "nan"})}]},
                  {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": dict(good, **{"15": "inf"})}]}, {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": dict(good, **{"20": "²²²²²²"})}]},
                  {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": dict(good, **{"10": "nan"})}]}, {"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": dict(good, **{"20": "999999"})}]}, [1], "PONG", None):
            out = SH.parse_real(m, {G})
            self.assertTrue(all(x.price == x.price and x.t < 86400 for x in out if isinstance(x, SH.Tick)), m)
        self.assertEqual(len(SH.parse_real({"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": good}]}, {G})), 1)

    def test_record_with_a_non_dict_line_is_read(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "rec.jsonl")
            line = json.dumps({"trnm": "REAL", "data": [{"type": "0B", "item": G, "values": {"20": "100000", "10": "+4700", "15": "10"}}]})
            with open(p, "w", encoding="utf-8") as f:
                f.write(line + "\n[]\n123\nnull\n" + line + "\n")
            self.assertEqual(len(list(SH.ticks_from_live(p, [G]))), 2)


class ClockWhileDisconnected(unittest.TestCase):
    """끊겨서 다시 붙기를 기다리는 동안 live_source가 내는 ("clock", 시각): 장부의 시계만 돌리고 판정은 하지 않는다(팀 8 chaos C3 · M6)."""

    def test_close_order_is_made_on_time_and_settled_next_morning(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = Day(self, path=path, night=NIGHT)
            d.buy()
            q = d.d.book.s["acc"]["gen"]["legs"]["day"]["qty"]
            d.beat("090100", "150930")
            for h in ("151000", "151900", "151946", "152000", "152500", "153000", "153905"):   # 15:10부터 연결이 죽어 있다: 시계만 온다
                d.at(h, ("clock", S(h)))
            o = d.d.book.s["acc"]["gen"]["orders"]["20261215:day:sell"]
            self.assertEqual((o["st"], o["how"], o["at"], o.get("insess")), ("fail", "close", S("152000"), True))   # 종가 주문은 제때(15:20) 만들어졌다
            self.assertIsNone(d.d.book.s["night"]["go"])                           # 밤 판정은 지수가 없어 '모름'(놓친 것이 아니라 판정하지 못한 것)
            self.assertIn("지수 값", d.d.book.s["night"]["why"])
            d.d.finish()
            d2 = Day(self, day="20261216", path=path, prev={G: (4750.0, "20261215"), P: (12100.0, "20261215")})
            a = d2.d.book.s["acc"]["gen"]
            self.assertEqual(a["legs"], {})
            self.assertEqual([(x["in"], x["out"], x["sell"], x["qty"]) for x in a["trades"]], [("20261215", "20261215", 4750.0, q)])

    def test_clock_alone_does_not_decide(self):
        d = Day(self)
        d.at("090005", tk(K, "090005", 56000, 56000.0), tk(G, "090005", 4700, 4700.0), tk(P, "090005", 12000, 12000.0))
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0))
        d.at("090040", ("clock", S("090040")))                                  # 끊긴 동안의 시계: 판정하지 않는다
        self.assertIsNone(d.d.decision)
        d.at("090050", ("idle", S("090050")))                                   # 다시 붙은 뒤의 첫 조용한 틈: 판정한다
        self.assertTrue(d.d.decision["go"])


class BookSurvivesOneWriteError(unittest.TestCase):
    """장부 안에서 기록 쓰기가 한 번 실패해도(디스크 등) 그날 끝까지 꺼지지 않는다: 파일에서 다시 읽어 이어 가고, 든 것은 장 끝에 판다(팀 8 chaos M8)."""

    def day(self, path, **kw):
        d = Day(self, path=path, **kw)
        d.d.book_make = lambda: BK.Book(path, "20261215", 10_000_000, prev_close=lambda c: None, weight=lambda c: 1.0, night=None,
                                        note=lambda kind, t, **k: d.log.w(t, kind, **k), shift=(d.d.off, d.d.off_c))
        return d

    def test_reloads_and_still_sells_at_the_close(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = self.day(path)
            d.buy()
            q = d.legs()["day"]
            d.beat("090100", "100000")
            real, n = BK.Book.save, [0]

            def once(me):
                n[0] += 1
                if n[0] == 1:
                    raise OSError(28, "No space left on device")
                real(me)
            with mock.patch.object(BK.Book, "save", once):
                d.at("152000")                                                   # 종가 주문을 적다가 실패 → 다시 읽는다
                self.assertIsNotNone(d.d.book)
                d.at("152001")                                                   # 다시 읽은 장부가 종가 주문을 만든다
            self.assertTrue(any("다시 읽어 이어 간다" in m for m in d.log.msgs()))
            self.assertEqual(d.d.book.s["acc"]["gen"]["orders"]["20261215:day:sell"]["st"], "new")
            d.at("153010", tk(G, "153010", 4750.0, 4700.0), tk(P, "153010", 12100.0, 12000.0), ("idle", S("153010")))
            self.assertEqual(d.legs(), {})
            a = d.d.book.s["acc"]["gen"]
            self.assertEqual([(x["qty"], x["sell"]) for x in a["trades"]], [(q, 4750.0)])   # 한 번만 팔았다

    def test_gives_up_after_three_and_never_on_a_wrong_sum(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "book.json")
            d = self.day(path)
            d.buy()

            def full(me):
                raise OSError(28, "No space left on device")
            with mock.patch.object(BK.Book, "save", full):
                for h in ("152000", "152001", "152002", "152003", "152004"):
                    d.at(h)
            self.assertIsNone(d.d.book)                                          # 네 번째 오류에서 끈다
            self.assertEqual(sum("다시 읽어 이어 간다" in m for m in d.log.msgs()), 3)
            self.assertTrue(any("오늘은 장부를 끈다" in m for m in d.log.msgs()))
            d2 = self.day(path)
            d2.buy()
            with mock.patch.object(BK.Book, "on_clock", side_effect=AssertionError("현금이 마이너스")):
                d2.at("152000")
            self.assertIsNone(d2.d.book)                                         # 셈이 틀렸다는 오류는 이어 가지 않는다
            self.assertFalse(any("다시 읽어" in m for m in d2.log.msgs()))


if __name__ == "__main__":
    unittest.main()
