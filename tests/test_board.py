"""상황판(web/board): 기록 파일을 읽기만 해서 지금 상황을 만든다. 키움에 붙지 않는다.
받아 둔 자료 없이 돈다: 기록은 tests/board_demo.py가 진짜 가상 장부 · 모의 주문기의 Mirror를 가짜 서버로 굴려 임시 폴더에 만든다."""
import gzip
import http.client
import json
import os
import re
import stat
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from live import book as BK            # noqa: E402
from live import mock as MK            # noqa: E402
from tests import board_demo as DEMO   # noqa: E402
from tests import test_mock as TM      # noqa: E402
from web.board import server as SV     # noqa: E402
from web.board import state as ST      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G, P, DAY = "233740", "229200", DEMO.DAY
ON = lambda: {"shadow": True, "mock": True}     # noqa: E731
OFF = lambda: {"shadow": False, "mock": False}  # noqa: E731


def board(out, at, ps=ON):
    b = ST.Board(out=out, clock=lambda: at, ps=ps)
    b.tick(budget=30)
    return b


class Made(unittest.TestCase):
    """연습 자료 두 벌(장중 10:42 · 장 끝 15:40)을 한 번만 만들어 같이 쓴다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.mid, cls.end = os.path.join(cls.tmp.name, "mid"), os.path.join(cls.tmp.name, "end")
        cls.t_mid, cls.t_end = DEMO.build(cls.mid, "104200"), DEMO.build(cls.end, "154000")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


class State(Made):
    def test_holding_mid_day(self):
        s = board(self.mid, self.t_mid).state()
        self.assertEqual((s["today"], s["day"], s["phase"], s["trading"]), (DAY, DAY, "open", True))
        self.assertEqual((s["head"]["word"], s["head"]["tone"]), ("들고 있음", "buy"))
        self.assertEqual(s["warn"], [])
        self.assertEqual((s["shadow"]["word"], s["shadow"]["tone"]), ("받는 중", "ok"))
        self.assertEqual((s["decision"]["go"], s["decision"]["at"], s["decision"]["a"]), (True, "09:00:36", 0.58))
        self.assertEqual([a["k"] for a in s["acc"]], ["gen", "pen"])
        book = json.load(open(os.path.join(self.mid, "book_live.json"), encoding="utf-8"))
        for a in s["acc"]:
            raw = book["acc"][a["k"]]
            leg = raw["legs"]["day"]
            self.assertEqual((a["code"], a["legs"][0]["qty"], a["legs"][0]["leg"]), (BK.SETUPS[a["k"]]["code"], leg["qty"], "낮"))
            px = s["last"][a["code"]]["p"]                             # 지금 값으로 매긴 돈 = 현금 + 묶어 둔 돈 + 수량 × 지금 값
            self.assertEqual(a["eq"], round(raw["cash"] + raw.get("keep", 0) + leg["qty"] * px))
            self.assertAlmostEqual(a["day_won"], a["eq"] - raw["eq0"], delta=1)
            o = a["orders"][0]
            self.assertEqual((o["what"], o["side"], o["st"], o["how"], o["mock"]["word"]), ("낮 매수", "buy", "done", "바로", "체결"))
            self.assertLessEqual(a["mock"]["pos"], a["mock"]["book"])   # 모의 계좌는 장부보다 많이 들지 않는다
            self.assertEqual(a["mock"]["diff"], a["mock"]["pos"] - a["mock"]["book"])
            self.assertEqual(a["mock"]["buys"], 1)
        self.assertGreater(s["acc"][0]["orders"][0]["mock"]["gap"], 0)  # 일반 계좌의 모의 매수는 장부보다 한 칸 비싸게 체결되게 만들었다
        self.assertEqual(s["acc"][1]["orders"][0]["mock"]["gap"], 0)
        self.assertEqual(s["mock"], {"has": True, "day": DAY, "on": True, "running": True, "max_buys": MK.LIMIT["max_orders"], "stray": False})
        self.assertEqual(s["limit_pct"], BK.LIMIT["day_loss_pct"])
        self.assertEqual(sorted(s["index"]), ["kq", "ks"])

    def test_sold_after_close(self):
        s = board(self.end, self.t_end).state()
        self.assertEqual((s["phase"], s["head"]["word"], s["head"]["tone"]), ("done", "팔았음", "done"))
        self.assertEqual(s["night"]["go"], False)
        for a in s["acc"]:
            self.assertEqual(a["legs"], [])
            self.assertEqual([o["what"] for o in a["orders"]], ["낮 매수", "낮 매도"])
            self.assertEqual((a["orders"][1]["how"], a["orders"][1]["mock"]["word"]), ("종가 단일가", "체결"))
            self.assertEqual(len(a["trades"]), 1)
            self.assertEqual(a["mock"], dict(a["mock"], pos=0, book=0, diff=0))
            self.assertEqual([d[0] for d in a["days"]], [DEMO.PAST, DAY])
            self.assertEqual(a["days"][-1][1], a["eq"])                # 그날 끝 돈 = 화면의 지금 돈
            self.assertEqual(a["n_trades"], 2)
        self.assertIn("끝남", s["head"]["sub"])

    def test_feed_is_newest_first_and_names_what_happened(self):
        s = board(self.end, self.t_end).state()
        ts = [e["t"] for e in s["feed"]]
        self.assertEqual(ts, sorted(ts, reverse=True))
        text = "\n".join(e["msg"] for e in s["feed"])
        for want in ("오늘의 판정: 산다", "주문할 일: [일반] 매수", "체결(했다면): [퇴직연금] 매도", "주문 보냄: [일반] 낮 매수", "모의 체결: [퇴직연금] 낮 매도", "밤 판정: 밤에는 안 든다", "키움 실시간 연결됨"):
            self.assertIn(want, text)
        self.assertEqual({e["src"] for e in s["feed"]} - {"판정", "장부", "모의", "알림", "연결", "그림자"}, set())

    def test_prices_are_reduced_to_minutes(self):
        b = board(self.mid, self.t_mid)
        px = b.px()
        self.assertEqual(sorted(px["codes"]), sorted([G, P]))
        for c in (G, P):
            bars = px["codes"][c]["bars"]
            self.assertEqual(bars[0][0], 9 * 60)                       # 9시 0분의 시가부터
            self.assertEqual(bars[-1][0], 10 * 60 + 42)
            self.assertEqual(len(bars), 103)                           # 9:00 ~ 10:42, 분마다 하나
            self.assertEqual(bars[-1][1], b.state()["last"][c]["p"])
            self.assertEqual(px["codes"][c]["open"], b.state()["last"][c]["open"])
            self.assertTrue(px["codes"][c]["lo"] <= bars[0][1] <= px["codes"][c]["hi"])
        self.assertEqual(px["v"], b.state()["pxv"])

    def test_nothing_from_the_records_leaks_by_default(self):
        """밖으로 나가는 것은 정해 둔 칸뿐이다: 가짜 계좌번호 · 주문번호 · 기록의 해시가 없다."""
        b = board(self.end, self.t_end)
        out = json.dumps(b.state(), ensure_ascii=False) + json.dumps(b.px(), ensure_ascii=False)
        self.assertNotIn(TM.ACCT, out)
        raw = open(os.path.join(self.end, "mock_state.json"), encoding="utf-8").read()
        for no in re.findall(r'"ord_no": "(\w+)"', raw):
            self.assertNotIn('"%s"' % no, out)
        self.assertNotIn("ord_no", out)
        self.assertNotIn(self.tmp.name, out)                           # 폴더 경로도 내지 않는다

    def test_dead_shadow_in_market_hours_is_loud(self):
        s = board(self.mid, self.t_mid + 120, OFF).state()             # 숨 파일이 2분째 그대로
        self.assertEqual(s["shadow"]["tone"], "crit")
        self.assertIn("멈춤", s["shadow"]["word"])
        self.assertTrue(any("그림자 매매" in w for w in s["warn"]))
        self.assertEqual(s["mock"]["running"], False)

    def test_stop_files_are_shown(self):
        for name, word in (("STOP", "새로 사지 않는다"), ("MOCK_OFF", "모의 주문기"), ("OFF", "띄우지 않는")):
            path = os.path.join(self.mid, name)
            open(path, "w").close()
            try:
                s = board(self.mid, self.t_mid).state()
                self.assertTrue(s["flags"][name])
                self.assertTrue(any(word in w for w in s["warn"]), (name, s["warn"]))
            finally:
                os.remove(path)

    def test_more_in_mock_account_than_ledger_warns(self):
        path = os.path.join(self.mid, "mock_state.json")
        keep = open(path, encoding="utf-8").read()
        ms = json.loads(keep)
        ms["pos"][G] += 500
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(ms, f)
            s = board(self.mid, self.t_mid).state()
            self.assertEqual(s["acc"][0]["mock"]["diff"], ms["pos"][G] - s["acc"][0]["mock"]["book"])
            self.assertTrue(any("더 있음" in w for w in s["warn"]))
        finally:
            with open(path, "w", encoding="utf-8") as f:
                f.write(keep)

    def test_same_words_and_limits_as_the_sender(self):
        self.assertEqual(ST.WORD, MK.WORD)
        self.assertEqual(ST.MAX_BUYS, MK.LIMIT["max_orders"])
        self.assertEqual(ST.FEE, BK.FEE)


class Sparse(unittest.TestCase):
    """기록이 없거나 깨져 있어도 화면은 나온다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def at(self, day, hms):
        return DEMO.epoch(day, DEMO.S(hms))

    def test_empty_folder(self):
        for hms, word in (("083000", "판정 기다리는 중"), ("093000", "판정이 아직 없음")):
            s = board(self.out, self.at(DAY, hms), OFF).state()
            self.assertEqual((s["acc"], s["decision"], s["feed"]), ([], None, []))
            self.assertEqual(s["head"]["word"], word)
        self.assertEqual(board(os.path.join(self.out, "없는 폴더"), self.at(DAY, "093000"), OFF).state()["acc"], [])

    def test_holiday_and_weekend(self):
        s = board(self.out, self.at("20261227", "100000"), OFF).state()   # 일요일
        self.assertEqual((s["trading"], s["phase"], s["head"]["word"], s["shadow"]["word"]), (False, "off", "쉬는 날", "장이 쉬는 날"))
        self.assertEqual(board(self.out, self.at("20261231", "100000"), OFF).state()["trading"], False)   # 연말 휴장

    def test_late_open_day(self):
        s = board(self.out, self.at("20270104", "093000"), OFF).state()   # 새해 첫 장날은 10시에 연다
        self.assertEqual((s["hours"][0], s["phase"]), (600, "auction"))

    def test_half_written_and_garbage_files(self):
        for name, text in (("book_live.json", '{"v": 1, "day": "%s", "acc": {"gen": {"cash": 1' % DAY), ("heartbeat.json", ""), ("mock_state.json", "[1, 2"),
                           ("shadow_%s_live.jsonl" % DAY, 'not json\n{"kind": "decision", "t": "09:00:36", "go": false, "reason": "x"}\n{"kind": "decis'),
                           ("live_record_%s.jsonl" % DAY, '{"data": "x"}\n{"trnm":"REAL","data":[{"type":"0B","item":"233740","values":{"20":"bad","10":"+1"}}]}\n\xff\xfe\n'),
                           ("mock_%s.jsonl" % DAY, '{"ev": "fill"}\n[]\n"x"\n'), ("notify.jsonl", '{"at": 5}\n')):
            with open(os.path.join(self.out, name), "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(text)
        s = board(self.out, self.at(DAY, "093000"), OFF).state()
        self.assertEqual((s["head"]["word"], s["acc"]), ("쉰다", []))
        self.assertEqual(s["decision"]["reason"], "x")

    def test_odd_account_does_not_break_the_others(self):
        book = {"v": 1, "day": DAY, "cap": 10_000_000, "acc": {"gen": {"cash": 10_000_000, "keep": 0, "legs": {}, "orders": {}, "eq": [], "trades": [], "eq0": 10_000_000},
                                                             "pen": {"legs": {"day": {"qty": 1}}}, "new": {"cash": 5_000_000, "legs": {}, "orders": {}, "eq": [], "trades": []}}}
        with open(os.path.join(self.out, "book_live.json"), "w", encoding="utf-8") as f:
            json.dump(book, f)
        s = board(self.out, self.at(DAY, "093000"), OFF).state()
        self.assertEqual([(a["k"], "error" in a) for a in s["acc"]], [("gen", False), ("pen", True), ("new", False)])
        self.assertEqual((s["acc"][2]["name"], s["acc"][2]["eq"]), ("new", 5_000_000))   # 장부에 계좌가 늘면 있는 대로 보인다

    def test_falls_back_to_the_last_recorded_day(self):
        with open(os.path.join(self.out, "shadow_20261224_live.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "decision", "t": "09:00:40", "go": False, "reason": "지난 날"}) + "\n")
        s = board(self.out, self.at("20261227", "120000"), OFF).state()
        self.assertEqual((s["today"], s["day"], s["head"]["word"]), ("20261227", "20261224", "지난 기록"))
        self.assertEqual(s["decision"]["reason"], "지난 날")

    def test_test_runs_are_not_the_real_thing(self):
        with open(os.path.join(self.out, "shadow_%s_test.jsonl" % DAY), "w", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "decision", "t": "09:00:40", "go": True, "reason": "시험"}) + "\n")
        self.assertIsNone(board(self.out, self.at(DAY, "093000"), OFF).state()["decision"])

    def test_restart_pieces_are_read_together(self):
        for name, row in (("shadow_%s_live.jsonl" % DAY, {"kind": "start", "t": None}), ("shadow_%s_live_101500.jsonl" % DAY, {"kind": "decision", "t": "10:15:20", "go": True, "reason": "다시 뜬 뒤"})):
            with open(os.path.join(self.out, name), "w", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        s = board(self.out, self.at(DAY, "103000"), OFF).state()
        self.assertEqual((s["shadow"]["started"], s["decision"]["reason"]), (True, "다시 뜬 뒤"))


class Readers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "x.jsonl")

    def add(self, text, mode="a"):
        with open(self.path, mode, encoding="utf-8") as f:
            f.write(text)

    def test_tail_reads_only_whole_new_lines(self):
        t = ST.Tail(self.path)
        self.assertEqual(t.rows(), [])                                 # 파일이 아직 없다
        self.add('{"a": 1}\n{"a": 2')
        self.assertEqual(t.rows(), [{"a": 1}])                         # 쓰다 만 줄은 다음에
        self.add('}\n{"a": 3}\n')
        self.assertEqual(t.rows(), [{"a": 2}, {"a": 3}])
        self.assertEqual(t.rows(), [])

    def test_tail_starts_over_when_the_file_is_replaced_or_cut(self):
        t = ST.Tail(self.path)
        self.add('{"a": 1}\n{"a": 2}\n')
        self.assertEqual(len(t.rows()), 2)
        self.add('{"b": 1}\n', "w")                                    # 줄었다
        self.assertEqual(t.rows(), [{"b": 1}])
        os.remove(self.path)
        self.add('{"c": 1}\n{"c": 2}\n{"c": 3}\n')                     # 새 파일
        self.assertEqual(len(t.rows()), 3)

    def test_tail_catches_up_in_pieces(self):
        self.add("".join('{"i": %d}\n' % i for i in range(200)))
        t, got = ST.Tail(self.path), []
        for _ in range(100):
            got += t.rows(limit=300)
            if not t.more:
                break
        self.assertEqual([r["i"] for r in got], list(range(200)))

    def test_prices_keep_only_watched_codes(self):
        def line(typ, item, t, p, **kw):
            return json.dumps({"trnm": "REAL", "data": [{"type": typ, "item": item, "values": dict({"20": t, "10": p}, **kw)}]}) + "\n"
        self.add(line("0B", G, "090005", "+4500", **{"11": "+50", "16": "+4500"}) + line("0B", "005930", "090006", "+70000") + line("0B", G, "090030", "-4490") + line("0B", G, "090101", "+4510")
                 + line("0J", "101", "090130", "+751.20", **{"12": "+0.41"}) + line("0D", G, "090131", "+9999") + line("0B", G, "090140", "0") + line("0B", G, "", "+1"))
        both = {"trnm": "REAL", "data": [{"type": "0B", "item": "005930", "values": {"20": "090102", "10": "+70100"}}, {"type": "0B", "item": G, "values": {"20": "090102", "10": "+4510"}}]}
        self.add(json.dumps(both) + "\n")                              # 한 줄에 지켜보는 종목과 다른 종목이 같이 온 것
        p = ST.Prices(self.path, [G, P])
        p.step()
        self.assertEqual(sorted(p.bars), sorted([G, P]))
        self.assertEqual(p.bars[G], {540: 4490, 541: 4510})            # 분마다 마지막 값, 부호는 뗀다, 0과 시각 없는 줄은 버린다
        self.assertEqual((p.bars[P], p.v), ({}, 2))
        self.assertEqual((p.meta[G]["prev"], p.meta[G]["open"]), (4450, 4500))
        self.assertEqual(p.idx["kq"], {"name": "코스닥", "p": 751.2, "t": "09:01:30", "pct": 0.41})
        self.assertNotIn("005930", json.dumps(p.out()))

    def test_process_patterns(self):
        ps = lambda text: ST.procs(lambda *a, **k: type("R", (), {"returncode": 0, "stdout": text})())   # noqa: E731
        both = "  101 /usr/bin/python3 -m live.shadow live\n  102 /x/.cache/uv/python3.13 -u -m live.mock run gen\n"
        self.assertEqual(ps(both), {"shadow": True, "mock": True})
        self.assertEqual(ps("  101 python3 -m live.shadow live --test\n  102 python3 -m live.mock report\n  103 vim live/mock.py run\n"), {"shadow": False, "mock": False})
        self.assertEqual(ps("  7 bash ./live/run_shadow.sh\n  8 grep -m live.mock run\n"), {"shadow": False, "mock": False})
        def boom(*a, **k):
            raise OSError("ps 없음")
        self.assertEqual(ST.procs(boom), {"shadow": None, "mock": None})


class Http(Made):
    """서버: 읽기만, 정해 둔 주소만, 이 기기 밖에서 온 요청은 열쇠가 있어야."""

    KEY = "k" * 43

    def serve(self, key=KEY, local=True, hosts=()):
        hub = SV.Hub(board(self.mid, self.t_mid))
        hub.refresh()
        srv = SV.serve(hub, "127.0.0.1", 0, key, hosts, local)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def get(self, port, path="/", method="GET", headers=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            data = r.read()
            if r.getheader("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            return r.status, dict(r.getheaders()), data.decode("utf-8")
        finally:
            c.close()

    def test_local_routes(self):
        port = self.serve()
        st, head, body = self.get(port, "/")
        self.assertEqual((st, head["Content-Type"]), (200, "text/html; charset=utf-8"))
        self.assertIn('window.BOARD_BOOT = {"live":true', body)
        self.assertEqual((head["Cache-Control"], head["X-Frame-Options"], head["X-Content-Type-Options"]), ("no-store", "DENY", "nosniff"))
        self.assertIn("default-src 'none'", head["Content-Security-Policy"])
        st, _, body = self.get(port, "/api/state", headers={"Accept-Encoding": "gzip"})
        self.assertEqual((st, json.loads(body)["head"]["word"]), (200, "들고 있음"))
        st, _, body = self.get(port, "/api/px")
        self.assertEqual((st, sorted(json.loads(body)["codes"])), (200, sorted([G, P])))
        self.assertEqual(self.get(port, "/healthz")[::2], (200, "ok"))
        self.assertEqual(self.get(port, "/", "HEAD")[::2], (200, ""))

    def test_no_files_are_served(self):
        port = self.serve()
        for path in ("/book_live.json", "/collect/data/shadow/book_live.json", "/../book_live.json", "/api/state/../../book_live.json", "/web/board/server.py", "/.git/config", "/api", "//etc/passwd", "/%2e%2e/book_live.json"):
            self.assertEqual(self.get(port, path)[0], 404, path)

    def test_read_only(self):
        port = self.serve()
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
            st, head, _ = self.get(port, "/api/state", method, body="x=1" if method in ("POST", "PUT", "PATCH") else None)
            self.assertEqual((st, head["Allow"]), (405, "GET, HEAD"), method)

    def test_unknown_host_names_are_refused(self):
        port = self.serve(hosts=("board.internal",))
        for host, want in (("evil.example.com", 421), ("127.0.0.1.evil.example.com", 421), ("evil.example.com:%d" % port, 421), ("ts.net.evil.example.com", 421), ("box.ts.net.evil.example.com", 421), ("box.ts.net.evil.example.com:%d" % port, 421), ("", 421),
                           ("localhost:%d" % port, 200), ("127.0.0.1", 200), ("board.internal:%d" % port, 200), ("box.tail1234.ts.net", 200)):
            self.assertEqual(self.get(port, "/healthz", headers={"Host": host})[0], want, host)

    def test_outside_requests_need_the_key(self):
        for local, extra in ((False, {}), (True, {"X-Forwarded-For": "100.64.0.7"}), (True, {"Tailscale-User-Login": "someone"}), (True, {"Forwarded": "for=1.2.3.4"}), (True, {"Via": "1.1 proxy"})):
            port = self.serve(local=local)
            for path in ("/", "/api/state", "/api/px"):
                self.assertEqual(self.get(port, path, headers=extra)[0], 403, (local, extra, path))
                self.assertEqual(self.get(port, path + "?k=" + "x" * 43, headers=extra)[0], 403)
                self.assertEqual(self.get(port, path, headers=dict(extra, Cookie="hbk=" + "x" * 43))[0], 403)
            st, head, body = self.get(port, "/?k=" + self.KEY, headers=extra)
            self.assertEqual((st, head["Location"], body), (303, "./", ""))         # 열쇠를 쿠키에 담고 열쇠 없는 주소로
            self.assertIn("hbk=%s; " % self.KEY, head["Set-Cookie"])
            self.assertIn("HttpOnly", head["Set-Cookie"])
            self.assertIn("SameSite=Strict", head["Set-Cookie"])
            st, _, body = self.get(port, "/api/state", headers=dict(extra, Cookie="a=b; hbk=%s" % self.KEY))
            self.assertEqual((st, json.loads(body)["day"]), (200, DAY))
            self.assertEqual(self.get(port, "/healthz", headers=extra)[::2], (200, "ok"))   # 살아 있는지만은 열쇠 없이(자료 없음)

    def test_outside_requests_are_refused_without_any_key(self):
        port = self.serve(key=None, local=False)
        self.assertEqual(self.get(port, "/api/state")[0], 403)
        self.assertEqual(self.get(port, "/api/state?k=", headers={"Cookie": "hbk="})[0], 403)

    def test_key_redirect_never_leaves_the_site(self):
        port = self.serve(local=False)
        for path in ("//evil.example.com/", "/https://evil.example.com/", "/api/state", "/%2F%2Fevil.example.com"):
            st, head, _ = self.get(port, path + "?k=" + self.KEY)
            self.assertEqual((st, head["Location"]), (303, "./"), path)

    def test_reader_error_is_shown_not_fatal(self):
        b = board(self.mid, self.t_mid)
        hub = SV.Hub(b)
        b.tick = lambda *a, **k: (_ for _ in ()).throw(ValueError("깨진 줄"))
        hub.refresh()
        self.assertIn("ValueError", hub.state()["warn"][0])
        del b.tick
        hub.refresh()
        self.assertEqual(hub.state()["warn"], [])


class Bind(unittest.TestCase):
    def test_only_this_machine_or_private_addresses(self):
        for addr in ("127.0.0.1", "localhost", "::1"):
            self.assertTrue(SV.check_bind(addr), addr)
        for addr in ("10.0.0.5", "192.168.0.20", "172.16.3.4", "100.64.0.9", "100.101.102.103", "fd7a:115c:a1e0::1"):
            self.assertFalse(SV.check_bind(addr), addr)                # 열리지만 열쇠가 있어야 하는 주소
        for addr in ("0.0.0.0", "::", "8.8.8.8", "100.128.0.1", "2001:4860:4860::8888", "example.com", "", "0"):
            with self.assertRaises(SV.Refuse, msg=addr):
                SV.check_bind(addr)

    def test_main_refuses_before_binding(self):
        with tempfile.TemporaryDirectory() as d:
            tf = os.path.join(d, "t")
            def never(*a, **k):                                        # 여기까지 오면 안 된다(시험이 진짜로 문을 열지 않게 막아 둔다)
                raise AssertionError("거절하지 않고 띄우려 함")
            for addr, word in (("0.0.0.0", "공개 인터넷"), ("::", "공개 인터넷"), ("8.8.8.8", "공인 주소")):
                with mock.patch.object(SV, "serve", never), mock.patch.object(SV.Hub, "start", lambda self: self), TM.contextlib.redirect_stderr(TM.io.StringIO()) as err:
                    self.assertEqual(SV.main(["--bind", addr, "--dir", d, "--token-file", tf]), 2, addr)
                self.assertIn(word, err.getvalue())
                self.assertFalse(os.path.exists(tf))                   # 거절한 뒤에는 열쇠도 만들지 않는다

    def test_token_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "board_token")
            self.assertIsNone(SV.token(path, make=False))
            t = SV.token(path)
            self.assertGreaterEqual(len(t), 40)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(SV.token(path), t)                        # 다시 읽으면 같은 열쇠
            with open(path, "w") as f:
                f.write("short\n")
            self.assertNotEqual(SV.token(path), "short")               # 너무 짧은 열쇠는 쓰지 않고 새로 만든다
            with TM.contextlib.redirect_stdout(TM.io.StringIO()) as out:
                self.assertEqual(SV.main(["--link", "--token-file", path]), 0)
            self.assertIn("/?k=" + SV.token(path), out.getvalue())


class Page(Made):
    def test_snapshot_is_one_file_that_does_not_poll(self):
        out = os.path.join(self.tmp.name, "snap.html")
        with TM.contextlib.redirect_stdout(TM.io.StringIO()):
            self.assertEqual(SV.main(["--dir", self.mid, "--at", str(self.t_mid), "--snapshot", out, "--label", "연습 자료(지어낸 값)"]), 0)
        html = open(out, encoding="utf-8").read()
        self.assertTrue(html.startswith("<!doctype html>"))
        boot = json.loads(re.search(r"window\.BOARD_BOOT = (\{.*?\});</script>", html, re.S).group(1).replace("<\\/", "</"))
        self.assertEqual((boot["live"], boot["label"], boot["state"]["head"]["word"]), (False, "연습 자료(지어낸 값)", "들고 있음"))
        self.assertEqual(sorted(boot["px"]["codes"]), sorted([G, P]))
        frag = os.path.join(self.tmp.name, "frag.html")
        with TM.contextlib.redirect_stdout(TM.io.StringIO()):
            SV.main(["--dir", self.mid, "--at", str(self.t_mid), "--snapshot", frag, "--fragment"])
        text = open(frag, encoding="utf-8").read()
        self.assertNotRegex(text.lower(), r"<!doctype|<html[\s>]|<head[\s>]|<body[\s>]")
        self.assertIn("window.BOARD_BOOT", text)

    def test_page_is_self_contained_and_escapes_what_it_shows(self):
        src = open(os.path.join(ROOT, "web", "board", "page.html"), encoding="utf-8").read()
        self.assertEqual(src.count("<!--BODY-->"), 1)
        self.assertNotRegex(src, r"(?:src|href)\s*=\s*[\"']?(?:https?:)?//")   # 밖에서 불러오는 것이 없다
        self.assertNotRegex(src, r"\b(?:eval|document\.write)\s*\(")
        self.assertIn("prefers-color-scheme: dark", src)
        self.assertIn('fetch("api/state"', src.replace("'", '"'))
        js = src.split("<script>")[-1]
        self.assertGreater(js.count("esc("), 30)
        boot = SV.page({"live": False, "label": "</script><script>alert(1)</script>", "state": {}, "px": {}})
        self.assertNotIn("</script><script>alert(1)", boot)            # 화면에 넣는 값이 스크립트를 끊지 못한다

    def test_demo_refuses_a_folder_with_files(self):
        with TM.contextlib.redirect_stderr(TM.io.StringIO()):
            self.assertEqual(DEMO.main([self.mid]), 2)


if __name__ == "__main__":
    unittest.main()
