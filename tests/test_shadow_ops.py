"""실시간 프로그램의 운영 장치(팀 8 ops 초안): 날이 바뀌면 끝내기, 심장 박동, 판정 서버가 pypi.org를 보지 않게."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from live import shadow as SH

S = SH.sec


def fake_kiwoom(msgs):
    """가짜 키움 SDK(붙지 않는다): recv가 msgs를 차례로 돌려주고, 다 쓰면 PING만 준다."""
    class WS:
        async def connect(self, api_url):
            pass

        async def send(self, pk):
            pass

        async def recv(self):
            return msgs.pop(0) if msgs else {"trnm": "PING"}

        async def close(self):
            pass
    k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
    k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda items, ty, group_no, refresh: group_no
    return {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}


class DayChange(unittest.TestCase):
    """맥이 잠들었다가(배터리 바닥 → 최대 절전) 다음 날 아침에 깨면, 어제 뜬 프로그램은 시각만 보고 '아직 장중'으로 안다."""

    def run_source(self, day, clock, limit=40):
        got, real = [], asyncio.sleep

        async def go(path):
            n = 0
            async for x in SH.live_source(["233740"], [], "", path, S("154000"), [], (0, 0), day):
                got.append(x)
                n += 1
                if n >= limit:
                    return
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, fake_kiwoom([])), mock.patch.object(SH, "now_sec", lambda: S("085000")), \
                mock.patch.object(SH, "today", clock), mock.patch.object(SH.asyncio, "sleep", lambda s: real(0)), mock.patch.object(SH, "REG_GAP", 0):
            asyncio.run(go(os.path.join(t, "rec.jsonl")))
        return got

    def test_without_a_start_day_yesterdays_program_keeps_receiving(self):
        """고치기 전의 모습(day를 주지 않음): 08:50은 15:40 앞이므로 끝없이 받는다 — 오늘 시세가 어제 날짜로 들어간다."""
        got = self.run_source(None, lambda: "20261224")
        self.assertEqual(len(got), 40)                                          # 스스로 끝나지 않아 시험이 끊었다
        self.assertIn(("event", "connected"), [x[:2] for x in got])

    def test_ends_when_the_day_has_changed(self):
        days = iter(["20261223"] * 6)
        got = self.run_source("20261223", lambda: next(days, "20261224"))       # 받는 도중에 날이 넘어감(깬 뒤 처음 도는 바퀴)
        self.assertLess(len(got), 40)                                           # 스스로 끝났다
        ev = [x for x in got if x[0] == "event"]
        self.assertEqual(ev[0][1], "connected")
        self.assertEqual((ev[-1][1], ev[-1][2]["started"], ev[-1][2]["now"]), ("day_changed", "20261223", "20261224"))

    def test_does_not_even_connect_if_already_another_day(self):
        self.assertEqual(self.run_source("20261223", lambda: "20261224"), [])

    def test_same_day_is_untouched(self):
        got = self.run_source("20261223", lambda: "20261223")
        self.assertEqual(len(got), 40)
        self.assertNotIn("day_changed", [x[1] for x in got if x[0] == "event"])


class Heartbeat(unittest.TestCase):
    def sd(self, **kw):
        g = types.SimpleNamespace(halted=kw.get("halted", False), halt_reason=kw.get("why"))
        return types.SimpleNamespace(n=kw.get("n", 12), last={"233740": S("100001")}, decision=kw.get("decision"), g=g)

    def test_writes_state_and_is_rate_limited(self):
        dec = types.SimpleNamespace(ok=lambda: True)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(SH, "now_sec", lambda: S("100003")):
            b = SH.Beat(os.path.join(t, "heartbeat.json"))
            b.conn = "connected"
            self.assertTrue(b.write("20261223", self.sd(decision={"go": False}), dec, 2))
            self.assertFalse(b.write("20261223", self.sd(), dec, 2))             # 5초 안에는 다시 쓰지 않는다
            with open(os.path.join(t, "heartbeat.json"), encoding="utf-8") as f:
                h = json.load(f)
        self.assertEqual((h["day"], h["conn"], h["ticks"], h["last_tick"], h["decider_ok"], h["decided"], h["go"], h["halted"], h["conn_problems"]),
                         ("20261223", "connected", 12, {"233740": "10:00:01"}, True, True, False, False, 2))
        self.assertEqual(h["pid"], os.getpid())
        self.assertNotIn(".tmp", "".join(os.listdir(os.path.dirname(b.path))) if os.path.isdir(os.path.dirname(b.path)) else "")

    def test_failure_to_write_never_raises(self):
        dec = types.SimpleNamespace(ok=lambda: True)
        b = SH.Beat(os.path.join(os.sep, "nonexistent-dir-for-test", "x", "heartbeat.json"))
        self.assertFalse(b.write("20261223", self.sd(), dec, 0, force=True))
        b2 = SH.Beat(os.path.join(tempfile.gettempdir(), "hb-never-written.json"))
        self.assertFalse(b2.write("20261223", object(), dec, 0, force=True))     # 상태 객체가 이상해도 죽지 않는다
        self.assertFalse(os.path.exists(b2.path))

    def test_health_reads_what_beat_writes(self):
        from live import health as H
        import time
        dec = types.SimpleNamespace(ok=lambda: False)
        with tempfile.TemporaryDirectory() as root:
            sh = os.path.join(root, "collect", "data", "shadow")
            os.makedirs(sh)
            day = "20261223"                                                    # 보통 장날로 못박는다: 시험을 10시에 여는 날(2027-01-04 · 수능일)에 돌리면 09:01은 '아직 장 전'이라 다르게 읽힌다
            with mock.patch.object(SH, "now_sec", lambda: S("090130")):
                SH.Beat(os.path.join(sh, "heartbeat.json")).write(day, self.sd(), dec, 0, force=True)
            open(os.path.join(sh, "live_record_%s.jsonl" % day), "w").close()
            s = H.status(root, day, time.time(), S("090130"), [(1, day)], 2)
        self.assertEqual(s["state"], "quiet")                                   # 시세는 오지만 판정 서버가 준비되지 않음
        self.assertIs(s["decider_ok"], False)


class UvOffline(unittest.TestCase):
    def test_offline_when_the_cache_can_serve(self):
        seen = []

        def run(cmd, **kw):
            seen.append((cmd, kw["env"].get("UV_OFFLINE")))
            return types.SimpleNamespace(returncode=0)
        with mock.patch.object(SH.subprocess, "run", run):
            env = SH.uv_env()
        self.assertEqual(env.get("UV_OFFLINE"), "1")
        self.assertEqual(env.get("PYTHONPATH"), SH.ROOT)
        self.assertEqual(seen[0][1], "1")
        self.assertEqual(seen[0][0][-3:], ["python", "-c", "pass"])
        self.assertIn("numpy==2.5.5", seen[0][0])

    def test_online_when_the_cache_is_empty_or_uv_hangs(self):
        def hang(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 30)
        with mock.patch.dict(os.environ):
            os.environ.pop("UV_OFFLINE", None)
            with mock.patch.object(SH.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(returncode=2)):
                self.assertNotIn("UV_OFFLINE", SH.uv_env())                     # 캐시에 없다 → 망으로 받게 둔다
            with mock.patch.object(SH.subprocess, "run", hang):
                self.assertNotIn("UV_OFFLINE", SH.uv_env())

    def test_decider_uses_the_env_decided_once(self):
        d = SH.Decider.__new__(SH.Decider)
        d.mode, d.proc, d.ready, d.env = "fast", None, None, {"PYTHONPATH": SH.ROOT, "UV_OFFLINE": "1", "PATH": os.environ.get("PATH", "")}
        seen = []
        alive = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.addCleanup(lambda: (alive.kill(), alive.wait(), alive.stdout.close(), alive.stdin.close()))

        def popen(cmd, **kw):
            seen.append((cmd, kw["env"].get("UV_OFFLINE")))
            return alive
        d._line, d._merge = (lambda wait: '{"ready": true}'), (lambda: None)
        with tempfile.TemporaryDirectory() as out, mock.patch.object(SH, "OUT", out), mock.patch.object(SH.subprocess, "Popen", popen):
            open(os.path.join(out, "fastpup_20261223.pkl"), "w").close()
            d._start("20261223")
        self.assertEqual(seen[0][1], "1")
        self.assertEqual(seen[0][0][-2], "--serve")
        self.assertTrue(d.ok())


class ClosedDay(unittest.TestCase):
    def test_never_connected_is_not_a_holiday(self):
        t = S("103001")
        self.assertEqual(SH.closed_day(0, 0, True, t, silent=SH.CLOSED_AFTER), "closed")   # 붙어서 30분 넘게 들었는데 아무것도 안 옴 → 쉬는 날
        self.assertIsNone(SH.closed_day(0, 0, True, t))                         # 방금 붙었다(10:30 뒤에 다시 뜬 프로세스): 끝내지 않고 더 듣는다(팀 8 검토 F0)
        self.assertEqual(SH.closed_day(0, 0, False, t), "never")                # 한 번도 못 붙음(IP 미등록 · 망) → 끝내지 않는다
        self.assertIsNone(SH.closed_day(0, 0, False, S("102959")))
        self.assertIsNone(SH.closed_day(5, 0, True, t))
        self.assertIsNone(SH.closed_day(0, 2, True, t))
        self.assertIsNone(SH.closed_day(0, 0, True, t, test=True))

    def test_never_connected_retries_slowly_after_half_past_ten(self):
        self.assertEqual(SH.never_wait(60, False, S("103001")), 300)            # 한 번도 못 붙음: 5분에 한 번만
        self.assertEqual(SH.never_wait(5, False, S("151000")), 300)             # 장 끝 무렵의 빠른 다시 붙기(5초)도 벌린다
        self.assertEqual(SH.never_wait(60, False, S("102959")), 60)             # 10:30 전에는 그대로
        self.assertEqual(SH.never_wait(2, True, S("150900")), 2)                # 오늘 붙은 적이 있으면 그대로(끊겼다 다시 붙는 것은 빨라야 한다)
        self.assertEqual(SH.never_wait(60, False, S("111500"), (3600, 0)), 60)  # 10시에 여는 날은 11:30부터

    def test_source_slows_down_only_when_it_never_connected(self):
        """붙지 못하는 날을 가짜 SDK로: 10:31에 연결이 거절되면 처음 열두 번은 평소 간격(5초씩 늘려 1분까지)으로, 그 뒤로는 300초에 한 번 붙어 본다.
        기다리는 동안에도 1초마다 시계를 낸다(장부의 시계가 시세에 매이지 않게)."""
        clock, tried, real = [0.0], [], asyncio.sleep

        def refuse(mode=None):
            tried.append(clock[0])
            raise RuntimeError("[8050] IP 미등록")

        async def go(path):
            got = []
            async for x in SH.live_source(["233740"], [], "", path, S("154000"), []):
                got.append(x)
                if len(tried) >= 15:
                    return got

        async def nap(s):
            clock[0] += s                                                     # 가짜 시계: 잔 만큼만 간다
            await real(0)
        mods = fake_kiwoom([])
        mods["kiwoom"].get_ws_client = refuse
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, mods), mock.patch.object(SH, "now_sec", lambda: S("103100")), mock.patch.object(SH.asyncio, "sleep", nap):
            got = asyncio.run(go(os.path.join(t, "rec.jsonl")))
        gaps = [round(b - a) for a, b in zip(tried, tried[1:])]
        self.assertEqual(gaps, [5 * n for n in range(1, 13)] + [300, 300])    # 방금 뜬 프로세스의 실패는 평소 간격으로 열두 번, 그 뒤로 5분에 한 번
        self.assertEqual(sum(1 for x in got if x[0] == "clock"), sum(gaps))   # 끊긴 동안 1초에 한 번
        self.assertEqual(sum(1 for x in got if x[0] == "event" and x[1] == "disconnected"), 15)


class OneAtATime(unittest.TestCase):
    def test_second_instance_gives_up_before_touching_any_file(self):
        """자물쇠 파일을 누가 쥐고 있으면(이미 도는 중) 기록 파일을 만들기 전에 끝낸다."""
        import contextlib
        import fcntl
        import io
        with tempfile.TemporaryDirectory() as out, mock.patch.object(SH, "OUT", out):
            held = open(os.path.join(out, "live.lock"), "a+")                  # 시험 실행도 진짜와 같은 자물쇠를 쥔다(검토 4 b2)
            self.addCleanup(held.close)
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            a = types.SimpleNamespace(test=True, until="154000", mode="", capital=10_000_000, no_watch=True)
            with contextlib.redirect_stdout(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
                SH.live(a, [("233740", 1.0)], [])
            self.assertEqual(end.exception.code, 4)                              # 0이 아니다: run_shadow.sh가 '스스로 끝냄'으로 읽어 알리지 않게(검토 3 D1)
            self.assertIn("이미 돌고 있습니다", said.getvalue())
            self.assertEqual(os.listdir(out), ["live.lock"])                    # 그림자 기록 · 원본 · 장부를 건드리지 않았다


if __name__ == "__main__":
    unittest.main()
