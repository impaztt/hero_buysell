"""그림자 매매의 실시간 쪽(2026-12-22 고침): 죽은 연결 알아채기 · 다시 붙는 간격 · 지수 시가 기다리기 · 한 시간 늦은 장 · 늦게 붙은 날. 가짜 연결로만 본다(키움에 붙지 않음)."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from live import shadow as SH

S = SH.sec


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **k):
        self.rows.append((t, kind, k))

    def kinds(self, k):
        return [r for r in self.rows if r[1] == k]


class _Dec:
    """판정 서버 흉내: ready · 간격 · 판정을 마음대로"""
    latency, mode = 0, "fast"

    def __init__(self, gz=0.0, go=False, ready=True):
        self.gz, self.go, self.ready, self.asked, self.wrong = gz, go, {"ready": ready}, [], []

    def ok(self):
        return self.ready["ready"]

    def gap_z(self, day, opens):
        return self.gz, {"a": 0.58, "g": 0.5}

    def prev_wrong(self, day, prev):
        return self.wrong

    def decide(self, day, opens, idx=None):
        self.asked.append(dict(idx or {}))
        return {"day": day, "go": self.go, "pup2": 0.6 if self.go else 0.4, "gz": self.gz, "a": 0.58, "g": 0.5, "reason": "시험", "source": "fast"}


def tick(c, hhmmss, px, op=None):
    return SH.Tick(c, S(hhmmss), px, 10, px + 5, px, None, op)


class Day:
    """now_sec을 손으로 움직이며 ShadowDay에 흘려 넣는다"""

    def __init__(self, dec, day="20261215", live=True, naver=None):
        self.log, self.now = _Log(), S("085900")
        self.p = [mock.patch.object(SH, "now_sec", lambda: self.now), mock.patch.object(SH, "naver_index_open", naver or (lambda d, n: None))]
        for x in self.p:
            x.start()
        self.d = SH.ShadowDay(day, [("233740", 1.0)], [], dec, SH.Guard({}), self.log, live=live)

    def at(self, hhmmss, *xs):
        self.now = S(hhmmss)
        for x in xs or [("idle", self.now)]:
            self.d.feed(x)

    def close(self):
        for x in self.p:
            x.stop()


class Decide(unittest.TestCase):
    def run_day(self, *a, **k):
        d = Day(*a, **k)
        self.addCleanup(d.close)
        return d

    def opens(self, d, t="090005", px=(4700.0, 56000.0)):
        d.at(t, tick("122630", t, px[1], px[1]), tick("233740", t, px[0], px[0]))

    def test_waits_for_index_until_90040(self):
        """두 ETF가 9:00:05에 열려도 지수(9:00:30)를 기다린다. 전에는 8초 뒤 포기하고 쉬었다"""
        d = self.run_day(_Dec(go=True))
        self.opens(d)
        d.at("090020")
        self.assertIsNone(d.d.decision)
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        self.assertTrue(d.d.decision["go"])
        self.assertEqual(d.d.t_dec, S("090030"))

    def test_naver_is_asked_again(self):
        n = []
        d = self.run_day(_Dec(), naver=lambda day, name: n.append(name) or (100.0 if len(n) > 4 else None))
        self.opens(d)
        d.at("090039")
        self.assertEqual(n, [])
        for t in ("090040", "090042", "090045", "090050", "090055"):
            d.at(t)
        self.assertIsNotNone(d.d.decision)
        self.assertNotIn("failed", d.d.decision)

    def test_gives_up_as_failed_not_as_rest(self):
        d = self.run_day(_Dec())
        self.opens(d)
        d.at("090100")
        self.assertIsNone(d.d.decision)
        d.at("090206")
        self.assertTrue(d.d.decision["failed"])
        self.assertFalse(d.d.decision["go"])

    def test_big_gap_decides_without_index(self):
        d = self.run_day(_Dec(gz=0.7))
        self.opens(d)
        self.assertTrue(d.d.decision["go"])
        self.assertEqual(d.d.decision["source"], "gap")
        d.at("090006", tick("233740", "090006", 4705.0, 4700.0), tick("233740", "090007", 4705.0, 4700.0))
        self.assertGreater(d.d.pos["233740"]["qty"], 0)

    def test_old_data_never_buys(self):
        """전날 종가가 키움과 다르면 간격이 커 보여도 쉰다(2026-12-22 점검: 어제 줄이 빠지면 12-22에 샀을 것이다, 그날 −5.5%)"""
        dec = _Dec(gz=0.7, go=True)
        dec.wrong = ["233740 전날 종가: 자료 4560 · 키움 4745"]
        d = self.run_day(dec)
        self.opens(d)
        self.assertFalse(d.d.decision["go"])
        self.assertTrue(d.d.decision["failed"])
        self.assertTrue(d.log.kinds("alert"))

    def test_index_only_is_told(self):
        d = self.run_day(_Dec())
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0, 759.0), ("idle", S("090030")))
        self.assertFalse(d.log.kinds("alert"))
        d.at("090131")
        d.at("090140")
        self.assertEqual(len(d.log.kinds("alert")), 1)

    def test_server_comes_back_after_open(self):
        dec = _Dec(go=True, ready=False)
        d = self.run_day(dec)
        self.opens(d)
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        self.assertIsNone(d.d.decision)
        dec.ready = {"ready": True}
        d.at("090050")
        self.assertTrue(d.d.decision["go"])

    def test_late_attach_uses_open_field_and_does_not_buy(self):
        """10:02에 처음 붙은 보통 날: 그때 값이 아니라 시가 칸을 쓰고, 한 시간 늦은 장으로 보지 않고, 사지 않는다"""
        d = self.run_day(_Dec(gz=0.7))
        d.at("100200", tick("122630", "100200", 55000.0, 56000.0), tick("233740", "100200", 4300.0, 4500.0), tick("233740", "100201", 4300.0, 4500.0))
        d.at("100203", tick("233740", "100203", 4300.0, 4500.0))
        self.assertEqual(d.d.opens["233740"], (S("090000"), 4500.0))
        self.assertEqual((d.d.off, d.d.off_c), (0, 0))
        self.assertTrue(d.log.kinds("late_start"))
        self.assertEqual(d.d.pos["233740"]["qty"], 0)

    def test_attach_two_minutes_late_uses_open_field(self):
        d = self.run_day(_Dec())
        self.opens(d, "090200", (4650.0, 55900.0))
        self.assertEqual(d.d.opens["233740"][1], 4650.0)
        d2 = self.run_day(_Dec())
        d2.at("090200", tick("233740", "090200", 4650.0, 4700.0))
        self.assertEqual(d2.d.opens["233740"], (S("090000"), 4700.0))

    def test_quote_after_decision_is_kept_on_rest_days(self):
        d = self.run_day(_Dec())
        self.opens(d)
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        d.at("090031", tick("233740", "090031", 4710.0, 4700.0))
        self.assertEqual(d.d.alt["dec"]["233740"][1], 4715.0)


class PrevClose(unittest.TestCase):
    """전날 종가: 키움 실시간의 지금 값 − 전일대비(2026-12-22 원본의 값)"""

    def dec(self, close):
        d = SH.Decider.__new__(SH.Decider)
        d.mode, d.proc, d.behind = "fast", None, None
        d.D = {"233740": {"20261218": (1.0, 1.0, 1.0, 4560.0), "20261221": (1.0, 1.0, 1.0, close)}, "122630": {}}
        d.ready = {"ready": True, "base": {"kq": ["20261221", 759.19]}, "tail": {"233740": {"20261221": [4700.0, 4800.0, 4600.0, 4745.0]}}}
        return d

    def test_parse(self):
        m = {"trnm": "REAL", "data": [{"type": "0B", "item": "233740", "values": {"20": "090027", "10": "-4730", "11": "-15", "16": "-4730"}},
                                      {"type": "0J", "item": "101", "values": {"20": "090030", "10": "+759.56", "11": "+0.37", "16": "+759.56"}},
                                      {"type": "0J", "item": "001", "values": {"20": "090030", "10": "5290", "16": "5290"}}]}
        a, b, c = SH.parse_real(m, {"233740"})
        self.assertEqual((a.pc, b[5], c[5]), (4745.0, 759.19, None))

    def test_wrong(self):
        self.assertEqual(self.dec(4745.0).prev_wrong("20261222", {"233740": 4745.0, "kq": 759.19, "ks": 5290.0, "229200": 1.0}), [])
        self.assertEqual(len(self.dec(4745.0).prev_wrong("20261222", {"kq": 750.0})), 1)
        self.assertEqual(len(self.dec(4600.0).prev_wrong("20261222", {"233740": 4745.0})), 1)

    def test_fresh_rows_cover_a_missed_daily(self):
        d = self.dec(4745.0)
        del d.D["233740"]["20261221"]
        d._merge()
        self.assertIn("daily.sh", d.behind)
        self.assertEqual(d.D["233740"]["20261221"][3], 4745.0)

    def test_dead_server_is_not_ok(self):
        d = self.dec(4745.0)
        d.proc = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.assertTrue(d.ok())
        d.proc.kill()
        d.proc.wait()
        self.assertFalse(d.ok())
        p, why = d._fast("20261222", {})
        self.assertIsNone(p)
        self.assertIn("답하지 않음", why)
        d.proc.stdout.close()

    def test_restart_is_not_ok_until_ready(self):
        """다시 띄우는 동안 옛 '준비됨'이 남으면 새 서버의 준비 줄을 판정 답으로 읽는다(2026-12-23 점검에서 재현)."""
        d = self.dec(4745.0)
        seen = []
        alive = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.addCleanup(lambda: (alive.kill(), alive.wait(), alive.stdout.close()))

        def line(wait):
            seen.append(d.ok())                                    # 새 서버는 떴고 준비 줄은 아직 읽기 전
            return '{"ready": true}'
        d._line, d._merge = line, lambda: None
        with tempfile.TemporaryDirectory() as out, mock.patch.object(SH, "OUT", out), mock.patch.object(SH.subprocess, "Popen", lambda *a, **k: alive):
            open(os.path.join(out, "fastpup_20261222.pkl"), "w").close()
            d._start("20261222")
        self.assertEqual(seen, [False])
        self.assertTrue(d.ok())


class Ledger(unittest.TestCase):
    """가상 계좌 장부(live/book.py)를 붙였을 때. 장부는 주문을 내지 않고 '했다면'만 적는다"""

    def run_day(self, *a, **k):
        d = Day(*a, **k)
        self.addCleanup(d.close)
        return d

    def go_day(self, d):
        d.at("090005", tick("122630", "090005", 56000.0, 56000.0), tick("233740", "090005", 4700.0, 4700.0))
        d.at("090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))

    def test_book_error_does_not_stop_the_shadow(self):
        class Broken:
            off = off_c = 0

            def __getattr__(self, name):
                def f(*a, **k):
                    raise ValueError("장부 고장")
                return f
        d = self.run_day(_Dec(go=True))
        d.d.book = Broken()
        self.go_day(d)
        self.assertTrue(d.d.decision["go"])                            # 판정은 그대로 난다
        self.assertIsNone(d.d.book)                                    # 장부만 꺼진다
        self.assertEqual(len([r for r in d.log.kinds("alert") if "장부 오류" in r[2]["msg"]]), 1)
        d.at("090040", tick("233740", "090040", 4705.0))               # 그 뒤에도 체결을 받는다
        self.assertEqual(d.d.lastp["233740"], 4705.0)

    def test_book_buys_after_decision_and_sells_at_close(self):
        from live import book as BK
        d = self.run_day(_Dec(go=True))
        d.d.book = BK.Book(None, "20261215", 10_000_000, weight=lambda c: 1.0, note=lambda kind, t, **kw: d.log.w(t, kind, **kw))
        self.go_day(d)
        d.at("090031", tick("233740", "090031", 4700.0))               # 판정 뒤 첫 체결: 매도호가 4,705원에 산다
        g = d.d.book.s["acc"]["gen"]
        self.assertEqual(g["legs"]["day"]["qty"], int(10_000_000 // (4705 * 1.00015)))
        d.at("110000", tick("233740", "110000", 4750.0))
        d.at("152001")                                                 # 시계: 종가 단일가 매도를 적는다
        self.assertEqual([o["how"] for o in g["orders"].values() if o["side"] == "sell"], ["close"])
        d.at("153010", tick("233740", "153010", 4800.0))               # 종가 단일가
        self.assertEqual(g["legs"], {})
        self.assertEqual(round(g["cash"]), round(10_000_000 - 2125 * 4705 * 1.00015 + 2125 * 4800 * 0.99985))
        self.assertEqual(len(d.log.kinds("book_fill")), 2)
        self.assertFalse(any(r[2].get("sent") for r in d.log.kinds("book_order")))   # 어떤 주문도 나가지 않는다

    def test_no_book_changes_nothing(self):
        d = self.run_day(_Dec(go=True))
        self.go_day(d)
        self.assertIsNone(d.d.book)
        self.assertEqual(d.log.kinds("book_order"), [])


class Session(unittest.TestCase):
    def test_shift(self):
        self.assertEqual(SH.session_shift("20270104", "20261230"), (3600, 0))
        self.assertEqual(SH.session_shift("20261119", "20261118"), (3600, 3600))
        self.assertEqual(SH.session_shift("20261223", "20261222"), (0, 0))

    def test_new_year_closes_at_1530(self):
        with mock.patch.object(SH, "daily_of", lambda c: {"202612%02d" % i: (4700.0, 4800.0, 4600.0, 4700.0) for i in range(21, 31)}):
            d = Day(_Dec(), day="20270104")
        self.addCleanup(d.close)
        d.at("100010", tick("122630", "100010", 56000.0, 56000.0), tick("233740", "100010", 4700.0, 4700.0))
        self.assertEqual((d.d.off, d.d.close_start()), (3600, S("152000")))
        d.at("153010", tick("233740", "153010", 4800.0, 4700.0))
        self.assertEqual(d.d.closing["233740"][1], 4800.0)


class Wait(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(SH.quiet_limit(S("110000"), True), 25)
        self.assertEqual(SH.quiet_limit(S("110000"), False), 300)
        self.assertEqual(SH.quiet_limit(S("085500"), True), 300)
        self.assertEqual(SH.quiet_limit(S("093000"), True, (3600, 0)), 300)
        self.assertEqual(SH.retry_wait(S("090010"), 3), 2)
        self.assertEqual(SH.retry_wait(S("151900"), 4), 2)
        self.assertEqual(SH.retry_wait(S("110000"), 1), 5)
        self.assertEqual(SH.retry_wait(S("110000"), 30), 60)


class DeadLink(unittest.TestCase):
    """받다가 조용해진 연결을 끊고 다시 붙는다. 다시 붙은 뒤에는 기다리는 시간이 처음으로 돌아간다"""

    def test_registration_refused_is_sent_again(self):
        """등록이 거절되면(짧은 시간에 여러 건) 쉬었다가 모두 다시 보낸다. 뒤늦은 등록은 한 바퀴에 하나씩: 예상체결가(7) → 추가 종목(6) → 장 끝 후보(5)"""
        out = []

        class WS:
            def __init__(self):
                self.q = [{"trnm": "REG", "return_code": 105110, "return_msg": "초과"}, {"trnm": "PING"}, {"trnm": "PING"}]

            async def connect(self, api_url):
                pass

            async def send(self, pk):
                out.append(pk)

            async def recv(self):
                return self.q.pop() if self.q else {"trnm": "PING"}

            async def close(self):
                pass
        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda items, ty, group_no, refresh: group_no
        real = asyncio.sleep

        async def go(path):
            async for x in SH.live_source(["233740"], ["091160", "462330"], "", path, S("235959"), []):
                if x[0] == "event" and x[1] == "reg_again":
                    return
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: S("150500")), mock.patch.object(SH.asyncio, "sleep", lambda s: real(0)), mock.patch.object(SH, "LATE_GAP", 0):
            asyncio.run(go(os.path.join(t, "rec.jsonl")))
        self.assertEqual(out, ["1", "2", "3", "4", "7", "6", "5"] * 2)

    def test_late_registrations_wait_and_expected_is_tried_once(self):
        """뒤늦은 등록은 앞 등록에서 LATE_GAP초를 띄운다. 예상체결가는 값이 한 번도 안 온 채 끊기면 그날 다시 등록하지 않는다(이 등록 탓에 끊기는 일이 되풀이되지 않게)"""
        out, conns = [], []

        class WS:
            def __init__(self):
                conns.append(self)
                self.n = 0

            async def connect(self, api_url):
                pass

            async def send(self, pk):
                out.append((len(conns), pk))

            async def recv(self):
                self.n += 1
                if len(conns) == 1 and self.n == 3:
                    raise ConnectionError("끊김")
                return {"trnm": "PING"}

            async def close(self):
                pass
        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda items, ty, group_no, refresh: group_no
        real = asyncio.sleep

        async def go(path, gap):
            n = 0
            with mock.patch.object(SH, "LATE_GAP", gap):
                async for x in SH.live_source(["233740"], ["091160", "462330"], "", path, S("235959"), []):
                    n += x[0] == "idle"
                    if n >= 12:
                        return
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: S("085500")), mock.patch.object(SH.asyncio, "sleep", lambda s: real(0)):
            asyncio.run(go(os.path.join(t, "a.jsonl"), 3600))
            self.assertEqual([g for _, g in out], ["1", "2", "3", "4"] * 2)          # 띄우는 시간이 안 지나면 뒤늦은 등록은 나가지 않는다
            del out[:], conns[:]
            asyncio.run(go(os.path.join(t, "b.jsonl"), 0))
        self.assertEqual(out, [(1, "1"), (1, "2"), (1, "3"), (1, "4"), (1, "7"), (2, "1"), (2, "2"), (2, "3"), (2, "4")])   # 08:55: 예상체결가만, 다시 붙은 뒤에는 안 보냄

    def test_index_alone_does_not_keep_the_link(self):
        """지수만 오고 종목 체결이 끊기면 끊고 다시 등록한다. 장이 아니면 그러지 않는다"""
        self.assertIsNone(SH.tick_limit(S("085959"), True))
        self.assertIsNone(SH.tick_limit(S("152500"), True))
        self.assertEqual((SH.tick_limit(S("090100"), False), SH.tick_limit(S("110000"), True)), (40, 60))
        made = []

        class WS:
            def __init__(self):
                made.append(self)

            async def connect(self, api_url):
                pass

            async def send(self, pk):
                pass

            async def recv(self):
                await asyncio.sleep(0.01)
                return {"trnm": "REAL", "data": [{"type": "0J", "item": "101", "values": {"20": "110000", "10": "760", "16": "750"}}]}

            async def close(self):
                pass
        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda *a, **kw: {}
        notes = []

        async def go(path):
            async for x in SH.live_source(["233740"], [], "", path, S("235959"), notes):
                if len(made) >= 3:
                    return
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: S("110000")), mock.patch.object(SH, "tick_limit", lambda *a: 0.05), \
                mock.patch.object(SH, "REG_GAP", 0), mock.patch.object(SH, "retry_wait", lambda *a: 0):
            asyncio.run(asyncio.wait_for(go(os.path.join(t, "rec.jsonl")), 5))
        self.assertIn("종목 체결이", notes[0])

    def test_reconnects(self):
        made = []
        msg = {"trnm": "REAL", "data": [{"type": "0J", "item": "101", "values": {"20": "110000", "10": "760", "16": "750"}}]}

        class WS:
            def __init__(self):
                self.left = 2
                made.append(self)

            async def connect(self, api_url):
                pass

            async def send(self, pk):
                pass

            async def recv(self):
                if self.left:
                    self.left -= 1
                    return msg
                await asyncio.sleep(3600)

            async def close(self):
                await asyncio.sleep(3600)                         # 죽은 연결은 닫는 인사도 오지 않는다

        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda *a, **kw: {}
        got, notes, real_wait = [], [], asyncio.wait_for

        async def fast_wait(x, timeout):
            return await real_wait(x, timeout=min(timeout, 0.02))

        async def go(path):
            async for x in SH.live_source(["233740"], [], "", path, S("235959"), notes):
                got.append(x)
                if len(made) >= 4:
                    return
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}), \
                mock.patch.object(SH, "now_sec", lambda: S("110000")), mock.patch.object(SH, "quiet_limit", lambda *a: 0.05), \
                mock.patch.object(SH, "retry_wait", lambda now, tries, shift: got.append(("tries", tries)) or 0), mock.patch.object(SH.asyncio, "wait_for", fast_wait):
            t0 = time.time()
            asyncio.run(go(os.path.join(t, "rec.jsonl")))
            rows = [json.loads(x) for x in open(os.path.join(t, "rec.jsonl"), encoding="utf-8")]
            again = list(SH.ticks_from_live(os.path.join(t, "rec.jsonl"), ["233740"]))
        self.assertLess(time.time() - t0, 10)
        self.assertGreaterEqual(len(made), 4)
        self.assertTrue(rows and all(t0 - 1 <= r["rx"] <= time.time() + 1 for r in rows))       # 원본 기록의 줄마다 이 기기가 받은 때
        self.assertEqual([{k: v for k, v in r.items() if k != "rx"} for r in rows], [msg] * len(rows))   # 그 밖은 받은 그대로
        self.assertNotIn("rx", msg)                                                              # 흘려보내는 원본은 건드리지 않는다
        self.assertEqual(again, [x for x in got if x[0] == "index"])                             # 다시 흘려도 같은 것이 나온다(rx는 읽지 않는다)
        self.assertEqual([x[1] for x in got if x[0] == "tries"], [1, 1, 1])
        self.assertIn("죽은 연결", notes[0])


if __name__ == "__main__":
    unittest.main()
