"""모의 주문기(live/mock.py). 가짜 서버로만 돈다(키움에 붙지 않는다). 가상 장부는 진짜 live/book.py를 굴린다."""
import contextlib
import io
import json
import os
import tempfile
import unittest

from live import book as BK
from live import mock as MK

G, P = "233740", "229200"
M = 10_000_000
DAY = "20261228"
ACCT = "8101234511"                                                    # 가짜 계좌번호: 기록 어디에도 남으면 안 된다


def S(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


class APIError(Exception):
    """SDK의 APIError 흉내(서버가 거절했다고 답함)."""


class ModeMismatchError(APIError):
    pass


class RateLimitError(APIError):
    pass


class Auth:
    def __init__(self, mode="demo"):
        self.mode = mode


class Cont:
    def __init__(self, key=None):
        self.has_next, self.next_key, self.cont_yn = bool(key), key, "Y" if key else "N"


class Resp:
    def __init__(self, body, key=None):
        self.body, self.continuation = body, Cont(key)


class Client:
    """SDK KiwoomClient 흉내: 받은 요청을 적고 정해 둔 답을 준다. answers의 값이 목록이면 부를 때마다 하나씩 꺼낸다(오류면 던진다)."""

    def __init__(self, mode="demo"):
        self.auth, self.sent, self.answers, self.fail, self.heads = Auth(mode), [], {}, None, []

    def request(self, api_id=None, path=None, body=None, extra_headers=None):
        self.sent.append((api_id, path, body))
        self.heads.append(extra_headers)
        if self.fail:
            raise self.fail
        ans = self.answers.get(api_id, {"ord_no": "0000%03d" % len(self.sent)})
        if isinstance(ans, list):
            ans = ans.pop(0)
        if isinstance(ans, Exception):
            raise ans
        return ans if isinstance(ans, Resp) else Resp(ans)


def broker(client=None, url=MK.MOCK_URL):
    waits = []
    b = MK.Broker(client or Client(), base=lambda: url, sleep=waits.append, clock=lambda: 100.0)
    b.waits = waits
    return b


class Fake:
    """Mirror가 쓰는 Broker 흉내: 주문을 받아 두고, 시험이 체결을 넣는다. 진짜 서버처럼 든 것보다 많은 매도는 거절한다."""

    def __init__(self):
        self.orders, self.calls, self.hold, self.ask, self.cur = {}, [], {}, {G: 4005, P: 12005}, {G: 4000, P: 12000}
        self.fail_send, self.fail_hold, self.fail_fills, self.n = None, None, None, 0
        self.ghost = False                                                 # True: 주문은 들어가는데 답이 오지 않는다(시간 초과)
        self.no_number = False                                             # True: 주문은 들어가는데 답에 주문번호가 없다
        self.hide = set()                                                  # 조회에 보이지 않는 주문번호
        self.zero_left = False                                             # True: 거둔 주문의 미체결수량을 0으로 준다

    def _new(self, side, code, qty, price):
        if self.fail_send:
            raise self.fail_send
        if side == "sell":
            out = sum(o["qty"] - o["filled"] for o in self.orders.values() if o["code"] == code and o["side"] == "sell" and o["live"])
            if qty > self.hold.get(code, 0) - out:
                raise APIError("매도가능수량이 부족합니다")
        self.n += 1
        no = "%07d" % self.n
        self.orders[no] = {"side": side, "code": code, "qty": qty, "price": price, "filled": 0, "px": 0, "live": True}
        self.calls.append((side, code, qty, price))
        if self.ghost:
            raise TimeoutError("답이 오지 않음")
        return None if self.no_number else no

    def buy(self, code, qty, price):
        return self._new("buy", code, qty, price)

    def sell(self, code, qty, price=None):
        return self._new("sell", code, qty, price)

    def cancel(self, code, no):
        self.calls.append(("cancel", code, no))
        self.orders[no]["live"] = False
        return "9" + no[1:]

    def fill(self, no, qty=None, px=None):
        o = self.orders[no]
        q = o["qty"] - o["filled"] if qty is None else qty
        o["px"] = px or o["price"] or self.cur[o["code"]]
        o["filled"] += q
        if o["filled"] >= o["qty"]:
            o["live"] = False
        self.hold[o["code"]] = self.hold.get(o["code"], 0) + (q if o["side"] == "buy" else -q)

    def _row(self, no, o):
        left = 0 if (self.zero_left and not o["live"]) else o["qty"] - o["filled"]
        return {"acnt_no": ACCT, "ord_no": no, "stk_cd": o["code"], "io_tp_nm": "+매수" if o["side"] == "buy" else "-매도", "ord_qty": "%d" % o["qty"],
                "cntr_pric": "+%d" % o["px"], "cntr_qty": "%d" % o["filled"], "oso_qty": "%d" % left}

    def fills(self, code):
        if self.fail_fills:
            raise self.fail_fills
        return MK.scrub([self._row(n, o) for n, o in self.orders.items() if o["code"] == code and o["filled"] and n not in self.hide])

    def open_orders(self, code):
        return MK.scrub([self._row(n, o) for n, o in self.orders.items() if o["code"] == code and o["live"] and o["filled"] < o["qty"] and n not in self.hide])

    def quote(self, code):
        return self.ask[code], self.ask[code] - 5

    def info(self, code):
        return {"cur": self.cur[code], "up": None, "low": None, "base": None}

    def holdings(self):
        if self.fail_hold:
            raise self.fail_hold
        return dict(self.hold)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = self.tmp.name
        self.told = []
        self.f = Fake()

    def book(self, w=1.0, night=None, prev=None, day=DAY):
        return BK.Book(os.path.join(self.out, "book_live.json"), day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: w,
                       night=night or {"kq5": 2.0, "kq_prev": 760.0, "vix": 15.0})

    def mirror(self, acc=("gen", "pen"), day=DAY, now=S("084000")):
        m = MK.Mirror(self.f, day, out=self.out, accounts=acc, notify=lambda lv, title, msg, key=None: self.told.append((lv, msg)))
        m.sync(now)
        return m

    def go(self, b, t0="090010", gp=4000, pp=12000):
        """두 종목의 첫 체결 → 판정 '산다' → 다음 체결에 장부가 매도호가로 산다."""
        b.on_tick(G, S(t0), gp, gp + 5, gp)
        b.on_tick(P, S(t0), pp, pp + 5, pp)
        b.on_decision(True, "시험", S(t0) + 20, S("090005"))
        b.on_tick(G, S(t0) + 21, gp, gp + 5, gp)
        b.on_tick(P, S(t0) + 21, pp, pp + 5, pp)

    def bought(self, acc=("gen",), w=1.0):
        """장부가 사고 주문기가 따라 사서 다 체결된 데까지."""
        b, m = self.book(w=w), self.mirror(acc=acc)
        self.go(b)
        self.step(m, "090032")
        for no, o in list(self.f.orders.items()):
            self.f.fill(no, px=self.f.ask[o["code"]])
        self.step(m, "090035")
        return b, m

    def step(self, m, t):
        t = S(t) if isinstance(t, str) else t
        m.step(m.read_book(), t)
        m.poll(t, force=True)

    def journal(self, day=DAY):
        with open(os.path.join(self.out, "mock_%s.jsonl" % day), encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def sends(self, side=None):
        return [c for c in self.f.calls if c[0] in ((side,) if side else ("buy", "sell"))]


class OnlyDemo(unittest.TestCase):
    """실전 서버로는 아무것도 나가지 않는다."""

    def test_profile_pick_never_real(self):
        self.assertEqual(MK.demo_profile({"a": "real", "m": "demo"}), ("m", None))
        self.assertIsNone(MK.demo_profile({"a": "real"})[0])               # 모의 등록이 없으면 실전으로 가지 않고 그만둔다
        self.assertIsNone(MK.demo_profile({"m1": "demo", "m2": "demo"})[0])
        self.assertEqual(MK.demo_profile({"m1": "demo", "m2": "demo"}, "m2"), ("m2", None))
        self.assertIsNone(MK.demo_profile({"a": "real", "m": "demo"}, "a")[0])   # 실전 등록을 이름으로 줘도 고르지 않는다
        self.assertIsNone(MK.demo_profile({"m": "demo"}, "없는것")[0])

    def test_real_client_is_refused_before_anything_is_sent(self):
        c = Client("real")
        with self.assertRaises(MK.NotDemo):
            broker(c)
        self.assertEqual(c.sent, [])

    def test_real_address_is_refused(self):
        c = Client("demo")
        with self.assertRaises(MK.NotDemo):
            broker(c, url="https://api.kiwoom.com")
        self.assertEqual(c.sent, [])

    def test_mode_checked_on_every_call(self):
        c = Client("demo")
        b = broker(c)
        b.buy(P, 1, 12000)
        c.auth.mode = "real"                                               # 도는 중에 등록이 바뀌어도 그 뒤로는 보내지 않는다
        for call in (lambda: b.buy(P, 1, 12000), lambda: b.sell(P, 1), lambda: b.cancel(P, "1"), lambda: b.fills(P), lambda: b.holdings(), lambda: b.quote(P)):
            with self.assertRaises(MK.NotDemo):
                call()
        self.assertEqual(len(c.sent), 1)

    def test_server_says_wrong_mode_stops_everything(self):
        c = Client("demo")
        b = broker(c)
        c.fail = ModeMismatchError("8030")
        with self.assertRaises(MK.NotDemo):
            b.buy(P, 1, 12000)

    def test_no_real_order_path_in_source(self):
        src = open(MK.__file__, encoding="utf-8").read()
        self.assertNotIn("https://api.kiwoom.com", src)                    # 실전 주소가 코드에 없다
        self.assertNotIn('mode="real"', src)
        self.assertNotIn("KIWOOM_ALLOW", src)                              # 우회하는 스위치가 없다

    def test_order_bodies(self):
        c = Client()
        b = broker(c)
        b.buy(G, 10, 4015)
        b.sell(G, 10)
        b.cancel(G, "0000001")
        self.assertEqual(c.sent[0], ("kt10000", "/api/dostk/ordr", {"dmst_stex_tp": "KRX", "stk_cd": G, "ord_qty": "10", "ord_uv": "4015", "trde_tp": "0", "cond_uv": ""}))   # 매수는 지정가만
        self.assertEqual(c.sent[1][2], {"dmst_stex_tp": "KRX", "stk_cd": G, "ord_qty": "10", "ord_uv": "", "trde_tp": "3", "cond_uv": ""})                              # 매도는 시장가
        self.assertEqual(c.sent[2][0], "kt10003")
        for q, px in ((0, 4000), (5, 0)):
            with self.assertRaises(AssertionError):
                b.buy(G, q, px)

    def test_same_tr_once_a_second(self):
        b = broker()
        b.fills(P)
        b.fills(P)
        self.assertEqual([round(w, 2) for w in b.waits], [MK.LIMIT["tr_gap_sec"]])

    def test_account_number_is_dropped(self):
        c = Client()
        c.answers["ka10076"] = {"cntr": [{"acnt_no": ACCT, "ord_no": "0000007", "cntr_pric": "+12005", "cntr_qty": "3", "oso_qty": "0"}]}
        self.assertNotIn(ACCT, json.dumps(broker(c).fills(P)))


class Small(unittest.TestCase):
    def test_num(self):
        self.assertEqual([MK.num(x) for x in ("+4705", "-4705", "000000000004705", "4,705", 4705, "", None, "abc")], [4705, 4705, 4705, 4705, 4705, None, None, None])

    def test_ticks(self):
        self.assertEqual((MK.up(4005, 2), MK.up(1998, 3), MK.floor_tick(12247), MK.floor_tick(1999.9)), (4015, 2005, 12245, 1999))
        self.assertEqual(MK.code6("A233740"), G)

    def test_order_fill_shapes(self):
        per_fill = [{"ord_no": "7", "cntr_pric": "4010", "cntr_qty": "30", "oso_qty": "70"}, {"ord_no": "0000007", "cntr_pric": "4020", "cntr_qty": "70", "oso_qty": "0"}]
        self.assertEqual(MK.order_fill(per_fill, "0000007", 100), (100, 4017.0))           # 체결마다 한 줄
        self.assertEqual(MK.order_fill([{"ord_no": "7", "cntr_pric": "4017", "cntr_qty": "100", "oso_qty": "0"}], "7", 100), (100, 4017.0))   # 주문마다 누계 한 줄
        self.assertEqual(MK.order_fill(per_fill[:1], "7", 100), (30, 4010.0))
        self.assertEqual(MK.order_fill(per_fill, "8", 100), (0, None))
        self.assertEqual(MK.order_fill([{"ord_no": "7", "oso_qty": "0"}], "7", 100), (0, None))   # 값이 없으면 체결로 치지 않는다


class Follow(Base):
    def test_buy_day_then_sell_at_close(self):
        b, m = self.book(), self.mirror()
        self.go(b)
        self.step(m, "090032")
        gq, pq = b.s["acc"]["gen"]["legs"]["day"]["qty"], b.s["acc"]["pen"]["legs"]["day"]["qty"]
        self.assertEqual((gq, pq), (2496, 583))
        buys = {c[1]: c for c in self.sends()}
        self.assertEqual((buys[G][3], buys[P][3]), (4015, 12015))          # 지정가 = 장부가 산 값(매도 1호가) + 2칸
        self.assertLessEqual(buys[G][2], gq)                               # 장부보다 많이 사지 않는다
        self.assertLessEqual(buys[G][2] * 4015 * (1 + MK.FEE), M)          # 넣기로 한 돈을 지정가로도 넘지 않는다
        self.assertLessEqual(buys[P][2] * 12015 * (1 + MK.FEE), 0.7 * M)
        for no in list(self.f.orders):
            self.f.fill(no, px=self.f.ask[self.f.orders[no]["code"]])
        self.step(m, "090035")
        self.assertEqual(m.s["pos"], {G: buys[G][2], P: buys[P][2]})
        b.on_clock(S("152000"))                                            # 장부가 종가 단일가 매도를 만든다
        self.step(m, "152001")
        sells = self.sends("sell")
        self.assertEqual(sorted((c[1], c[2], c[3]) for c in sells), sorted([(G, buys[G][2], None), (P, buys[P][2], None)]))   # 시장가, 든 만큼만
        for no, o in self.f.orders.items():
            if o["side"] == "sell":
                self.f.fill(no, px=4100 if o["code"] == G else 12100)
        self.step(m, "153030")
        self.assertEqual(m.s["pos"], {G: 0, P: 0})
        b.on_close(G, S("153010"), 4100)
        b.on_close(P, S("153012"), 12100)
        out = m.finish(S("154000"))
        self.assertEqual(out["pos"], {G: 0, P: 0})
        self.assertEqual([x for x in self.told if x[0] == "crit"], [])
        self.assertGreater(m.s["flow"]["gen"], 0)                          # 4,005에 사서 4,100에 팔았다(실제 수수료로)
        self.assertNotIn(ACCT, open(os.path.join(self.out, "mock_state.json"), encoding="utf-8").read() + json.dumps(self.journal()))
        self.assertTrue(any("일반" in x for x in MK.report(self.out, DAY)))

    def test_buy_waits_until_book_has_bought(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_tick(P, S("090010"), 12000, 12005, 12000)
        b.on_decision(True, "시험", S("090030"), S("090005"))             # 장부에 주문할 일만 있고 아직 체결을 셈하지 않았다
        self.assertEqual(b.s["acc"]["gen"]["orders"]["%s:day:buy" % DAY]["st"], "new")
        self.step(m, "090030")
        self.assertEqual(self.sends(), [])                                 # 장부가 사기 전에는 사지 않는다(장부가 거두면 주문기만 든 채 남는다)
        self.assertEqual(m.s["orders"], {})                                # 건너뛴 것이 아니라 기다리는 것이다
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:day:buy" % DAY].update(st="cancel", why="값이 튐")
        m.step(book, S("090031"))
        self.assertEqual(self.sends(), [])
        self.assertEqual(m.s["orders"]["gen|%s:day:buy" % DAY]["st"], "skip")

    def test_not_sent_twice_after_restart(self):
        b, m = self.book(), self.mirror()
        self.go(b)
        self.step(m, "090032")
        n = len(self.sends())
        m2 = self.mirror(now=S("090040"))                                  # 다시 켬
        self.step(m2, "090041")
        self.step(m2, "090045")
        self.assertEqual(len(self.sends()), n)

    def test_restart_after_fill_counts_it_once(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.fill("0000001", px=4005)                                    # 체결됐는데 주문기는 적기 전에 꺼졌다
        m2 = self.mirror(acc=("gen",), now=S("090040"))
        self.assertEqual(m2.s["pos"][G], 2490)                             # 든 수량은 모의 계좌의 값(두 번 더하지 않는다)
        self.assertEqual(m2.s["orders"]["gen|%s:day:buy" % DAY]["st"], "filled")
        self.step(m2, "090045")
        self.assertEqual(m2.s["pos"][G], 2490)
        self.assertAlmostEqual(m2.s["flow"]["gen"], -2490 * 4005 * (1 + MK.FEE), delta=1)
        b.on_clock(S("152000"))
        self.step(m2, "152001")
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 든 만큼만 판다(진짜 서버는 든 것보다 많은 매도를 거절한다)
        self.assertEqual(self.told, [])

    def test_restart_after_sell_fill_does_not_go_negative(self):
        self.f.hold[G] = 1000                                              # 어제 산 밤 몫
        b, m = self.book(), self.mirror(acc=("gen",), now=S("083000"))
        book = m.read_book() or {"day": DAY, "acc": {"gen": {"eq0": M, "legs": {"night": {"qty": 1000, "buy": 4000, "mark": 4000, "day": "20261224"}}, "orders": {}}}}
        book["acc"]["gen"]["orders"]["%s:night:sell" % DAY] = {"leg": "night", "side": "sell", "qty": 1000, "how": "open", "at": S("083600"), "st": "new"}
        m.step(book, S("083601"))
        self.assertEqual(self.sends("sell"), [("sell", G, 1000, None)])
        self.f.fill("0000001", px=4000)                                    # 시가 단일가에 팔렸는데 적기 전에 꺼졌다
        m2 = self.mirror(acc=("gen",), now=S("090010"))
        self.assertEqual(m2.s["pos"][G], 0)
        self.assertGreater(m2.day_pct("gen", book["acc"]["gen"], mark=4000), -1)   # 하루 손익이 −40%로 잡혀 그날 매수가 막히던 것

    def test_crash_between_write_and_send(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.fail_send = KeyboardInterrupt()                             # 적은 직후 죽음
        with self.assertRaises(KeyboardInterrupt):
            m.step(m.read_book(), S("090032"))
        self.f.fail_send = None
        m2 = self.mirror(acc=("gen",), now=S("090040"))
        self.assertEqual([r["st"] for r in m2.s["orders"].values()], ["unknown"])
        self.step(m2, "090041")
        self.step(m2, "090046")                                            # 5초 간격으로 두 번 찾아보고 없으면 안 들어간 것으로
        self.assertEqual(self.sends(), [])                                 # 갔는지 모르는 매수는 다시 내지 않는다
        self.assertEqual([r["st"] for r in m2.s["orders"].values()], ["lost"])
        self.assertTrue(any("다시 내지 않았다" in x[1] for x in self.told))

    def test_unknown_order_is_adopted_when_account_has_it(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.ghost = True                                                # 서버에는 들어갔는데 답이 오지 않았다
        m.step(m.read_book(), S("090032"))
        self.f.ghost = False
        key = "gen|%s:day:buy" % DAY
        self.assertEqual(m.s["orders"][key]["st"], "unknown")
        self.step(m, "090034")                                             # 5초가 안 됨: 아직 찾지 않는다
        self.assertEqual(m.s["orders"][key]["st"], "unknown")
        self.step(m, "090038")
        self.assertEqual((m.s["orders"][key]["st"], m.s["orders"][key]["ord_no"]), ("sent", "0000001"))
        self.assertEqual(len(self.sends()), 1)

    def test_answer_without_order_number_is_looked_up(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.no_number = True
        m.step(m.read_book(), S("090032"))
        self.assertEqual(m.s["orders"]["gen|%s:day:buy" % DAY]["st"], "unknown")   # 주문번호 없는 답: '나감'으로 두면 체결을 끝내 못 찾는다
        self.f.fill("0000001", px=4005)
        self.step(m, "090038")
        self.step(m, "090040")
        self.assertEqual((m.s["orders"]["gen|%s:day:buy" % DAY]["st"], m.s["pos"][G]), ("filled", 2490))

    def test_unknown_sell_is_sent_again_only_when_account_lacks_it(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.fail_send = TimeoutError("끊김")                            # 가지 않았는데 주문기는 모른다
        m.step(m.read_book(), S("152001"))
        self.f.fail_send = None
        for t in ("152004", "152008", "152014", "152015"):                 # 두 번 찾아보고 없으면 → 계좌를 다시 읽어 남은 만큼 다시 낸다
            self.step(m, t)
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])
        self.assertEqual(m.s["orders"]["gen|%s:day:sell" % DAY]["tries"], 2)

    def test_timed_out_sell_that_reached_the_server_is_not_sent_twice(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.ghost = True                                                # 들어갔는데 답이 오지 않았다
        m.step(m.read_book(), S("152001"))
        self.f.ghost = False
        for t in ("152004", "152008", "152014", "152020"):
            self.step(m, t)
        self.assertEqual(len(self.sends("sell")), 1)                       # 미체결에서 찾아 그 주문으로 잇는다
        self.assertEqual(m.s["orders"]["gen|%s:day:sell" % DAY]["st"], "sent")

    def test_invisible_sell_is_never_oversold(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.ghost = True
        m.step(m.read_book(), S("152001"))
        self.f.ghost = False
        self.f.hide.add("0000002")                                         # 들어갔는데 조회에도 보이지 않는다(가장 나쁜 경우)
        t = S("152004")
        while t < S("152900"):
            self.step(m, t)
            t += 3
        self.assertEqual(len(self.sends("sell")), 1)                       # 다시 내도 서버가 수량 부족으로 거절한다: 든 것보다 많이 나가지 않는다
        self.f.fill("0000002", px=4100)
        self.step(m, "153030")
        self.assertEqual(m.s["pos"][G], 0)

    def test_fresh_book_price_skips_quote(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.quote = lambda code: (_ for _ in ()).throw(AssertionError("호가를 묻지 않아야 한다"))
        self.step(m, "090032")                                             # 장부가 09:00:31에 4,005원에 샀다 → 그 값 + 2칸
        self.assertEqual(self.sends()[0][3], 4015)

    def test_stale_book_price_asks_quote(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.ask[G] = 4020                                               # 그새 올랐다
        self.step(m, "090050")
        self.assertEqual(self.sends()[0][3], 4030)                         # 지금 매도 1호가 + 2칸(장부 값의 1% 안)

    def test_never_more_than_one_percent_above_book(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.ask[G] = 4200                                               # 호가가 튀었다
        self.step(m, "090050")
        self.assertEqual(self.sends()[0][3], MK.floor_tick(4005 * 1.01))

    def test_rejected_sell_is_retried(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.fail_send = APIError("주문 거부")
        self.step(m, "152001")                                             # 첫 번째: 거절
        self.step(m, "152003")                                             # 5초가 안 됨: 다시 내지 않는다
        key = "gen|%s:day:sell" % DAY
        self.assertEqual((m.s["orders"][key]["st"], m.s["orders"][key]["tries"]), ("reject", 1))
        self.step(m, "152007")                                             # 두 번째: 거절
        self.f.fail_send = None
        self.step(m, "152013")                                             # 세 번째: 들어감
        self.assertEqual((m.s["orders"][key]["st"], m.s["orders"][key]["tries"]), ("sent", 3))
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])
        self.assertEqual([lv for lv, _ in self.told], ["warn", "warn"])    # 다시 낼 수 있는 동안은 급한 알림이 아니다

    def test_sell_keeps_being_retried_until_close(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        key = "gen|%s:day:sell" % DAY
        self.f.fail_send = APIError("주문 거부")
        for t in ("152001", "152007", "152013", "152019", "152025"):
            self.step(m, t)
        self.assertEqual(m.s["orders"][key]["tries"], 3)                   # 5초 간격으로 세 번
        self.assertEqual([lv for lv, _ in self.told], ["warn", "warn", "crit"])
        self.step(m, "152114")                                             # 그 뒤에는 1분마다 장 끝까지(알림은 더 내지 않는다)
        self.assertEqual(m.s["orders"][key]["tries"], 4)
        self.f.fail_send = None
        self.step(m, "152215")
        self.assertEqual((m.s["orders"][key]["st"], m.s["orders"][key]["tries"]), ("sent", 5))
        self.assertEqual(len(self.told), 3)
        self.f.fail_send = APIError("주문 거부")
        m.s["orders"][key]["st"] = "reject"
        self.step(m, "153100")                                             # 장이 끝난 뒤에는 내지 않는다
        self.assertEqual(m.s["orders"][key]["tries"], 5)
        self.assertEqual(m.s["stray"], {})                                 # 장부의 매도가 나와 있는 동안 '장부에 없는 든 것' 매도는 끼어들지 않는다

    def test_sell_rejected_before_open_is_sent_again_after(self):
        self.f.hold[G] = 1000
        m = self.mirror(acc=("gen",), now=S("083000"))
        book = {"day": DAY, "acc": {"gen": {"eq0": M, "legs": {"night": {"qty": 1000, "buy": 4000, "mark": 4000, "day": "20261224"}},
                                            "orders": {"%s:night:sell" % DAY: {"leg": "night", "side": "sell", "qty": 1000, "how": "open", "at": S("083600"), "st": "new"}}}}}
        self.f.fail_send = APIError("장 시작 전에는 받지 않음")
        for t in ("083601", "083607", "083613"):
            m.step(book, S(t))
        self.assertEqual(self.sends("sell"), [])
        self.f.fail_send = None
        book["acc"]["gen"]["orders"]["%s:night:sell" % DAY].update(st="done", px=4000)   # 장부는 시가에 판 것으로 끝났다
        book["acc"]["gen"]["legs"] = {}
        m.step(book, S("090015"))
        self.assertEqual(self.sends("sell"), [("sell", G, 1000, None)])    # 세 번 거절된 뒤에도 그만두지 않는다

    def test_close_sell_waits_for_closing_auction(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        m.step(m.read_book(), S("152000") + 0.4)                           # 15:20:00.4: 아직 내지 않는다(장중에 체결되지 않게)
        self.assertEqual(self.sends("sell"), [])
        m.step(m.read_book(), S("152001"))
        self.assertEqual(len(self.sends("sell")), 1)

    def test_close_sell_first_seen_after_close_is_sold_next_morning(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 4100)
        b.finish()
        m.step(m.read_book(), S("153100"))                                 # 주문기가 종가 매도를 장이 끝난 뒤에야 봤다
        self.assertEqual(self.sends("sell"), [])
        self.assertTrue(any(lv == "crit" and "장이 끝나" in msg for lv, msg in self.told))
        b2 = BK.Book(os.path.join(self.out, "book_live.json"), "20261229", M, prev_close=lambda c: {G: 4100}.get(c), weight=lambda c: 1.0, night=None)
        b2.on_clock(S("083600"))                                           # 장부에는 든 것이 없다(종가에 판 것으로 끝났다)
        m2 = MK.Mirror(self.f, "20261229", out=self.out, accounts=("gen",), notify=lambda lv, title, msg, key=None: self.told.append((lv, msg)))
        m2.sync(S("083500"))
        for t in ("083601", "083630", "083702"):
            m2.step(m2.read_book(), S(t))
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 장부에 없는 든 것: 1분 뒤 시장가로 판다(시가 단일가)

    def test_sell_first_seen_after_close_with_nothing_held_is_quiet(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)                                                         # 장부만 샀다(주문기는 꺼져 있었다)
        b.on_clock(S("152000"))
        m.step(m.read_book(), S("153100"))
        self.assertEqual((self.sends(), [lv for lv, _ in self.told if lv == "crit"]), ([], []))   # 팔 것이 없으면 급한 알림을 내지 않는다

    def test_failing_account_query_is_asked_less_often(self):
        b, m = self.bought()
        self.f.fail_hold = TimeoutError()
        asked = []
        real = self.f.holdings
        self.f.holdings = lambda: asked.append(1) or real()
        t = S("100000")
        while t < S("103000"):
            m.step(m.read_book(), t)
            t += 0.5
        self.assertLess(len(asked), 25)                                    # 안 되는 조회를 5초마다(30분에 360번) 두드리지 않는다: 간격을 10초씩 늘려 5분까지

    def test_stray_holding_is_sold_after_a_minute_at_most_three_times(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        b.on_clock(S("090000"))
        self.f.hold[G] = 500                                               # 장부에 없는 든 것(주문기가 놓친 체결)
        m.step(m.read_book(), S("094000"))                                 # 계좌를 다시 읽어 알게 된다
        self.assertEqual(m.s["pos"][G], 500)
        m.step(m.read_book(), S("094030"))
        self.assertEqual(self.sends(), [])                                 # 1분이 안 됨
        m.step(m.read_book(), S("094101"))
        self.assertEqual(self.sends(), [("sell", G, 500, None)])
        self.f.fill("0000001", px=4000)
        self.step(m, "094105")
        self.assertEqual(m.s["pos"][G], 0)
        for i in range(2, 6):                                              # 하루 세 번까지만 스스로 판다
            self.f.hold[G] = 10
            m.hold_at = -1e9
            t = S("100000") + i * 400
            for dt in (0, 61, 65):
                m.step(m.read_book(), t + dt)
            for no, o in self.f.orders.items():
                if o["live"]:
                    self.f.fill(no, px=4000)
            self.step(m, t + 70)
        self.assertEqual(len(self.sends("sell")), 3)
        self.assertTrue(any(lv == "crit" and "flatten" in msg for lv, msg in self.told))

    def test_stray_is_not_sold_while_book_or_sender_has_work(self):
        b, m = self.bought()                                               # 장부 2,496주 · 모의 2,490주: 남는 것이 없다
        for t in ("100000", "100101", "100202"):
            m.step(m.read_book(), S(t))
        self.assertEqual(self.sends("sell"), [])
        b.on_clock(S("152000"))                                            # 장부의 매도가 나와 있는 동안에는 그 매도가 판다
        open(os.path.join(self.out, "MOCK_OFF"), "w").close()
        for t in ("152001", "152102", "152203"):
            m.step(m.read_book(), S(t))
        self.assertEqual(self.sends("sell"), [])
        self.setUp()
        b, m = self.book(), self.mirror(acc=("gen",))
        b.on_clock(S("090000"))
        self.f.hold[G] = 500
        open(os.path.join(self.out, "MOCK_OFF"), "w").close()
        for t in ("094000", "094101", "094202"):
            m.step(m.read_book(), S(t))
        self.assertEqual(self.sends(), [])                                 # 비상 멈춤이면 장부에 없는 것도 팔지 않는다

    def test_buy_is_cut_to_the_holding_cap(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        old = MK.LIMIT["max_money"]
        MK.LIMIT["max_money"] = 6_000_000
        try:
            self.step(m, "090032")
        finally:
            MK.LIMIT["max_money"] = old
        self.assertEqual(self.sends(), [("buy", G, 6_000_000 // 4015, 4015)])   # 한도까지만 산다
        self.assertTrue(any("한도" in msg for _, msg in self.told))

    def test_partial_fills_at_two_prices_count_money_once(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.fill("0000001", qty=1245, px=4010)
        self.step(m, "090034")
        self.f.fill("0000001", qty=1245)                                   # 나머지 1,245주는 4,020원에: 서버가 주는 평균가(쌓인 값)는 4,015원
        self.f.orders["0000001"]["px"] = 4015
        self.step(m, "090037")
        self.assertAlmostEqual(m.s["flow"]["gen"], -(1245 * 4010 + 1245 * 4020) * (1 + MK.FEE), delta=1)
        self.assertEqual(m.s["pos"][G], 2490)

    def test_position_falls_back_to_fills_when_account_cannot_be_read(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.fail_hold = TimeoutError()                                  # 든 것 조회가 안 된다: 체결 수량으로 센다
        self.f.fill("0000001", px=4005)
        self.step(m, "090035")
        self.step(m, "090041")
        self.assertEqual(m.s["pos"][G], 2490)
        b.on_clock(S("152000"))
        self.step(m, "152001")
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 조회가 안 돼도 파는 일은 한다

    def test_cancel_refused_by_server_is_not_repeated(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.cancel = lambda code, no: (_ for _ in ()).throw(APIError("취소할 수량 없음"))
        self.f.calls.clear()
        for t in ("090105", "090108", "090111"):
            self.step(m, t)
        rec = m.s["orders"]["gen|%s:day:buy" % DAY]
        self.assertEqual((rec["st"], rec.get("cancel_n"), rec.get("closed")), ("cancel", 1, True))   # 한 번만 조르고 끝낸다

    def test_fill_after_a_refused_cancel_is_still_sold(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.fill("0000001", qty=1000, px=4010)
        self.step(m, "090040")
        self.f.cancel = lambda code, no: (_ for _ in ()).throw(APIError("요청이 너무 많음"))   # 취소가 거절돼 주문이 서버에 살아 있다
        for t in ("090105", "090109"):
            self.step(m, t)
        self.assertEqual(m.s["orders"]["gen|%s:day:buy" % DAY]["closed"], True)
        self.f.fill("0000001", px=4015)                                    # 나머지가 뒤에 체결됐다(주문기는 이 주문을 더 보지 않는다)
        self.assertEqual(m.s["pos"][G], 1000)
        b.on_clock(S("152000"))
        self.step(m, "152001")
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 팔기 직전에 계좌를 읽어 든 만큼 판다

    def test_lost_buy_that_filled_later_is_sold(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.ghost = True
        m.step(m.read_book(), S("090032"))
        self.f.ghost = False
        self.f.hide.add("0000001")                                         # 들어갔는데 조회에 보이지 않아 '안 들어감'으로 적혔다
        for t in ("090038", "090044"):
            self.step(m, t)
        self.assertEqual(m.s["orders"]["gen|%s:day:buy" % DAY]["st"], "lost")
        m.step(m.read_book(), S("151958"))                                 # 계좌를 방금 읽었다(아직 0주)
        self.assertEqual(m.s["pos"][G], 0)
        self.f.fill("0000001", px=4005)                                    # 그 직후에 체결됐다
        b.on_clock(S("152000"))
        self.step(m, "152001")
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 팔기 직전에 계좌를 다시 읽어 든 만큼 판다

    def test_rejected_buy_is_not_retried(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.f.fail_send = APIError("주문 거부")
        self.step(m, "090032")
        self.f.fail_send = None
        for t in ("090034", "090040", "090050"):                           # 5초가 지나도 매수는 다시 내지 않는다(매도만 다시 낸다)
            self.step(m, t)
        self.assertEqual(self.sends(), [])
        self.assertEqual([r["st"] for r in m.s["orders"].values()], ["reject"])

    def test_partial_fill_cancels_rest(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        self.f.fill("0000001", qty=1000, px=4010)
        self.step(m, "090040")
        self.assertEqual(m.s["orders"]["gen|%s:day:buy" % DAY]["st"], "part")
        self.f.zero_left = True                                            # 거둔 주문의 미체결수량을 0으로 주는 서버여도 다 찬 것으로 세지 않는다
        self.step(m, "090105")                                             # 30초가 지나면 남은 것을 거둔다
        self.assertIn(("cancel", G, "0000001"), self.f.calls)
        self.step(m, "090109")
        self.assertEqual((m.s["pos"][G], m.s["orders"]["gen|%s:day:buy" % DAY]["filled"]), (1000, 1000))
        b.on_clock(S("152000"))
        self.step(m, "152001")
        self.assertEqual(self.sends("sell")[0][2], 1000)                   # 산 만큼만 판다

    def test_late_buy_is_skipped(self):
        b = self.book()
        self.go(b)
        m = self.mirror(acc=("gen",), now=S("090300"))                     # 주문기를 늦게 켬
        self.step(m, "090300")
        self.assertEqual(self.sends(), [])
        self.assertIn("지나 사지 않음", m.s["orders"]["gen|%s:day:buy" % DAY]["why"])

    def test_stop_file_blocks_buys_not_sells(self):
        b, m = self.bought()
        open(os.path.join(self.out, "STOP"), "w").close()
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:x:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 10, "how": "close", "at": S("151915"), "st": "new"}
        book["acc"]["gen"]["orders"]["%s:all:sell" % DAY] = {"leg": "all", "side": "sell", "qty": 2496, "how": "now", "at": S("100000"), "st": "new"}
        m.step(book, S("100001"))
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 파는 일은 막지 않는다
        self.f.fill("0000002", px=3900)
        m.poll(S("100003"), force=True)
        m.step(book, S("152011"))
        self.assertEqual(self.sends("buy"), [("buy", G, 2490, 4015)])      # 새 매수는 막는다
        self.assertIn("멈춤 파일", m.s["orders"]["gen|%s:x:buy" % DAY]["why"])

    def test_mock_off_sends_nothing(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        off = os.path.join(self.out, "MOCK_OFF")
        open(off, "w").close()
        self.go(b)
        self.step(m, "090032")
        self.assertEqual(self.f.calls, [])
        self.assertEqual(m.s["orders"], {})                                # 건너뛴 것이 아니라 멈춘 것이다
        os.remove(off)
        self.step(m, "090040")                                             # 곧 지우면(1분 안) 밀린 매수를 낸다
        self.assertEqual(len(self.sends("buy")), 1)

    def test_mock_off_holds_sells_until_removed(self):
        b, m = self.bought()
        off = os.path.join(self.out, "MOCK_OFF")
        open(off, "w").close()                                             # 비상 멈춤: 매도도 내지 않는다
        b.on_clock(S("152000"))
        self.step(m, "152002")
        self.assertEqual(self.sends("sell"), [])
        self.assertTrue(any("MOCK_OFF" in msg for _, msg in self.told))
        os.remove(off)
        self.step(m, "152010")                                             # 파일을 지우면 밀린 매도를 낸다
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])

    def test_limits(self):
        m = self.mirror(acc=("gen",))
        a = {"eq0": M, "legs": {}}
        ok = lambda **kw: m.refuse_buy("gen", a, kw.get("code", G), kw.get("qty", 100), kw.get("price", 4000), kw.get("now", S("100000")))   # noqa: E731
        self.assertIsNone(ok())
        self.assertIn("종목", ok(code=P))
        self.assertIn("장 시간", ok(now=S("083000")))
        self.assertIn("장 시간", ok(now=S("153000")))
        self.assertIn("수량", ok(qty=0))
        self.assertIn("가장 많이", ok(qty=2700))                           # 2,700 × 4,000 = 1,080만 원 > 1,050만 원
        self.assertIsNone(ok(qty=2600))
        m.s["pos"][G] = 2000
        self.assertIn("가장 많이", ok(qty=700))                            # 든 것까지 쳐서
        m.s["pos"][G] = 0
        m.s["n"]["gen"] = MK.LIMIT["max_orders"]
        self.assertIn("주문 수", ok())
        m.s["n"]["gen"] = 0
        m.s["flow"]["gen"] = -0.2 * M                                      # 오늘 −20%
        self.assertIn("하루 손실 한도", ok())
        m.s["flow"]["gen"] = -0.19 * M
        self.assertIsNone(ok())
        m.s["flow"]["gen"], m.s["pos0"]["gen"], m.s["val0"]["gen"], m.s["pos"][G] = 0.0, 1000, 4_000_000.0, 0
        self.assertIsNone(m.refuse_buy("gen", a, G, 100, 4000, S("100000"), mark=4000))   # 계좌에서는 이미 팔렸는데 체결을 아직 적지 못했다: 손익을 −40%로 보지 않는다

    def test_sells_do_not_use_up_the_daily_order_count(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.fail_send = APIError("주문 거부")
        t = S("152001")
        while t < S("152900"):
            self.step(m, t)
            t += 30
        self.assertEqual(m.s["n"]["gen"], 1)                               # 다시 낸 매도는 하루 주문 수(매수만 막는다)에 세지 않는다

    def test_book_cancel_is_followed(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:day:buy" % DAY].update(st="cancel", why="한도")
        m.step(book, S("090036"))
        self.assertIn(("cancel", G, "0000001"), self.f.calls)

    def test_book_halt_cancels_open_buys(self):
        b, m = self.book(), self.mirror(acc=("gen",))
        self.go(b)
        self.step(m, "090032")
        book = m.read_book()
        book["acc"]["gen"]["halted"] = True                                # 장부가 하루 손실 한도에 닿았다
        m.step(book, S("090036"))
        self.assertIn(("cancel", G, "0000001"), self.f.calls)

    def test_night_buy_waits_for_closing_auction(self):
        b = self.book(night={"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0})
        m = self.mirror(acc=("gen",))
        b.on_tick(G, S("151900"), 3800, 3805, 3800)
        b.on_index("kq", S("151910"), 740.0)                               # −2.6%: 밤 B가 서는 날
        b.on_clock(S("151915"))
        o = b.s["acc"]["gen"]["orders"]["%s:night:buy" % DAY]
        self.assertEqual(o["how"], "close")
        self.f.cur[G] = 3800
        for t in ("151930", "152002"):
            self.step(m, t)
        self.assertEqual(self.sends(), [])                                 # 15:20:10 전에는 내지 않는다(장중에 체결되지 않게, 장부의 종가 매도가 먼저 보이게)
        self.step(m, "152011")
        self.assertEqual(self.sends(), [("buy", G, o["qty"], MK.floor_tick(3800 * 1.02))])   # 지금 값(REST) + 2%
        self.f.fill("0000001", px=3790)                                    # 종가 단일가 값에 체결
        self.step(m, "153020")
        got = self.sends()[0][2]
        self.assertEqual(m.s["pos"][G], got)
        # 다음 날: 장부가 시가 단일가 매도를 만들고, 주문기는 장 시작 30분 전부터 시장가로 낸다
        b.on_close(G, S("153010"), 3790)
        b.finish()
        b2 = BK.Book(os.path.join(self.out, "book_live.json"), "20261229", M, prev_close=lambda c: {G: 3790}.get(c), weight=lambda c: 1.0, night=None)
        b2.on_clock(S("083600"))
        m2 = MK.Mirror(self.f, "20261229", out=self.out, accounts=("gen",))
        m2.sync(S("082000"))
        m2.step(m2.read_book(), S("082500"))
        self.assertEqual(len(self.sends()), 1)                             # 08:30 전에는 받지 않는다
        m2.step(m2.read_book(), S("083601"))
        self.assertEqual(self.sends()[-1], ("sell", G, got, None))

    def test_day_buy_is_not_cut_by_a_night_sell_still_in_flight(self):
        self.f.hold[G] = 1315                                              # 어제 산 밤 몫
        b0 = self.book(day="20261224")
        b0.s["acc"]["gen"]["legs"]["night"] = {"qty": 1315, "buy": 3790.0, "mark": 3790, "day": "20261224"}
        b0.s["acc"]["gen"]["cash"] -= 1315 * 3790
        b0.save()
        b = self.book()
        b.on_clock(S("083600"))                                            # 밤 몫을 시가 단일가에 파는 주문
        m = self.mirror(acc=("gen",), now=S("083500"))
        m.step(m.read_book(), S("083601"))
        self.assertEqual(self.sends(), [("sell", G, 1315, None)])
        b.on_open(G, S("090005"), 4000)                                    # 시가 단일가: 장부가 밤 몫을 판다
        b.on_tick(G, S("090006"), 4000, 4005, 4000)
        b.on_tick(P, S("090006"), 12000, 12005, 12000)
        self.assertEqual(b.s["acc"]["gen"]["orders"]["%s:night:sell" % DAY]["st"], "done")
        self.f.fill("0000001", px=4000)
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        m.step(m.read_book(), S("090032"))                                 # 매도 체결을 아직 적지 못했어도 낮 매수는 줄지 않는다
        buy = self.sends("buy")
        self.assertEqual(len(buy), 1)
        self.assertEqual(buy[0][3], 4015)
        self.assertGreaterEqual(buy[0][2], b.s["acc"]["gen"]["legs"]["day"]["qty"] - 10)

    def test_close_buy_uses_live_price_and_counts_unfilled_buys(self):
        b, m = self.bought(w=0.3)                                          # 출렁이는 날: 낮 몫이 계좌의 30%뿐이라 밤 몫을 더 살 자리가 있다
        book = m.read_book()                                               # 파일의 평가 값은 아침에 마지막으로 저장한 때의 값(4,000원)에 멈춰 있다
        self.assertEqual(book["acc"]["gen"]["legs"]["day"]["mark"], 4000)
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 100, "how": "close", "at": S("151915"), "st": "new"}
        self.f.cur[G] = 4300                                               # 그새 7% 올랐다
        m.step(book, S("152012"))
        self.assertEqual(self.sends()[-1], ("buy", G, 100, MK.floor_tick(4300 * 1.02)))
        book["acc"]["gen"]["orders"]["%s:night9:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 2000, "how": "close", "at": S("151915"), "st": "new"}
        m.step(book, S("152013"))                                          # 든 것과 합쳐 한도(1,050만 원)를 넘는 만큼은 사지 않는다
        self.assertEqual(self.sends()[-1][2], int(10_500_000 // MK.floor_tick(4300 * 1.02)) - m.s["pos"][G] - 100)   # 내 놓고 아직 안 찬 100주도 든 것으로 친다

    def test_close_buy_falls_back_to_book_mark_without_live_price(self):
        b, m = self.bought(w=0.3)
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 100, "how": "close", "at": S("151915"), "st": "new"}
        self.f.info = lambda code: (_ for _ in ()).throw(TimeoutError())   # 지금 값을 못 받으면 장부의 값으로
        m.step(book, S("152012"))
        self.assertEqual(self.sends("buy")[-1], ("buy", G, 100, MK.floor_tick(4000 * 1.02)))

    def test_close_buy_waits_for_the_sell_it_follows(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 1300, "how": "close", "at": S("151915"), "st": "new"}
        self.f.fail_send = APIError("주문 거부")                           # 종가 매도가 처음에 거절됐다: 든 것이 그대로라 살 자리가 없다
        m.step(book, S("152011"))
        self.assertEqual(self.sends(), [("buy", G, 2490, 4015)])
        self.assertNotIn("gen|%s:night:buy" % DAY, m.s["orders"])          # 건너뛰지 않고 기다린다
        self.f.fail_send = None
        m.step(book, S("152017"))                                          # 매도가 다시 나가면 그때 산다
        self.assertEqual([c[:3] for c in self.sends()[1:]], [("sell", G, 2490), ("buy", G, 1300)])

    def test_keep_day_sells_only_what_the_book_sells(self):
        for have, sold in ((2490, 1242), (1000, 0)):                       # 장부: 2,496주 가운데 1,248주만 팔고 1,248주는 밤 몫으로 넘긴다
            with self.subTest(have=have):
                self.setUp()
                b, m = self.book(), self.mirror(acc=("gen",))
                self.go(b)
                self.f.hold[G] = have
                m.refresh(S("100000"))
                book = m.read_book()
                book["acc"]["gen"]["orders"]["%s:day:sell" % DAY] = {"leg": "day", "side": "sell", "qty": 1248, "how": "close", "at": S("152000"), "st": "new", "keep": 1248}
                m.step(book, S("152001"))
                self.assertEqual(self.sends("sell"), [("sell", G, sold, None)] if sold else [])   # 장부가 들고 갈 1,248주는 남긴다(덜 들었으면 팔지 않는다)

    def test_unconfirmed_sell_is_looked_at_again_through_the_account(self):
        for left in (0, 1315):
            with self.subTest(left=left):
                self.setUp()
                self.f.hold[G] = 1315
                m = self.mirror(acc=("gen",), now=S("083000"))
                book = {"day": DAY, "acc": {"gen": {"eq0": M, "legs": {"night": {"qty": 1315, "buy": 3790, "mark": 3790, "day": "20261224"}},
                                                    "orders": {"%s:night:sell" % DAY: {"leg": "night", "side": "sell", "qty": 1315, "how": "open", "at": S("083600"), "st": "new"}}}}}
                m.step(book, S("083601"))
                self.f.fail_fills = TimeoutError()                         # 체결 조회가 내내 안 된다
                if not left:
                    self.f.fill("0000001", px=3800)
                else:
                    self.f.orders["0000001"]["live"] = False               # 서버가 그 주문을 버렸다
                book["acc"]["gen"]["orders"]["%s:night:sell" % DAY].update(st="done", px=3800)
                book["acc"]["gen"]["legs"] = {}
                for t in ("090000", "090100", "090131", "090135"):
                    m.step(book, S(t))
                    m.poll(S(t), force=True)
                self.assertEqual(m.s["pos"][G], left)
                self.assertEqual(len(self.sends("sell")), 2 if left else 1)   # 팔렸으면 다시 내지 않고, 안 팔렸으면 남은 만큼 다시 낸다

    def test_end_of_day_alerts_only_when_mock_holds_more_than_book(self):
        b, m = self.bought()                                               # 장부 2,496주 · 모의 2,490주(지정가로 조금 덜 샀다): 알리지 않는다
        out = m.finish(S("154000"))
        self.assertEqual((out["book"][G], out["pos"][G]), (2496, 2490))
        self.assertEqual(self.told, [])
        self.f.hold[G] = 2600                                              # 장부보다 많이 들었다: 알린다
        m.finish(S("154001"))
        self.assertTrue(any("flatten" in msg for _, msg in self.told))

    def test_sync_follows_account_and_survives_query_failure(self):
        self.f.hold[G] = 7
        m = self.mirror(acc=("gen",))
        self.assertEqual(m.s["pos"][G], 7)
        self.f.fail_hold = TimeoutError()
        m2 = MK.Mirror(self.f, DAY, out=self.out, accounts=("gen",), notify=lambda *a, **k: self.told.append(a))
        for i in range(3):
            self.assertFalse(m2.s["synced"])
            m2.sync(S("084000") + 10 * i)
        self.assertTrue(m2.s["synced"])                                    # 세 번 안 되면 적어 둔 수량으로 간다
        self.assertEqual(m2.s["pos"][G], 7)

    def test_state_file_lost_midday_does_not_resell_finished_orders(self):
        self.f.hold[G] = 1315
        b0 = self.book(day="20261224")
        b0.s["acc"]["gen"]["legs"]["night"] = {"qty": 1315, "buy": 3790.0, "mark": 3790, "day": "20261224"}
        b0.s["acc"]["gen"]["cash"] -= 1315 * 3790
        b0.save()
        b = self.book()
        b.on_clock(S("083600"))
        m = self.mirror(acc=("gen",), now=S("083500"))
        m.step(m.read_book(), S("083601"))
        b.on_open(G, S("090005"), 4000)
        b.on_tick(G, S("090006"), 4000, 4005, 4000)
        b.on_tick(P, S("090006"), 12000, 12005, 12000)
        self.f.fill("0000001", px=4000)
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        self.step(m, "090032")
        self.f.fill("0000002", px=4005)
        self.step(m, "090035")
        self.assertEqual(m.s["pos"][G], self.sends("buy")[0][2])
        os.remove(os.path.join(self.out, "mock_state.json"))               # 낸 것의 기록이 사라졌다
        m2 = self.mirror(acc=("gen",), now=S("100000"))
        for t in ("100001", "100102", "100203"):
            m2.step(m2.read_book(), S(t))
        self.assertEqual(len(self.sends()), 2)                             # 끝난 매도를 낮 몫에 다시 내지 않는다(장부가 드는 만큼은 남긴다)

    def test_journal_failure_does_not_stop_orders(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        real = MK.open if hasattr(MK, "open") else open
        MK.open = lambda p, *a, **k: (_ for _ in ()).throw(OSError("디스크")) if str(p).endswith(".jsonl") else real(p, *a, **k)
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                self.step(m, "152001")
        finally:
            del MK.open
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])    # 기록 줄을 못 적어도 파는 주문은 나간다

    def test_state_file_failure_blocks_buys_but_not_sells(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 100, "how": "close", "at": S("151915"), "st": "new"}
        m.path = os.path.join(self.out, "없는폴더", "mock_state.json")     # 상태 파일을 적을 수 없다
        m.step(book, S("152011"))
        self.assertEqual(self.sends()[1:], [("sell", G, 2490, None)])      # 매도는 나간다(수량은 계좌에서 읽는다). 적지 못한 매수는 보내지 않는다
        self.assertTrue(any(lv == "crit" and "상태 파일" in msg for lv, msg in self.told))

    def test_unknown_sell_is_not_held_forever_when_lookups_fail(self):
        b, m = self.bought()
        b.on_clock(S("152000"))
        self.f.fail_send = TimeoutError("끊김")
        m.step(m.read_book(), S("152001"))
        self.f.fail_send = None
        self.f.open_orders = lambda code: (_ for _ in ()).throw(APIError("모의투자에서는 지원하지 않는 조회"))
        for t in ("152007", "152013", "152019", "152020"):                 # 찾아볼 수 없으면 세 번 뒤 다시 낸다(든 것보다 많은 매도는 서버가 거절한다)
            self.step(m, t)
        self.assertEqual(self.sends("sell"), [("sell", G, 2490, None)])

    def test_all_sells_go_before_any_buy(self):
        b, m = self.bought(acc=("gen", "pen"))
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 10, "how": "close", "at": S("151915"), "st": "new"}
        book["acc"]["pen"]["orders"]["%s:day:sell" % DAY] = {"leg": "day", "side": "sell", "qty": 583, "how": "close", "at": S("152000"), "st": "new"}
        self.f.calls.clear()
        m.step(book, S("152011"))
        self.assertEqual([c[:2] for c in self.sends()], [("sell", P), ("buy", G)])   # 한 계좌의 매수가 다른 계좌의 매도를 늦추지 않는다

    def test_loss_limit_uses_the_order_price_when_no_mark_is_known(self):
        m = self.mirror(acc=("gen",))
        a = {"eq0": M, "legs": {}}
        m.s["pos0"]["gen"], m.s["val0"]["gen"], m.s["flow"]["gen"] = 2000, 8_000_000.0, -5_000_000.0   # 장부에 없는 든 것 + 오늘 −50%
        self.assertIn("하루 손실 한도", m.refuse_buy("gen", a, G, 10, 4000, S("100000")))

    def test_journal_never_raises(self):
        MK.journal(self.out, DAY, "x", odd=object(), day="겹치는 이름", out=1)
        with contextlib.redirect_stderr(io.StringIO()):
            MK.journal(os.path.join(self.out, "없는폴더"), DAY, "x")
        self.assertEqual(self.journal()[-1]["ev"], "x")

    def test_yesterdays_book_is_not_followed(self):
        b = self.book(day="20261224")
        self.go(b)
        m = self.mirror(acc=("gen",))
        self.assertIsNone(m.read_book())                                   # 오늘 것이 아닌 장부의 주문은 따라 내지 않는다

    def test_close_buy_the_book_already_finished_is_not_sent(self):
        b, m = self.bought(w=0.3)
        book = m.read_book()
        book["acc"]["gen"]["orders"]["%s:night:buy" % DAY] = {"leg": "night", "side": "buy", "qty": 100, "how": "close", "at": S("151915"), "st": "done", "px": 4000, "filled": 100}
        m.step(book, S("152500"))                                          # 주문기를 늦게 켰다: 장부가 이미 끝낸 종가 매수는 내지 않는다
        self.assertEqual(self.sends("buy"), [("buy", G, 747, 4015)])
        self.assertEqual(m.s["orders"]["gen|%s:night:buy" % DAY]["st"], "skip")

    def test_plan_reads_book_without_network(self):
        b = self.book()
        self.go(b)
        self.assertTrue(any("지정가" in x for x in MK.plan(self.out)))


class Shapes(unittest.TestCase):
    """서버 답의 모양 · 붙는 길."""

    def test_order_fill_after_cancel_with_zero_left(self):
        rows = [{"ord_no": "7", "cntr_pric": "4010", "cntr_qty": "1000", "oso_qty": "0"}]   # 2,490주 가운데 1,000주만 차고 거뒀다
        self.assertEqual(MK.order_fill(rows, "7", 2490), (1000, 4010.0))

    def test_holdings_rows_of_one_code_are_summed(self):
        c = Client()
        c.answers["kt00018"] = {"acnt_evlt_remn_indv_tot": [{"stk_cd": "A" + G, "rmnd_qty": "000000000100"}, {"stk_cd": "A" + G, "rmnd_qty": "50"}, {"stk_cd": "A" + P, "rmnd_qty": "7"}]}
        self.assertEqual(broker(c).holdings(), {G: 150, P: 7})

    def test_list_queries_follow_next_pages(self):
        c = Client()
        c.answers["ka10076"] = [Resp({"cntr": [{"ord_no": "1"}]}, key="K1"), Resp({"cntr": [{"ord_no": "2"}]})]
        self.assertEqual([r["ord_no"] for r in broker(c).fills(P)], ["1", "2"])
        self.assertEqual(c.heads, [None, {"cont-yn": "Y", "next-key": "K1"}])

    def test_rate_limit_is_sent_again_inside_the_broker(self):
        c = Client()
        c.answers["kt10001"] = [RateLimitError("1700"), {"ord_no": "0000009"}]
        b = broker(c)
        self.assertEqual(b.sell(G, 10), "0000009")                         # 요청 한도는 서버가 받지 않은 것: 간격을 두고 다시 보낸다
        self.assertEqual(len(c.sent), 2)
        c.answers["kt10001"] = [RateLimitError("1700")] * 3
        with self.assertRaises(RateLimitError):
            b.sell(G, 10)
        self.assertEqual(len(c.sent), 5)                                   # 세 번까지만

    def test_error_kinds(self):
        self.assertEqual([MK.kind(e) for e in (ModeMismatchError("x"), RateLimitError("x"), APIError("x"), TimeoutError("x"), ValueError("x"))], ["mode", "busy", "no", "?", "?"])

    def test_error_text_hides_long_digit_runs(self):
        self.assertNotIn(ACCT, MK.errtxt(APIError("계좌 %s 주문 거부 [20]" % ACCT)))
        self.assertIn("[20]", MK.errtxt(APIError("계좌 %s 주문 거부 [20]" % ACCT)))

    def _fake_sdk(self, profiles, describe, client):
        import sys
        import types
        k, core, auth = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.core"), types.ModuleType("kiwoom.core.auth")
        k.load_profiles = lambda: {a: types.SimpleNamespace(mode=m) for a, m in profiles.items()}
        k.describe_selection = describe
        k.get_client = lambda profile=None: client
        auth.get_base_url = lambda mode: MK.MOCK_URL if mode == "demo" else "https://example.invalid"
        k.core, core.auth = core, auth
        old = {n: sys.modules.get(n) for n in ("kiwoom", "kiwoom.core", "kiwoom.core.auth")}
        sys.modules.update({"kiwoom": k, "kiwoom.core": core, "kiwoom.core.auth": auth})

        def undo():
            for n, v in old.items():
                if v is None:
                    sys.modules.pop(n, None)
                else:
                    sys.modules[n] = v
        self.addCleanup(undo)

    def test_connect_uses_only_the_demo_registration(self):
        import types
        asked = []
        self._fake_sdk({"a": "real", "m": "demo"}, lambda profile=None: asked.append(profile) or types.SimpleNamespace(mode="demo"), Client("demo"))
        self.assertIsInstance(MK.connect({}), MK.Broker)
        self.assertEqual(asked, ["m"])                                     # 모의 등록의 이름으로만 묻는다(지금 고른 등록이 무엇이든)

    def test_connect_refuses_when_the_client_turns_out_real(self):
        import types
        self._fake_sdk({"m": "demo"}, lambda profile=None: types.SimpleNamespace(mode="demo"), Client("real"))
        with self.assertRaises(MK.NotDemo):
            MK.connect({})

    def test_connect_refuses_when_the_selection_is_not_demo(self):
        import types
        self._fake_sdk({"m": "demo"}, lambda profile=None: types.SimpleNamespace(mode="real"), Client("demo"))
        with self.assertRaises(MK.NotDemo):
            MK.connect({})

    def test_connect_turns_sdk_errors_into_notdemo(self):
        def boom(profile=None):
            raise ValueError("KIWOOM_MODE=real 과 등록의 mode가 다름")
        self._fake_sdk({"m": "demo"}, boom, Client("demo"))
        with self.assertRaises(MK.NotDemo):                                # 끝난 값 3으로 끝나게(스크립트가 다시 띄우지 않는다)
            MK.connect({})


class KeyFile(unittest.TestCase):
    """키 저장소가 없는 서버: 모의 전용 키 파일로 뜨는 길(MOCK_KEYS=env). 실전 키 이름이 보이면 뜨지 않는다. 값은 읽지도 찍지도 않는다."""

    GOOD = {"MOCK_KEYS": "env", "KIWOOM_MODE": "demo", "APP_KEY_MOCK": "km-1111", "APP_SECRET_MOCK": "sm-2222"}

    def sdk(self, describe=None, client=None, get=None):
        """가짜 SDK. 부른 것을 self.asked에 적는다. 등록(프로필)을 읽으면 그것도 적힌다."""
        import sys
        import types
        self.asked = []
        k, core, auth = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.core"), types.ModuleType("kiwoom.core.auth")
        k.load_profiles = lambda: self.asked.append(("profiles",)) or {"r": types.SimpleNamespace(mode="real"), "m": types.SimpleNamespace(mode="demo")}
        k.describe_selection = describe or (lambda mode=None, *, profile=None: self.asked.append(("describe", mode, profile)) or types.SimpleNamespace(mode="demo", uses_profile=False))
        k.get_client = get or (lambda mode=None, *, profile=None: self.asked.append(("client", mode, profile)) or (client or Client("demo")))
        auth.get_base_url = lambda mode: MK.MOCK_URL if mode == "demo" else "https://example.invalid"
        k.core, core.auth = core, auth
        old = {n: sys.modules.get(n) for n in ("kiwoom", "kiwoom.core", "kiwoom.core.auth")}
        sys.modules.update({"kiwoom": k, "kiwoom.core": core, "kiwoom.core.auth": auth})

        def undo():
            for n, v in old.items():
                if v is None:
                    sys.modules.pop(n, None)
                else:
                    sys.modules[n] = v
        self.addCleanup(undo)

    def test_connects_as_demo_without_touching_registrations(self):
        self.sdk()
        self.assertIsInstance(MK.connect(dict(self.GOOD)), MK.Broker)
        self.assertEqual(self.asked, [("describe", "demo", None), ("client", "demo", None)])   # mode를 demo로 못박고, 등록(프로필)은 읽지도 고르지도 않는다

    def test_refuses_before_the_sdk_when_real_key_names_are_present(self):
        for name in ("APP_KEY", "APP_SECRET"):
            self.sdk()
            with self.assertRaises(MK.NotDemo) as c:
                MK.connect(dict(self.GOOD, **{name: "real-9999"}))
            self.assertEqual(self.asked, [], name)                         # SDK를 부르기 전에 그만둔다
            self.assertNotIn("real-9999", str(c.exception))                # 값은 글에 넣지 않는다
            self.assertIn("실전 키 이름", str(c.exception))

    def test_refuses_when_the_file_is_not_a_demo_file(self):
        bad = [dict(self.GOOD, KIWOOM_MODE="real"), dict(self.GOOD, KIWOOM_MODE=""), dict(self.GOOD, KIWOOM_MODE="DEMO"), dict(self.GOOD, KIWOOM_MODE=" demo"),
               dict(self.GOOD, APP_KEY_MOCK=""), dict(self.GOOD, APP_SECRET_MOCK=""), {k: v for k, v in self.GOOD.items() if k != "APP_KEY_MOCK"},
               {k: v for k, v in self.GOOD.items() if k != "KIWOOM_MODE"}, dict(self.GOOD, KIWOOM_PROFILE="m"), dict(self.GOOD, MOCK_PROFILE="m")]
        for env in bad:
            self.sdk()
            with self.assertRaises(MK.NotDemo) as c:
                MK.connect(env)
            self.assertEqual(self.asked, [], env)
            for secret in ("km-1111", "sm-2222"):
                self.assertNotIn(secret, str(c.exception))

    def test_refuses_when_the_sdk_resolves_something_else(self):
        import types
        for sel in (types.SimpleNamespace(mode="real", uses_profile=False), types.SimpleNamespace(mode="demo", uses_profile=True)):
            self.sdk(describe=lambda mode=None, *, profile=None, sel=sel: sel)
            with self.assertRaises(MK.NotDemo):
                MK.connect(dict(self.GOOD))
            self.assertEqual(self.asked, [])                               # 클라이언트를 만들기 전에 그만둔다

    def test_refuses_when_the_client_turns_out_real(self):
        c = Client("real")
        self.sdk(client=c)
        with self.assertRaises(MK.NotDemo):
            MK.connect(dict(self.GOOD))
        self.assertEqual(c.sent, [])

    def test_sdk_errors_become_notdemo_without_values(self):
        def boom(mode=None, *, profile=None):
            raise RuntimeError("km-1111 자격 증명을 찾지 못함")
        self.sdk(get=boom)
        with self.assertRaises(MK.NotDemo) as c:                           # 끝난 값 3으로 끝나게(스크립트가 다시 띄우지 않는다)
            MK.connect(dict(self.GOOD))
        self.assertNotIn("km-1111", str(c.exception))                      # SDK 오류의 글은 옮기지 않는다(이름만)

    def test_without_the_switch_the_registration_path_is_unchanged(self):
        env = {k: v for k, v in self.GOOD.items() if k != "MOCK_KEYS"}
        for e in (env, dict(env, MOCK_KEYS="1"), dict(env, MOCK_KEYS="ENV"), dict(env, APP_KEY="real-9999")):
            self.sdk()
            self.assertIsInstance(MK.connect(e), MK.Broker)
            self.assertEqual(self.asked, [("profiles",), ("describe", None, "m"), ("client", None, "m")], e)   # 키체인의 모의 등록 이름으로만
        self.assertEqual(MK.env_keys({}), (False, None))
        self.assertEqual(MK.env_keys(dict(self.GOOD)), (True, None))

    def test_no_real_key_name_is_ever_read_by_the_env_path(self):
        src = open(MK.__file__, encoding="utf-8").read()
        self.assertEqual(MK.ENV_DEMO, ("APP_KEY_MOCK", "APP_SECRET_MOCK"))
        self.assertNotIn('get_client("real"', src)
        self.assertNotIn("get_client('real'", src)
        self.assertNotIn('describe_selection("real"', src)

    # ---- 키 파일을 읽는 스크립트(live/mock_env.sh)
    def load(self, text=None, mode=0o600, pre=None, name="kiwoom_demo.env"):
        """임시 폴더의 키 파일로 mock_env를 돌려 (돌려준 값, 그 뒤의 환경 {이름: 값}, 까닭)을 낸다."""
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        path = os.path.join(t.name, name)
        if text is not None:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            os.chmod(path, mode)
        env = dict({"PATH": "/usr/bin:/bin", "HOME": t.name, "MOCK_ENV_FILE": path}, **(pre or {}))
        r = subprocess.run(["bash", "-c", '. live/mock_env.sh; mock_env; rc=$?; echo "rc=$rc"; echo "why=$MOCK_ENV_WHY"; env'], cwd=root, env=env, capture_output=True)
        out = dict(line.split("=", 1) for line in r.stdout.decode("utf-8").split("\n") if "=" in line)   # text=True · splitlines는 줄 끝의 CR을 가린다
        return int(out["rc"]), out, out.get("why", "")

    FILE = "# 모의 전용\nKIWOOM_MODE=demo\nAPP_KEY_MOCK=km-1111\nAPP_SECRET_MOCK=sm=22=22\nOTHER=1\n"
    REAL = {"APP_KEY": "real-9999", "APP_SECRET": "real-8888", "KIWOOM_PROFILE": "r", "KIWOOM_MODE": "real", "KIWOOM_ACCESS_TOKEN": "tok"}

    def test_loader_without_a_file_touches_nothing(self):
        rc, env, _ = self.load(pre=dict(self.REAL))
        self.assertEqual(rc, 0)
        self.assertNotIn("MOCK_KEYS", env)                                 # 맥: 키체인의 모의 등록으로 뜬다
        self.assertEqual({k: env.get(k) for k in self.REAL}, self.REAL)

    def test_loader_exports_only_the_demo_names_and_drops_the_real_ones(self):
        rc, env, _ = self.load(self.FILE, pre=dict(self.REAL))
        self.assertEqual(rc, 0)
        self.assertEqual((env["MOCK_KEYS"], env["KIWOOM_MODE"], env["APP_KEY_MOCK"], env["APP_SECRET_MOCK"]), ("env", "demo", "km-1111", "sm=22=22"))
        for k in ("APP_KEY", "APP_SECRET", "KIWOOM_PROFILE", "KIWOOM_ACCESS_TOKEN", "OTHER"):
            self.assertNotIn(k, env)                                       # 실전 키 이름 · 등록 이름 · 파일의 다른 줄은 넘어가지 않는다
        self.assertEqual(MK.env_keys(env), (True, None))                   # 주문기가 받아들이는 꼴이다

    def test_loader_handles_crlf_and_a_missing_last_newline(self):
        rc, env, _ = self.load("KIWOOM_MODE=demo\r\nAPP_KEY_MOCK=km-1111\r\nAPP_SECRET_MOCK=sm-2222")
        self.assertEqual((rc, env["KIWOOM_MODE"], env["APP_KEY_MOCK"], env["APP_SECRET_MOCK"]), (0, "demo", "km-1111", "sm-2222"))

    def test_loader_refuses_a_file_others_can_read(self):
        for mode in (0o644, 0o640, 0o604, 0o660):
            rc, env, why = self.load(self.FILE, mode=mode, pre=dict(self.REAL))
            self.assertEqual(rc, 3, oct(mode))
            self.assertIn("chmod 600", why)
            for k in ("MOCK_KEYS", "APP_KEY_MOCK", "APP_SECRET_MOCK", "APP_KEY", "APP_SECRET"):
                self.assertNotIn(k, env, oct(mode))                        # 아무 키도 내보내지 않는다

    def test_loader_refuses_a_file_with_real_key_names(self):
        for line in ("APP_KEY=real-9999", "APP_SECRET=real-8888", "export APP_KEY=real-9999", "  APP_KEY = real-9999"):
            rc, env, why = self.load(self.FILE + line + "\n")
            self.assertEqual(rc, 3, line)
            self.assertIn("실전 키 이름", why)
            self.assertNotIn("real-", why)
            for k in ("MOCK_KEYS", "APP_KEY_MOCK", "APP_SECRET_MOCK", "APP_KEY", "APP_SECRET"):
                self.assertNotIn(k, env, line)

    def test_loader_output_is_refused_by_the_sender_when_incomplete(self):
        rc, env, _ = self.load("KIWOOM_MODE=real\nAPP_KEY_MOCK=km-1111\nAPP_SECRET_MOCK=sm-2222\n")
        self.assertEqual(rc, 0)
        self.assertIsNotNone(MK.env_keys(env)[1])                          # 파일이 demo가 아니면 주문기가 뜨지 않는다
        rc, env, _ = self.load("KIWOOM_MODE=demo\nAPP_KEY_MOCK =km-1111\nAPP_SECRET_MOCK=sm-2222\n")
        self.assertIsNotNone(MK.env_keys(env)[1])                          # 등호 앞의 빈칸: 그 줄은 읽히지 않는다 → 뜨지 않는다

    def test_launchers_load_the_key_file_before_starting(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        run = open(os.path.join(root, "live", "run_mock.sh"), encoding="utf-8").read()
        a, b, c = run.index(". live/mock_env.sh"), run.index("mock_env || {"), run.index("uvx --from kwcli python -m live.mock run")
        self.assertLess(a, b)
        self.assertLess(b, c)                                              # 주문기를 띄우기 전에 읽고, 잘못된 파일이면 띄우지 않는다
        self.assertIn("exit 3", run[b:run.index("\n", b)])
        self.assertNotRegex(run, r"kiwoom\.env\b")                         # 실전 키 파일은 읽지 않는다
        hand = open(os.path.join(root, "cloud", "mock.sh"), encoding="utf-8").read()
        a, b, c = hand.index(". live/mock_env.sh"), hand.index("mock_env || {"), hand.index("exec uvx --from kwcli python -m live.mock")
        self.assertLess(a, b)
        self.assertLess(b, c)
        self.assertIn('[ "${MOCK_KEYS:-}" = env ] || {', hand)             # 서버용 손 명령은 키 파일이 없으면 돌지 않는다
        self.assertNotRegex(hand.replace("kiwoom_demo.env", ""), r"kiwoom\.env\b")


class Loop(Base):
    """run 명령의 도는 틀: 시계를 손으로 돌리며 하루를 끝까지."""

    def test_whole_day_through_run(self):
        b = self.book()
        clock = [S("084000")]
        plan = [(S("090031"), lambda: self.go(b)),                         # 판정 '산다' → 장부가 산다
                (S("090034"), lambda: [self.f.fill(n, px=self.f.ask[o["code"]]) for n, o in self.f.orders.items() if o["side"] == "buy" and not o["filled"]]),
                (S("152000"), lambda: b.on_clock(S("152000"))),            # 장부가 종가 단일가 매도를 만든다
                (S("152002"), lambda: None),                               # 주문기는 15:20:01 뒤에 낸다(시험 시계가 이 때를 지나가게)
                (S("153005"), lambda: [self.f.fill(n, px=4100 if o["code"] == G else 12100) for n, o in self.f.orders.items() if o["side"] == "sell" and not o["filled"]]),
                (S("153010"), lambda: (b.on_close(G, S("153010"), 4100), b.on_close(P, S("153012"), 12100), b.finish()))]

        def sleep(sec):
            nxt = min([t for t, _ in plan if t > clock[0]] + [clock[0] + 600])   # 할 일이 없으면 10분씩 건너뛴다
            clock[0] = min(clock[0] + 0.5, nxt) if any(abs(t - clock[0]) < 3 for t, _ in plan) else nxt
            while plan and plan[0][0] <= clock[0]:
                plan.pop(0)[1]()

        old = MK.OUT, MK.connect, MK.now_sec, MK.time.sleep, MK.time.strftime, MK._notify
        MK.OUT, MK.connect, MK.now_sec, MK.time.sleep, MK.time.strftime, MK._notify = self.out, (lambda: self.f), (lambda: clock[0]), sleep, (lambda fmt: DAY), (lambda: None)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as said:
                MK.main(["run", "--acc", "gen,pen"])
        finally:
            MK.OUT, MK.connect, MK.now_sec, MK.time.sleep, MK.time.strftime, MK._notify = old
        st = json.load(open(os.path.join(self.out, "mock_state.json"), encoding="utf-8"))
        self.assertEqual(st["pos"], {G: 0, P: 0})
        self.assertEqual(sorted(r["st"] for r in st["orders"].values()), ["filled"] * 4)
        ev = [x["ev"] for x in self.journal()]
        self.assertEqual((ev[0], ev[-1], ev.count("send"), ev.count("fill")), ("start", "end", 4, 4))
        self.assertNotIn("alert", ev)
        self.assertNotIn("error", ev)
        self.assertIn("장부 4,005원보다 +0.000% 같음", said.getvalue())

    def test_run_refuses_without_demo_registration(self):
        def no():
            raise MK.NotDemo("모의투자 등록이 없음")
        old = MK.OUT, MK.connect, MK._notify
        MK.OUT, MK.connect, MK._notify = self.out, no, (lambda: None)
        try:
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                MK.main(["run"])
        finally:
            MK.OUT, MK.connect, MK._notify = old
        self.assertEqual(e.exception.code, 3)
        self.assertFalse(os.path.exists(os.path.join(self.out, "mock_state.json")))

    def test_run_refuses_a_mistyped_account(self):
        old = MK.OUT, MK.connect
        MK.OUT, MK.connect = self.out, (lambda: self.fail("붙지 않아야 한다"))
        try:
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                MK.main(["run", "--acc", "gne"])
        finally:
            MK.OUT, MK.connect = old
        self.assertEqual(e.exception.code, 2)                              # 계좌 0개로 하루를 헛돌지 않는다


if __name__ == "__main__":
    unittest.main()
