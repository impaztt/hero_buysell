"""그림자 매매 실행 프로그램(live/shadow.py)의 독립 검토(팀 8, 2026-12-24)가 찾은 것의 되풀이 시험. 키움 · 네이버에 붙지 않는다. 주문 코드는 없다.
  F0 10:30 뒤에 뜬 프로세스(장중에 죽어 다시 뜬 것 · 늦게 깬 맥)가 붙자마자 '장이 열리지 않은 날'로 알고 끝나지 않는다
  휴장일 표의 날에는 조용해도 5분에 한 번만 다시 붙는다(끝내지는 않는다)
  장부를 여는 중의 한때의 쓰기 오류는 세 번까지 다시 한다
  같은 날 다시 뜬 프로세스는 앞의 기록이 있다는 것을 남긴다
"""
import asyncio
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from live import shadow as SH

S = SH.sec


class ClosedOnlyFromWhatThisProcessHeard(unittest.TestCase):
    def test_closed_needs_thirty_minutes_of_listening(self):
        t = S("103001")
        self.assertIsNone(SH.closed_day(0, 0, True, t, silent=0))               # 방금 붙었다(10:30 뒤에 다시 뜬 프로세스): 더 듣는다
        self.assertIsNone(SH.closed_day(0, 0, True, t, silent=SH.CLOSED_AFTER - 1))
        self.assertEqual(SH.closed_day(0, 0, True, t, silent=SH.CLOSED_AFTER), "closed")
        self.assertEqual(SH.closed_day(0, 0, False, t, silent=99999), "never")  # 붙은 적이 없으면 들은 시간이 얼마든 '쉬는 날'이 아니다
        self.assertIsNone(SH.closed_day(0, 0, True, S("103000"), silent=99999))  # 10:30까지는 정하지 않는다
        self.assertIsNone(SH.closed_day(0, 0, True, S("112959"), off=3600, silent=99999))
        self.assertIsNone(SH.closed_day(1, 0, True, t, silent=99999))
        self.assertIsNone(SH.closed_day(0, 1, True, t, silent=99999))

    def run_morning(self, start, until, tick_at=None, nap=None, connect_from=None):
        """가짜 아침: start에 뜬 프로세스가 붙음 → 40초 조용 → 끊고 60초 기다림을 되풀이한다(쉬는 날의 모양). → [(시각, 쌓인 초, closed_day)]"""
        sil, out, now, mono, seen, ever = SH.Silence(), [], S(start), 1000.0, False, False
        connect_from = S(connect_from) if connect_from else now

        def step(x, dt):
            nonlocal now, mono, seen, ever
            ever = ever or x[:2] == ("event", "connected")
            now, mono = now + dt, mono + dt
            if nap and nap[0] <= now - dt < nap[1]:                             # 맥이 잠들었다: 벽시계만 간다
                now, mono = nap[1], mono - dt + 0.5
            if tick_at is not None and now >= S(tick_at) and sil.conn:
                seen = True
            s = sil.step(x, now, not seen, (0, 0), mono)
            out.append((now, s, SH.closed_day(1 if seen else 0, 0, ever, now, silent=s)))
        while now < S(until):
            if now < connect_from:
                step(("clock", now), 1)
                continue
            step(("event", "connected", {}), 2)
            for _ in range(8):
                step(("idle", now), 5)
            step(("event", "disconnected", {}), 0.1)
            for _ in range(60):
                step(("clock", now), 1)
        return out

    def test_holiday_started_before_the_open_still_ends_at_half_past_ten(self):
        out = self.run_morning("083500", "104500")
        first = next(t for t, s, why in out if why == "closed")
        self.assertTrue(S("103000") < first <= S("103200"), SH.hms(first))
        self.assertGreaterEqual(next(s for t, s, why in out if t >= S("103000")), SH.CLOSED_AFTER)   # 10:30 전에 30분이 찬다
        self.assertEqual(next(s for t, s, why in out if t >= S("090025")), 0.0)                       # 9:00:30 전의 조용함은 세지 않는다

    def test_process_started_after_half_past_ten_on_a_trading_day_goes_on(self):
        out = self.run_morning("110000", "111000", tick_at="110004")            # 11:00에 다시 떠서 4초 뒤 첫 체결
        self.assertFalse(any(why for t, s, why in out))
        self.assertLess(max(s for t, s, why in out), 10)

    def test_late_started_process_on_a_holiday_ends_only_after_it_listened(self):
        out = self.run_morning("110000", "130000")                              # 쉬는 날에 11:00에 뜬 것: 바로 끝나지 않고 30분을 듣고 끝난다
        first = next(t for t, s, why in out if why == "closed")
        self.assertGreater(first, S("113000"))
        self.assertTrue(all(why is None for t, s, why in out if t < first))

    def test_sleep_is_not_listening(self):
        out = self.run_morning("084000", "104500", tick_at="104030", nap=(S("084500"), S("104000")))   # 8:45 ~ 10:40 잠듦 → 깨자마자 끝나지 않는다
        self.assertFalse(any(why for t, s, why in out))
        self.assertLess(max(s for t, s, why in out), 60)

    def test_counts_only_connected_quiet_regular_hours(self):
        sil = SH.Silence()
        self.assertEqual(sil.step(("idle", 0), S("110000"), True, mono=0.0), 0.0)            # 아직 붙지 않았다
        sil.step(("event", "connected", {}), S("110000"), True, mono=1.0)
        self.assertEqual(sil.step(("idle", 0), S("110005"), True, mono=6.0), 5.0)
        self.assertEqual(sil.step(("idle", 0), S("110010"), False, mono=11.0), 5.0)          # 체결을 봤다: 더 세지 않는다
        self.assertEqual(sil.step(("idle", 0), S("130000"), True, mono=7200.0), 15.0)        # 한 번에 10초까지만(멈춤 · 잠)
        sil.step(("event", "disconnected", {}), S("130001"), True, mono=7201.0)
        self.assertEqual(sil.step(("clock", 0), S("130002"), True, mono=7202.0), 16.0)       # 끊긴 뒤 기다리는 시간은 세지 않는다
        self.assertEqual(sil.step(("clock", 0), S("130003"), True, mono=7203.0), 16.0)
        sil.step(("event", "connected", {}), S("152500"), True, mono=7300.0)
        self.assertEqual(sil.step(("idle", 0), S("152505"), True, mono=7305.0), 16.0)        # 종가 단일가 시간(15:20 ~ 15:30)의 조용함은 세지 않는다
        late = SH.Silence()
        late.step(("event", "connected", {}), S("093000"), True, (3600, 0), mono=0.0)
        self.assertEqual(late.step(("idle", 0), S("093005"), True, (3600, 0), mono=5.0), 0.0)  # 10시에 여는 날의 9:30

    def test_market_wide_halt_does_not_look_like_a_holiday(self):
        """11:00에 다시 뜬 프로세스가 시장 전체가 30분 멈춘 때(서킷브레이커 20분 + 단일가 10분)를 만나도 끝나지 않는다."""
        sil, now, mono, tries = SH.Silence(), S("110000"), 0.0, 0
        while now < S("113000"):
            tries += 1
            sil.step(("event", "connected", {}), now, True, mono=mono)
            for _ in range(9):                                                  # 40 ~ 45초 조용 → 체결 한도에 걸려 끊는다
                now, mono = now + 5, mono + 5
                sil.step(("idle", now), now, True, mono=mono)
            sil.step(("event", "disconnected", {}), now, True, mono=mono)
            wait = SH.retry_wait(now, tries)
            now, mono = now + wait + 3, mono + wait + 3
        self.assertLess(sil.s, SH.CLOSED_AFTER * 0.75)
        self.assertIsNone(SH.closed_day(0, 0, True, now, silent=sil.s))


