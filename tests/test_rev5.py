"""고친 것만 본 검토(팀 8 검토 5: 셋째 검토의 고침 13가지를 다시 본 두 검토)에서 나온 것들.

장부(live/book.py): 휴장일 15:19:45의 밤 판정 알림, 쓰기 한 번 실패에 빠지던 알림 셋, 알림을 못 적는다고 장부가 꺼지던 것,
  세지 않는 날(휴장일)을 건너며 값을 다시 매겨 끝 돈과 아침 돈이 어긋나던 것, 든 것이 없을 때 틀린 끝 줄.
화면(web/build.py · web/template.html): 알림이 많은 날 한도 알림이 잘리던 것, 맞대기 전의 다시 뜬 날이 표 · 합계에 들어가던 것.
실행(live/run_shadow.sh · live/health.py · live/preflight.py): 시험을 띄운 스크립트를 진짜로 세던 것, 모의 등록인 채 끝난 날,
  9시를 넘기는 기다림, 자물쇠를 두 번째로 뺏긴 날, 도는 것이 안 보이는데 조용히 그만두던 것, 수능일의 닫는 시각.
"""
import os
import re
import sys
import time
import types
import unittest

from live import book as BK
from live import health as H
from live import preflight as PF
from live import shadow as SH
from web import build as WB
from tests import test_preflight as TP
from tests import test_rev4 as R4

S, G, P, M = R4.S, R4.G, R4.P, R4.M
D0, D1, D2, D3, D4 = R4.D0, R4.D1, R4.D2, R4.D3, R4.D4
prev, ROOT = R4.prev, R4.ROOT


def last_row(b, k="gen"):
    return b.s["acc"][k]["eq"][-1]


class UncountedDays(R4.Base):
    """세지 않는 날(휴장일: 줄도 그날의 일봉도 없다)을 건널 때 오늘 아침 돈 = 마지막 줄의 끝 돈."""

    def closes(self, table):
        return lambda c, d: table.get((c, d))

    def test_holiday_then_a_skipped_trading_day(self):
        """D1 밤 매수 → D2 휴장일(프로그램 돎) → D3 장날을 통째로 쉼 → D4. 고치기 전에는 D3 종가로 다시 매겨 D1 → D3의 손익이 어느 날의 줄에도 없었다."""
        cal = lambda d: d == D2                                             # noqa: E731
        co = self.closes({(G, D1): 4000.0, (P, D1): 12000.0, (G, D3): 3600.0, (P, D3): 11500.0})
        self.night_lot(D1, prev(D0), closed=cal, close_of=co)
        h = self.book(D2, prev(D1), closed=cal, close_of=co)
        for t in ("085000", "103100", "152000", "153900"):
            h.on_clock(S(t))
        n0 = len(self.notes)
        b = self.book(D4, prev(D3, 3600.0, 11500.0), closed=cal, close_of=co)
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual([x[0] for x in a["eq"]], [D1], k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)            # 아침 돈 = 마지막 줄의 끝 돈
        self.assertTrue(any("넘겨 들고 있음" in m for m in self.alerts(n0)))   # D3에 팔았어야 했다
        q = b.s["acc"]["gen"]["legs"]["night"]["qty"]
        b.on_clock(S("085000"))
        b.on_open(G, S("090005"), 3650)
        b.on_open(P, S("090005"), 11600)
        b.on_tick(G, S("090006"), 3650, 3655, 3650)
        b.finish()
        a = b.s["acc"]["gen"]
        self.assertEqual([(t["leg"], t["in"], t["out"], t["qty"]) for t in a["trades"]], [("night", D1, D4, q)])
        self.assertEqual([x[0] for x in a["eq"]], [D1, D4])
        self.assertAlmostEqual(a["eq"][-1][2], round((a["eq"][-1][1] / a["eq"][0][1] - 1) * 100, 3), places=2)   # D1 → D4의 손익이 모두 D4의 줄에 있다
        self.assertLess(a["eq"][-1][2], -1.0)

    def test_skipped_trading_day_then_a_holiday(self):
        """D1 밤 매수 → D2 장날을 통째로 쉼 → D3 휴장일(프로그램 돎) → D4."""
        cal = lambda d: d == D3                                             # noqa: E731
        co = self.closes({(G, D1): 4000.0, (P, D1): 12000.0, (G, D2): 3600.0, (P, D2): 11500.0})
        self.night_lot(D1, prev(D0), closed=cal, close_of=co)
        h = self.book(D3, prev(D2, 3600.0, 11500.0), closed=cal, close_of=co)
        for k in ("gen", "pen"):
            self.assertEqual(round(h.s["acc"][k]["eq0"]), h.s["acc"][k]["eq"][-1][1], k)
        for t in ("085000", "103100", "152000", "153900"):
            h.on_clock(S(t))
        b = self.book(D4, prev(D2, 3600.0, 11500.0), closed=cal, close_of=co)
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual([x[0] for x in a["eq"]], [D1], k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)

    def test_plain_holiday_is_as_before(self):
        """쉰 장날이 없는 보통의 휴장일: 값도 줄도 전과 같다."""
        cal = lambda d: d == D2                                             # noqa: E731
        self.night_lot(D1, prev(D0), closed=cal)
        h = self.book(D2, prev(D1), closed=cal)
        h.on_clock(S("103100"))
        n0 = len(self.notes)
        b = self.book(D3, prev(D1), closed=cal)
        for k, px in (("gen", 4000), ("pen", 12000)):
            a = b.s["acc"][k]
            self.assertEqual(a["legs"]["night"]["mark"], px)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1])
        self.assertEqual(self.alerts(n0), [])

    def test_a_counted_day_is_still_marked_at_its_close(self):
        """줄이 있는 날(보통 날)은 전처럼 그날 종가로 매긴다: 다시 매기지 않는 것은 세지 않는 날을 건널 때뿐이다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_tick(G, S("100000"), 3900, 3905, 3900)
        b.finish()                                                          # 든 채로 끝(종가를 받지 못함). 줄은 3,900원으로 적혔다
        n0 = len(self.notes)
        b2 = self.book(D2, prev(D1, 3800.0, 12000.0), closed=lambda d: False)
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["legs"]["day"]["mark"], 3800.0)
        self.assertEqual(round(a["eq0"]), a["eq"][-1][1])
        self.assertTrue(any("일봉 종가로 다시 적음" in m for m in self.alerts(n0)))


class StaleRowWithNothingHeld(R4.Base):
    def test_row_written_before_the_last_sale_is_rewritten(self):
        """산 뒤 10:00에 멈춤(끝 줄을 적음) → 다시 떠 종가에 팖 → 끝 줄을 적기 전에 죽음 → 다음 날. 고치기 전에는 든 것이 없다고 틀린 줄을 그대로 뒀다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.finish()                                                          # 10:00의 Ctrl-C: 든 채로 줄을 적는다
        row0 = list(last_row(b))
        b = self.book(D1, prev(D0))                                         # 다시 뜸
        b.on_tick(G, S("151000"), 3400, 3405, 3400)
        b.on_tick(P, S("151000"), 11000, 11005, 11000)
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 3400)
        b.on_close(P, S("153000"), 11000)                                   # 팔았다. finish 없이 죽음
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})
        self.assertEqual(last_row(b), row0)
        n0 = len(self.notes)
        b2 = self.book(D2, prev(D1, 3400.0, 11000.0), closed=lambda d: False)
        for k in ("gen", "pen"):
            a = b2.s["acc"][k]
            self.assertEqual(a["eq"][-1][0], D1)
            self.assertEqual(a["eq"][-1][1], round(a["cash"] + a["keep"]), k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)
        self.assertLess(last_row(b2)[2], -14.0)                             # 4,005 → 3,400원
        al = self.alerts(n0)
        self.assertEqual(sum("끝 돈을 다시 적음" in m and "끝 줄을 적은 뒤에 사고판 것이 있다" in m for m in al), 2, al)
        b3 = self.book(D2, prev(D1, 3400.0, 11000.0), closed=lambda d: False)   # 같은 아침에 다시 떠도 한 번뿐
        self.assertEqual(last_row(b3), last_row(b2))

    def test_without_a_daily_bar_too(self):
        """든 것이 없으면 끝 돈은 현금 그대로다: 어제의 일봉이 없어도 다시 적는다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.finish()
        b = self.book(D1, prev(D0))
        b.on_tick(G, S("151000"), 3400, 3405, 3400)
        b.on_tick(P, S("151000"), 11000, 11005, 11000)
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 3400)
        b.on_close(P, S("153000"), 11000)
        b2 = self.book(D2, prev(D0), closed=lambda d: False)                # 일봉이 하루 늦다
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["eq"][-1][1], round(a["cash"] + a["keep"]))

    def test_a_normal_day_is_left_alone(self):
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 4100)
        b.on_close(P, S("153000"), 12100)
        b.finish()
        row, n0 = list(last_row(b)), len(self.notes)
        b2 = self.book(D2, prev(D1, 4100.0, 12100.0), closed=lambda d: False)
        self.assertEqual(last_row(b2), row)
        self.assertEqual(self.alerts(n0), [])


class HolidayNightJudge(R4.Base):
    def drive(self, cal):
        self.night_lot(D1, prev(D0), closed=cal)
        n0 = len(self.notes)
        h = self.book(D2, prev(D1), night=R4.NIGHT, closed=cal)
        for t in range(S("145500"), S("152006")):                           # 14:55에 떠서 1초마다 시계만(체결 없음). 15:19:45의 길을 지난다
            h.on_clock(t)
        h.on_clock(S("153900"))
        return h, self.alerts(n0)

    def test_no_night_alert_on_a_holiday(self):
        h, al = self.drive(lambda d: d == D2)
        self.assertEqual(al, [])
        self.assertIsNone(h.s["night"]["go"])                               # 판정은 '못 함'으로 적힌다. 알림만 내지 않는다

    def test_trading_day_still_alerts(self):
        h, al = self.drive(lambda d: False)
        self.assertEqual(sum("밤 판정을 하지 못해 사지 않음" in m for m in al), 1, al)


class AlertsAndWriteErrors(R4.Base):
    Log = R4.AlertsSurviveOneFailedWrite.Log

    def failing(self, kind, match="", times=1):
        st = {"n": 0, "on": False}

        def note(k, t, **kw):
            if st["on"] and k == kind and match in str(kw) and st["n"] < times:
                st["n"] += 1
                raise OSError(28, "No space left on device")
            self.notes.append((k, kw))
        return note, st

    def shadow(self, mk):
        sd = SH.ShadowDay.__new__(SH.ShadowDay)
        sd.book, sd.book_make, sd.bk_wait, sd.log = mk(), mk, 0, self.Log()
        return sd

    def test_no_fill_alert_at_1539_survives(self):
        """15:39 '체결을 받지 못함': 표시(fail)를 저장한 뒤 알림 줄이 실패하면 영영 빠졌다(tell이 아니라 note를 바로 불렀다)."""
        note, st = self.failing("book_alert", "체결을 받지 못함")
        sd = self.shadow(lambda: self.book(D1, prev(D0), note=note))
        self.buy_day(sd.book)
        st["on"] = True
        for t in ("152000", "153900", "153901", "153902"):
            sd._bk("on_clock", S(t))
        al = [m for m in self.alerts() if "체결을 받지 못함" in m]
        self.assertEqual(sorted(m.split(":")[0] for m in al), ["일반", "퇴직연금"], al)
        self.assertEqual(sd.log.rows, [])                                   # 장부를 다시 읽지 않았다
        sd._bk("on_clock", S("153910"))
        self.assertEqual(len([m for m in self.alerts() if "체결을 받지 못함" in m]), 2)   # 한 번씩만

    def test_night_alert_survives_a_failed_night_line(self):
        """밤 판정을 저장한 뒤 book_night 줄이 실패: 다시 읽은 장부는 이미 판정이 있어 알림까지 가지 못했다."""
        note, st = self.failing("book_night")
        sd = self.shadow(lambda: self.book(D1, prev(D0), note=note))        # 밤 판정 재료가 없다
        st["on"] = True
        for t in range(S("151930"), S("152005")):
            sd._bk("on_clock", t)
        self.assertEqual(sum("밤 판정을 하지 못해 사지 않음" in m for m in self.alerts()), 1, self.alerts())
        self.assertEqual(len(sd.log.rows), 1)                               # 한 번 다시 읽었다
        self.assertIsNotNone(sd.book)

    def settle_setup(self, note):
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_clock(S("152000"))                                             # 종가 주문은 만들었지만 체결도 끝 줄도 없이 죽었다
        return lambda: self.book(D2, prev(D1, 3900.0, 12000.0), note=note, closed=lambda d: False)

    def test_settle_alert_owed_when_its_line_fails(self):
        """아침 '일봉 종가로 맞춤' 알림 줄이 실패: 여는 중이라 다시 알릴 곳이 없었다. 이제 빚으로 남아 첫 시계에서 적힌다."""
        note, st = self.failing("book_alert", "맞춤(")
        mk = self.settle_setup(note)
        st["on"] = True
        b = SH.open_book(mk, self.Log(), sleep=lambda s: None)
        self.assertEqual(sum("맞춤(" in m for m in self.alerts()), 1)        # 하나는 적혔고 하나는 빚이다
        self.assertEqual(len(b.owed), 1)
        b.on_clock(S("085000"))
        self.assertEqual(sorted(m.split(":")[0] for m in self.alerts() if "맞춤(" in m), ["일반", "퇴직연금"])
        self.assertEqual(b.owed, {})

    def test_settle_alert_after_a_failed_fill_line(self):
        """맞추는 체결 줄(book_fill)이 실패해 여는 일을 다시 했다: 맞춘 것은 파일에 있는데 알림만 빠졌다. 맞춘 주문에 '알렸다' 표시를 둔다."""
        note, st = self.failing("book_fill")
        mk = self.settle_setup(note)
        st["on"] = True
        log = self.Log()
        b = SH.open_book(mk, log, sleep=lambda s: None)
        self.assertEqual(len(log.rows), 1)                                  # 한 번 다시 열었다
        al = [m for m in self.alerts() if "맞춤(" in m]
        self.assertEqual(sorted(m.split(":")[0] for m in al), ["일반", "퇴직연금"], al)
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual(a["legs"], {})
            self.assertEqual(len(a["trades"]), 1)                           # 두 번 팔지 않았다
            self.assertEqual(a["trades"][0]["sell"], 3900.0 if k == "gen" else 12000.0)

    def test_many_failed_alert_lines_do_not_switch_the_ledger_off(self):
        """낮 몫을 든 채 알림 줄이 여섯 번 연달아 실패: 고친 직후에는 빚진 알림을 다시 적다 '다시 읽기 세 번'을 다 써 장부가 꺼졌고 15:30에 팔지 않았다."""
        note, st = self.failing("book_alert", times=6)
        sd = self.shadow(lambda: self.book(D1, prev(D0), note=note))
        self.buy_day(sd.book)
        st["on"] = True
        for t in range(S("110000"), S("110010")):
            sd._bk("on_clock", t)                                           # 11:00 '체결이 없음' 알림들
        self.assertIsNotNone(sd.book)
        self.assertEqual(sd.log.rows, [])
        sd._bk("on_clock", S("152000"))
        sd._bk("on_close", G, S("153000"), 4000)
        sd._bk("on_close", P, S("153000"), 12000)
        self.assertEqual(sd.book.s["acc"]["gen"]["legs"], {})
        self.assertEqual(sd.book.owed, {})                                  # 밀린 알림도 모두 적혔다
        self.assertTrue(any("체결이" in m and "없음" in m for m in self.alerts()))


class Reader(unittest.TestCase):
    def test_limit_alert_survives_the_cap(self):
        """끊김이 많은 날: '체결이 없음' 12개 → 한도 −20% → 20개. 앞 10 · 뒤 20만 남기면 가운데의 한도 알림이 잘렸다."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            day = "20261228"
            rows = [{"kind": "start", "t": "08:36:00"}]
            for i in range(12):
                rows.append({"kind": "book_alert", "t": "10:%02d:00" % i, "msg": "일반: 들고 있는데 233740 체결이 30초째 없음 — 손실 한도를 잴 수 없다"})
            rows.append({"kind": "book_alert", "t": "10:30:00", "msg": "일반 계좌가 오늘 -10.4% — 한도는 −20%"})
            rows.append({"kind": "book_alert", "t": "10:40:00", "msg": "일반: 하루 손실 한도 −20%에 닿음(-20.3%) → 모두 팔고 오늘은 더 사지 않음"})
            for i in range(20):
                rows.append({"kind": "book_alert", "t": "11:%02d:00" % i, "msg": "퇴직연금: 들고 있는데 229200 체결이 30초째 없음 — 손실 한도를 잴 수 없다"})
            p = os.path.join(tmp, "shadow_%s_live.jsonl" % day)
            with open(p, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(__import__("json").dumps(r, ensure_ascii=False) + "\n")
            x = WB._sh_live([p], day, tmp)
            msgs = [a["msg"] for a in x["alerts"]]
            self.assertEqual(len(msgs), 32)                                 # 앞 10 · 뒤 20 + 잘릴 뻔한 둘
            self.assertEqual(sum("한도는" in m for m in msgs), 1)
            self.assertEqual(sum("닿음" in m for m in msgs), 1)
            self.assertEqual([a["t"] for a in x["alerts"]], sorted(a["t"] for a in x["alerts"]))   # 순서는 그대로

    def test_template_keeps_half_days_out_of_the_table_and_sums(self):
        with open(os.path.join(ROOT, "web", "template.html"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn("const halfDay = L => L.partial && !(L.rows2 && L.rows2.length);", t)
        self.assertIn("halfDay(L) ? { ...r, half: 1, shadow_ret: null, diff_ret_pp: null } : r", t)
        self.assertIn("r.half ? '장 뒤 맞대기 전'", t)


class Hours(unittest.TestCase):
    def test_hours_match_the_live_program(self):
        """띄우는 스크립트 · 생존 확인이 쓰는 여닫는 시각 = 실시간 프로그램의 것(live/shadow.py의 LATE_DAYS · session_shift)."""
        for d, last in (("20261228", "20261224"), ("20270104", "20261230"), ("20271118", "20271117")):
            off, off_c = SH.session_shift(d, last)
            self.assertEqual(PF.hours(d), (9 * 3600 + off, 15 * 3600 + 1800 + off_c), d)
        for d, (off, off_c) in SH.LATE_DAYS.items():
            if d >= "20261224":
                self.assertEqual(PF.LATE_CLOSE.get(d, 0), off_c, d)
                self.assertIn(d, PF.LATE_OPEN)

    def test_hours_query(self):
        import contextlib
        import io
        for d, want in (("20261228", "1530 0850 0905 1510"), ("20270104", "1530 0950 1005 1510"), ("20271118", "1630 0950 1005 1610")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(PF.main(["--hours", d]), 0)
            self.assertEqual(out.getvalue().strip(), want)


TEST_SH = "812 /bin/bash /x/hero_buysell/live/run_shadow.sh --test"
REAL_SH = "811 /bin/bash /x/hero_buysell/live/run_shadow.sh"


class TestLaunchersAreNotCounted(TP.Base):
    def run_of(self, out):
        return lambda cmd, **kw: types.SimpleNamespace(stdout=out, returncode=0 if out else 1)

    def test_health_launcher_ignores_a_test_launcher(self):
        self.assertTrue(H.launcher(self.run_of(REAL_SH + "\n")))
        self.assertFalse(H.launcher(self.run_of(TEST_SH + "\n")))
        self.assertTrue(H.launcher(self.run_of(TEST_SH + "\n" + REAL_SH + "\n")))
        self.assertFalse(H.launcher(self.run_of("")))

    def test_preflight_probe_too(self):
        for out, want in ((REAL_SH + "\n", True), (TEST_SH + "\n", False), ("", False)):
            fake = types.SimpleNamespace(run=lambda cmd, timeout=5, out=out: (0 if out else 1, out))
            self.assertEqual(PF.Probe.launching(fake), want, out)

    def test_day_without_a_real_run_is_not_read_as_launching(self):
        """08:35 자동 실행이 돌지 않은 날에 시험만 떠 있다: 고친 직후에는 종일 '띄우는 중'(값 0, 알림 없음)이었다."""
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        up = H.launcher(self.run_of(TEST_SH + "\n"))
        s = H.status(self.root, "20261223", day0 + S("100000"), S("100000"), [], 2, up)
        self.assertEqual(s["state"], "down")
        self.assertIn("떠 있지 않음", s["msg"])
        self.assertIn("run_shadow.sh 를 띄운다", s["todo"])

    def test_early_end_with_a_test_launcher_says_relaunch(self):
        """진짜가 09:10에 끝난 날 + 시험 스크립트: '스크립트를 또 띄우지 않는다'고 거꾸로 시켰다."""
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        self.w("collect/data/shadow/run_20261223.txt", "== 08:35:01 띄움(pid 700)\n== 09:10:00 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n")
        s = H.status(self.root, "20261223", day0 + S("100000"), S("100000"), [], 2, H.launcher(self.run_of(TEST_SH + "\n")))
        self.assertEqual(s["state"], "down")
        self.assertIn("일찍 끝남", s["msg"])
        self.assertIn("다시 띄운다", s["todo"])

    def test_demo_day_reads_as_done_not_dead(self):
        """모의 등록인 채 끝난 날: 죽은 날로 읽지 않는다. '한 번도 붙지 못했다'고 하지도 않는다(오전에 돌다 죽은 뒤 모의로 바뀐 날도 이 줄로 끝난다. 검토 6)."""
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        self.w("collect/data/shadow/run_20261223.txt", "== 08:35:01 띄움(pid 700)\n!! 15:30:35 키움 등록이 모의 서버인 채로 장이 끝남 — 모의로 바뀐 뒤로는 붙지 못했다\n== 15:30:35 끝(모의 등록이라 붙지 못함). 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n")
        s = H.status(self.root, "20261223", day0 + S("153100"), S("153100"), [], 2, False)
        self.assertEqual(s["state"], "done")
        self.assertIn("모의 서버인 채로 끝남", s["msg"])
        self.assertNotIn("한 번도", s["msg"])

    def test_csat_day_closes_an_hour_later(self):
        """수능일(2027-11-18, 16:30에 닫음): 15:40을 넘겼다고 '오늘 일은 끝남'이 아니다."""
        day0 = time.mktime(time.strptime("20271118", "%Y%m%d"))
        s = H.status(self.root, "20271118", day0 + S("155000"), S("155000"), [], 3, False)
        self.assertEqual(s["state"], "down")                                # 15:50에 프로그램이 없다: 장중이다
        s = H.status(self.root, "20271118", day0 + S("164100"), S("164100"), [], 3, False)
        self.assertEqual((s["state"], s["msg"]), ("done", "16:40이 지남"))
        s = H.status(self.root, "20261223", day0 + S("154100"), S("154100"), [], 2, False)
        self.assertEqual((s["state"], s["msg"]), ("done", "15:40이 지남"))

    def test_late_check_key_follows_what_is_wrong(self):
        """뜬 뒤 점검이 1분마다 되풀이될 때: 새로 걸린 줄은 다른 이름으로 알린다(같은 이름이면 새로 보인 급한 일이 10분 묻힌다). 줄마다의 이름은 tests/test_rev6.py에서 더 본다."""
        row = lambda name, st=PF.FAIL: {"name": name, "st": st, "msg": name + " 안 됨", "todo": ""}   # noqa: E731
        a = PF.alerts_for("late", "20261228", [row("프로그램")])
        b = PF.alerts_for("late", "20261228", [row("프로그램"), row("판정 준비")])
        self.assertEqual(len(a), 1)
        self.assertEqual([x[2] for x in b][0], a[0][2])
        self.assertEqual(len({x[2] for x in b}), 2)


@unittest.skipUnless(sys.platform == "darwin" and os.path.exists("/bin/date"), "맥의 date · bash 3.2로 띄우는 스크립트를 돌린다")
class Launcher(R4.LauncherBox):
    def parents(self):
        return self.get("ctl/parent.log").splitlines()

    # ---- c1
    def test_test_launcher_carries_the_test_mark(self):
        r = self.run_sh("20261228 100000", "100500 0\n", SHADOW_UNTIL="100500")
        self.assertEqual(r["rc"], 0, r["err"])
        self.assertEqual(len(self.lives(r)), 1)
        line = self.parents()[-1]
        self.assertTrue(line.endswith("run_shadow.sh --test"), line)
        self.assertTrue(PF.LAUNCH_RE.match("812 " + line))
        self.assertTrue(PF.TEST_RE.search("812 " + line))
        self.assertNotIn("UNEXPECTED", "\n".join(r["calls"]))

    def test_real_launcher_does_not(self):
        r = self.run_sh("20261228 083500", "154005 0\n")
        line = self.parents()[-1]
        self.assertTrue(line.endswith("run_shadow.sh"), line)
        self.assertTrue(PF.LAUNCH_RE.match("811 " + line))
        self.assertFalse(PF.TEST_RE.search("811 " + line))
        self.assertNotIn("UNEXPECTED", "\n".join(r["calls"]))

    # ---- c2
    def test_demo_registration_until_the_close_is_not_a_death(self):
        r = self.run_sh("20261228 083500", "152900 3\n153035 3\n")
        self.assertIn("키움 등록이 모의 서버인 채로 장이 끝남", r["log"])
        self.assertNotIn("장 끝 무렵에 죽음", r["log"])
        self.assertRegex(r["log"], r"(?m)^== 15:30:35 끝\(모의 등록이라 붙지 못함\)\. ")
        self.assertEqual(r["notify"].count("[server]"), 1)
        self.assertNotIn("[died-late]", r["notify"])
        self.assertNotIn("[died]", r["notify"])

    # ---- c3
    def test_waits_stay_short_around_the_open(self):
        """08:57:45부터 네 번 뜨자마자 죽고 다섯 번째에 낫는다: 10 · 20 · 40 · 60초를 기다리면 다섯 번째가 09:00을 넘겨 떠 시가 단일가를 놓친다.
        여는 시각 둘레에서는 처음 다섯 번을 10초씩(그 뒤 20 · 30 · 40 · 50초. 검토 6에서 기다린 합의 한도와 함께 바꿨다: tests/test_rev6.py)."""
        r = self.run_sh("20261228 085730", "+0 1\n+0 1\n+0 1\n+0 1\n154005 0\n")
        self.assertEqual([x for x in r["calls"] if x.startswith("sleep")], ["sleep 10"] * 4, r["calls"])
        lives = self.lives(r)
        self.assertEqual(len(lives), 5)
        self.assertLess(lives[-1][:8], "08:59:00")
        self.assertEqual(r["notify"].count("[died]"), 4)

    def test_and_before_the_close(self):
        r = self.run_sh("20261228 100000", "+1800 1\n+0 1\n+0 1\n152937 1\n153005 0\n")   # 10:30 · 뜨자마자 둘 · 15:29:37에 네 번째 죽음
        sl = [x for x in r["calls"] if x.startswith("sleep")]
        self.assertEqual(sl, ["sleep 10", "sleep 20", "sleep 40", "sleep 10"], r["calls"])   # 30분 넘게 돈 뒤의 죽음은 처음으로 센다. 마지막은 닫기 전 20분 안이라 10초
        self.assertLess(self.lives(r)[-1][:8], "15:30:00")

    def test_waits_grow_away_from_the_open_as_before(self):
        r = self.run_sh("20261228 100000", "+0 1\n+0 1\n+0 1\n+0 1\n154005 0\n")
        self.assertEqual([x for x in r["calls"] if x.startswith("sleep")], ["sleep 10", "sleep 20", "sleep 40", "sleep 60"])

    # ---- c4
    def test_second_collision_with_a_test_run_is_taken_over_too(self):
        """08:35에 시험에게서 자리를 한 번 되찾은 날, 10:00에 죽고 쉬는 사이 다른 시험이 붙었다: 한 번만이면 진짜가 말없이 그만뒀다."""
        a, b = self.dummy(R4.TEST_CMD), self.dummy(R4.TEST_CMD)
        self.put("ctl/pgrep_seq", "-\n%d\n%d\n" % (a.pid, b.pid))
        r = self.run_sh("20261228 083500", "+3 4\n100000 1\n+3 4\n154005 0\n")
        self.assertEqual(r["log"].count("시험 실행이 연결을 쥐고 있어 끝내고 진짜 실행을 띄운다"), 2, r["log"])
        self.assertFalse(self.alive(a))
        self.assertFalse(self.alive(b))
        self.assertEqual(len(self.lives(r)), 4)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
        self.assertNotIn("[lock]", r["notify"])

    # ---- c4 · c5
    def test_giving_up_to_a_test_run_is_not_silent(self):
        """시험을 한 번 끝냈는데 또 시험이 자물쇠를 쥐고 있다(끝낸 것이 듣지 않았거나 곧바로 또 떴다): 오늘은 진짜가 돌지 않는다 → 알린다."""
        a, b = self.dummy(R4.TEST_CMD), self.dummy(R4.TEST_CMD)
        self.put("ctl/pgrep_seq", "-\n%d\n%d\n" % (a.pid, b.pid))
        r = self.run_sh("20261228 083500", "+3 4\n+3 4\n")
        self.assertIn("자물쇠는 잡혀 있는데 진짜 그림자 매매가 보이지 않음(시험 실행 pid %d)" % b.pid, r["log"])
        self.assertTrue(self.alive(b))                                       # 두 번째는 끝내지 않는다(되풀이해 죽이지 않는다)
        self.assertIn("[crit]", r["notify"])
        self.assertIn("[lock]", r["notify"])
        self.assertNotRegex(r["log"], r"(?m)^== \d\d:\d\d:\d\d 끝")
        self.assertEqual(len(self.lives(r)), 2)

    def test_lock_with_nobody_visible_is_not_silent(self):
        r = self.run_sh("20261228 083500", "+3 4\n+3 4\n")
        self.assertIn("자물쇠는 잡혀 있는데 진짜 그림자 매매가 보이지 않음(도는 프로세스는 안 보임)", r["log"])
        self.assertIn("[lock]", r["notify"])
        self.assertEqual(len(self.lives(r)), 2)

    def test_real_holder_is_still_quiet(self):
        p = self.dummy(R4.REAL_CMD)
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % p.pid)
        r = self.run_sh("20261228 083500", "+3 4\n")
        self.assertIn("이미 도는 그림자 매매가 있어 이 실행은 그만둔다", r["log"])
        self.assertEqual(r["notify"], "")

    # ---- c6
    def test_process_gone_between_pgrep_and_ps(self):
        """pgrep에는 보였는데 ps를 읽기 전에 끝난 시험 실행: 고치기 전에는 '이미 돌고 있음'으로 그만둬 그날 실행이 없었다."""
        p = self.dummy(R4.TEST_CMD)
        p.kill()
        p.wait()
        os.remove(os.path.join(self.w, "ctl", "ps_cmd_%d" % p.pid))
        os.remove(os.path.join(self.w, "ctl", "ps_lstart_%d" % p.pid))
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 083500", "154005 0\n")
        self.assertNotIn("이미 돌고 있음", r["log"])
        self.assertEqual(len(self.lives(r)), 1)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")

    def test_live_process_whose_start_cannot_be_read_still_counts(self):
        p = self.dummy(R4.REAL_CMD)
        os.remove(os.path.join(self.w, "ctl", "ps_lstart_%d" % p.pid))
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 083500", "154005 0\n")
        self.assertIn("이미 돌고 있음(pid %d)" % p.pid, r["log"])
        self.assertEqual(self.lives(r), [])
        self.assertTrue(self.alive(p))

    # ---- c7
    def test_csat_day_restarts_after_1530(self):
        """수능일(2027-11-18)은 16:30에 닫는다: 15:35에 죽으면 다시 띄운다. 고치기 전에는 '장 끝 무렵'이라며 그만뒀다."""
        r = self.run_sh("20271118 083500", "153500 1\n164005 0\n")
        self.assertIn("15:35:00 그림자 매매가 장중에 죽음", r["log"])
        self.assertNotIn("장 끝 무렵", r["log"])
        self.assertEqual(len(self.lives(r)), 2)
        self.assertRegex(r["log"], r"(?m)^== 16:40:0\d 끝\. ")

    def test_csat_day_late_death_and_late_start(self):
        r = self.run_sh("20271118 083500", "163500 1\n")
        self.assertIn("16:35:00 그림자 매매가 장 끝 무렵에 죽음", r["log"])
        self.assertEqual(len(self.lives(r)), 1)
        r = self.run_sh("20271118 154500", "164005 0\n")                    # 15:45에 손으로 띄움: 아직 장중이다
        self.assertEqual(len(self.lives(r)), 1)
        r = self.run_sh("20271118 164500")
        self.assertIn("장이 끝난 뒤라 돌리지 않음", r["log"])
        self.assertEqual(self.lives(r), [])

    def test_ordinary_day_gates_are_unchanged(self):
        r = self.run_sh("20261228 154500")
        self.assertIn("장이 끝난 뒤라 돌리지 않음", r["log"])
        r = self.run_sh("20261229 083500", "153500 1\n")
        self.assertIn("15:35:00 그림자 매매가 장 끝 무렵에 죽음", r["log"])
        self.assertRegex(r["log"], r"(?m)^== 15:35:00 끝\(장 끝 무렵에 죽음\)\. ")

    def test_hours_do_not_depend_on_python(self):
        """그날의 시각 표는 스크립트 안에 있다(검토 6): 파이썬이 말을 듣지 않아도 수능일의 닫는 시각을 안다. 전에는 물어서 알았고, 묻지 못하면 보통 날로 봤다."""
        self.put("stubs/python3", R4.STUBS["python3"].replace("@ROOT@", "/nonexistent-dir"), 0o755)
        r = self.run_sh("20271118 083500", "153500 1\n164005 0\n")
        self.assertNotIn("장 끝 무렵에 죽음", r["log"])
        self.assertEqual(len([x for x in self.lives(r) if "UNEXPECTED" not in x]), 2)
        self.assertRegex(r["log"], r"(?m)^== 16:40:0\d 끝\. ")

    # ---- 작은 것
    def test_broken_restart_count_file_does_not_kill_the_script(self):
        os.makedirs(os.path.join(self.w, "repo", "collect", "data", "shadow"), exist_ok=True)
        self.put("repo/collect/data/shadow/restart_20261228", "abc\n08\n")
        r = self.run_sh("20261228 100000", "+0 1\n154005 0\n")
        self.assertIn("연달아 1번째(오늘 9번째)", r["log"])
        self.assertEqual(len(self.lives(r)), 2)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
        self.assertEqual(r["err"], "")


if __name__ == "__main__":
    unittest.main()