class NeverWaitIsForProcessesThatTriedAllMorning(unittest.TestCase):
    def test_fresh_process_after_half_past_ten_retries_at_the_usual_pace(self):
        t = S("133000")
        self.assertEqual([SH.never_wait(SH.retry_wait(t, n), False, t, (0, 0), n) for n in (1, 2, 12)], [5, 10, 60])
        self.assertEqual(SH.never_wait(60, False, t, (0, 0), 13), 300)          # 열세 번째부터는 5분에 한 번
        self.assertEqual(SH.never_wait(60, False, t), 300)                      # 횟수를 모르면 예전처럼
        self.assertEqual(SH.never_wait(5, True, t, (0, 0), 50), 5)


class HolidayIsLazyNotOff(unittest.TestCase):
    def test_limits(self):
        self.assertIsNone(SH.tick_limit(S("100000"), False, (0, 0), True))      # 휴장일 표의 날, 아직 체결을 못 봄: 체결 한도로 끊지 않는다
        self.assertEqual(SH.tick_limit(S("100000"), False, (0, 0), False), 40)
        self.assertEqual(SH.tick_limit(S("100000"), False), 40)
        self.assertEqual(SH.quiet_limit(S("100000"), True, (0, 0), True), 300)   # 다른 시세가 드문드문 와도 25초마다 끊지 않는다
        self.assertEqual(SH.quiet_limit(S("100000"), True, (0, 0), False), 25)
        self.assertEqual(SH.quiet_limit(S("100000"), True), 25)

    def fake(self, msgs):
        made = []

        class WS:
            def __init__(self):
                self.q = list(msgs)
                made.append(self)

            async def connect(self, api_url):
                pass

            async def send(self, pk):
                pass

            async def recv(self):
                await asyncio.sleep(0.005)
                if self.q:
                    return self.q.pop(0)
                await asyncio.sleep(3600)

            async def close(self):
                pass
        k, rt, pk = types.ModuleType("kiwoom"), types.ModuleType("kiwoom.realtime"), types.ModuleType("kiwoom.realtime.packets")
        k.get_ws_client, pk.build_reg_packet = lambda mode=None: WS(), lambda *a, **kw: {}
        return made, {"kiwoom": k, "kiwoom.realtime": rt, "kiwoom.realtime.packets": pk}

    def test_source_is_lazy_until_it_sees_one_of_our_ticks(self):
        idx = {"trnm": "REAL", "data": [{"type": "0J", "item": "101", "values": {"20": "110000", "10": "760", "16": "750"}}]}
        tick = {"trnm": "REAL", "data": [{"type": "0B", "item": "233740", "values": {"20": "110001", "10": "4700", "15": "10", "27": "4705", "28": "4700", "290": "2", "16": "4690"}}]}
        made, mods = self.fake([idx, idx, tick, idx, idx])
        seen = {"tick": [], "quiet": []}

        def tl(now, seen_tick, shift, lazy):
            seen["tick"].append((seen_tick, lazy))
            return None

        def ql(now, seen_real, shift, lazy):
            seen["quiet"].append(lazy)
            return 300

        async def go(path, holiday):
            n = 0
            async for x in SH.live_source(["233740"], [], "", path, S("235959"), [], (0, 0), None, holiday):
                n += isinstance(x, tuple) and x[0] == "idle"
                if n >= 7:
                    return
        real_wait = asyncio.wait_for

        async def fast_wait(x, timeout):
            return await real_wait(x, timeout=min(timeout, 0.05))
        for holiday in (True, False):
            seen["tick"].clear()
            seen["quiet"].clear()
            made.clear()
            with tempfile.TemporaryDirectory() as t, mock.patch.dict(sys.modules, mods), mock.patch.object(SH, "now_sec", lambda: S("110000")), \
                    mock.patch.object(SH, "tick_limit", tl), mock.patch.object(SH, "quiet_limit", ql), mock.patch.object(SH, "REG_GAP", 0), \
                    mock.patch.object(SH.asyncio, "wait_for", fast_wait):
                asyncio.run(real_wait(go(os.path.join(t, "rec.jsonl"), holiday), 10))
            self.assertEqual(len(made), 1)
            if holiday:
                self.assertEqual(seen["tick"][0], (False, True))                # 체결을 보기 전: 게으르게
                self.assertEqual(seen["tick"][-1], (True, False))               # 표가 틀려 체결이 왔다: 평소대로
                self.assertEqual(seen["quiet"][-1], False)
            else:
                self.assertTrue(all(not lazy for _, lazy in seen["tick"]))
                self.assertTrue(all(not lazy for lazy in seen["quiet"]))

    def test_table_is_importable_where_the_program_runs(self):
        from live.preflight import KRX_OFF                                      # live()가 이 이름으로 읽는다
        self.assertIn("20261225", KRX_OFF)
        self.assertNotIn("20261224", KRX_OFF)
        self.assertNotIn("20261228", KRX_OFF)


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **kw):
        self.rows.append((kind, kw))


class OpenBookTriesAgain(unittest.TestCase):
    def test_one_write_error_while_opening_does_not_cost_the_day(self):
        log, naps, n = _Log(), [], [0]

        def make():
            n[0] += 1
            if n[0] <= 2:
                raise OSError(5, "Input/output error")
            return "book"
        self.assertEqual(SH.open_book(make, log, sleep=naps.append), "book")
        self.assertEqual((n[0], naps, len(log.rows)), (3, [1, 1], 2))
        self.assertIn("1초 뒤 다시(1번째)", log.rows[0][1]["msg"])

    def test_gives_up_after_three_and_never_retries_a_broken_file(self):
        log, n = _Log(), [0]

        def full():
            n[0] += 1
            raise OSError(28, "No space left on device")
        with self.assertRaises(OSError):
            SH.open_book(full, log, sleep=lambda s: None)
        self.assertEqual(n[0], 3)

        def broken():
            n[0] += 1
            raise RuntimeError("장부 파일을 읽지 못함")
        n[0] = 0
        with self.assertRaises(RuntimeError):
            SH.open_book(broken, log, sleep=lambda s: None)
        self.assertEqual(n[0], 1)                                               # 깨진 장부는 다시 열어 보지 않는다(덮어쓰지도 않는다)


class RestartedDayIsMarked(unittest.TestCase):
    def test_earlier_logs_of_the_same_day(self):
        with tempfile.TemporaryDirectory() as t:
            for name in ("shadow_20261224_live.jsonl", "shadow_20261224_live_101500.jsonl", "shadow_20261224_live_133000.jsonl", "shadow_20261224_reconcile.jsonl",
                         "shadow_20261223_live.jsonl", "shadow_20261224_live.txt"):
                open(os.path.join(t, name), "w").close()
            self.assertEqual(SH.earlier_logs(os.path.join(t, "shadow_20261224_live_133000.jsonl")), ["shadow_20261224_live.jsonl", "shadow_20261224_live_101500.jsonl"])
            self.assertEqual(SH.earlier_logs(os.path.join(t, "shadow_20261223_live.jsonl")), [])
            self.assertEqual(SH.earlier_logs(os.path.join(t, "none", "shadow_20261224_live.jsonl")), [])


if __name__ == "__main__":
    unittest.main()
