"""고친 것만 본 둘째 검토(팀 8 검토 6: '검토 5'의 고침을 다시 본 두 검토)에서 나온 열두 가지.

장부(live/book.py): 하루의 마지막 시계에서 못 적은 알림, 매초 다시 적으려 들던 이어지는 알림, 아침 '맞춤' 알림이 두 번 연달아 실패하면 빠지던 것,
  장부를 열자마자 죽은 장날의 손익이 어느 줄에도 없던 것, 종가 단일가를 받았는데 어제 일봉이 늦으면 틀린 끝 줄을 두던 것.
기록(live/shadow.py Log): 쓰기가 실패한 줄이 버퍼에 남아 한꺼번에 나오고 해시 이음이 깨지던 것.
화면(web/build.py): 장부가 꺼졌다는 알림이 그 뒤의 알림 여섯에 밀려 사라지던 것.
점검(live/preflight.py): 뜬 뒤 점검의 알림이 걸린 줄이 하나씩 풀릴 때마다 다시 울리던 것.
실행(live/run_shadow.sh · live/health.py): 여는 · 닫는 시각 둘레에서 1분 남짓에 다시 띄우기를 다 쓰던 것, 모의 등록인 채 끝난 날의 글과 알림,
  뜬 날을 읽고 명령줄을 읽기 전에 끝난 프로세스, --test 만 준 실행, 띄우기 앞에서 파이썬에 묻던 그날의 시각.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

from live import book as BK
from live import health as H
from live import notify as NT
from live import preflight as PF
from live import shadow as SH
from web import build as WB
from tests import test_preflight as TP
from tests import test_rev4 as R4
from tests import test_rev5 as R5

S, G, P, M = R4.S, R4.G, R4.P, R4.M
D0, D1, D2, D3, D4 = R4.D0, R4.D1, R4.D2, R4.D3, R4.D4
prev, ROOT = R4.prev, R4.ROOT


# ================================================================ 장부
class OwedAlerts(R5.AlertsAndWriteErrors):
    def test_alert_that_fails_at_the_last_clock_is_written_at_finish(self):
        """끊긴 채 끝난 날은 finish의 15:40 시계가 마지막이다. 그때 알림 줄이 한 번 실패하면 다시 적을 시계가 없어 빠졌다."""
        for word in ("종가 주문이", "체결을 받지 못함", "밤 판정을"):
            with self.subTest(word=word):
                self.notes = []
                self.path = os.path.join(self.tmp.name, "f%d.json" % len(word))
                note, st = self.failing("book_alert", word)
                sd = self.shadow(lambda: self.book(D1, prev(D0), note=note))
                self.buy_day(sd.book)
                st["on"] = True
                sd._bk("on_clock", S("154000"))
                sd._bk("finish")
                self.assertEqual(st["n"], 1)                                # 실패가 실제로 났다
                self.assertTrue(any(word in m for m in self.alerts()), self.alerts())
                self.assertEqual(sd.book.owed, {})
                self.assertNotIn(word, json.dumps(json.load(open(self.path, encoding="utf-8")).get("owed") or {}, ensure_ascii=False))

    def test_alert_never_written_today_is_written_tomorrow_morning(self):
        """끝까지 적지 못한 알림은 장부 파일에 남아 다음 날 첫 시계에서 '그날 것'이라고 밝혀 적힌다. 전에는 프로그램이 끝나면 사라졌다."""
        note, st = self.failing("book_alert", "밤 판정을", times=99)
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        st["on"] = True
        b.on_clock(S("154000"))
        b.finish()
        self.assertIn("night?", b.owed)
        saved = json.load(open(self.path, encoding="utf-8"))["owed"]
        self.assertEqual(list(saved), ["night?"])
        self.assertFalse(any("밤 판정을" in m for m in self.alerts()))
        st["on"] = False
        n0 = len(self.notes)
        b2 = self.book(D2, prev(D1), closed=lambda d: False)
        b2.on_clock(S("085000"))
        al = [m for m in self.alerts(n0) if "밤 판정을" in m]
        self.assertEqual(len(al), 1, self.alerts(n0))
        self.assertTrue(al[0].startswith(D1 + "에 적지 못한 알림 — "), al[0])
        self.assertEqual(b2.owed, {})
        self.assertNotIn("owed", json.load(open(self.path, encoding="utf-8")))   # 빈 묶음도 남기지 않는다(검토 7)
        b2.on_clock(S("152000"))                                            # 오늘의 같은 알림(밤 판정)은 어제 것과 섞이지 않고 제 차례에 따로 난다
        for t in range(S("152001"), S("152004")):
            b2.on_clock(t)
        self.assertEqual(sum("밤 판정을" in m for m in self.alerts(n0)), 2, self.alerts(n0))

    def test_ordinary_alerts_do_not_touch_the_book_file(self):
        """쓰기가 실패한 적이 없는 날에는 장부 파일에 빚이 남지 않는다(파일의 모양이 전과 같다)."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        for t in range(S("110000"), S("110400"), 20):
            b.on_clock(t)                                                   # '체결이 없음' 알림들
        b.on_clock(S("154000"))
        b.finish()
        self.assertTrue(self.alerts())
        self.assertFalse(json.load(open(self.path, encoding="utf-8")).get("owed"))

    def test_continuing_alert_is_tried_once_a_second(self):
        """조건이 이어지는 알림(체결이 없음)은 매초 tell로 온다. 쓰기가 막힌 동안 tell과 _retell이 저마다 다시 적으려 들었다(1초에 한 번만이어야 한다)."""
        tries = {"n": 0, "bad": False}

        def note(k, t, **kw):
            if k == "book_alert" and tries["bad"]:
                tries["n"] += 1
                raise OSError(28, "No space left on device")
            self.notes.append((k, kw))
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        tries["bad"] = True
        for t in range(S("110000"), S("110100")):
            b.on_clock(t)
            b.on_clock(t + 0.5)
        self.assertGreater(tries["n"], 0)
        self.assertLessEqual(tries["n"], 62)                                # 60초 동안 1초에 한 번(+ 계좌마다 처음 한 번). 고치기 전에는 그 몇 배였다
        tries["bad"] = False
        b.on_clock(S("110101"))
        b.on_clock(S("110102"))
        self.assertEqual(b.owed, {})
        al = self.alerts()
        self.assertEqual(len(al), len(set(m.split("체결이")[0] for m in al)), al)    # 계좌마다 한 줄씩만

    def test_settle_alert_survives_two_failures_in_a_row(self):
        """아침 맞춤: 일반의 '맞춤' 알림 줄이 실패(빚) → 이어서 퇴직연금의 체결 줄도 실패해 장부를 다시 열었다. 다시 연 장부는 메모리의 빚을 몰라 일반의 알림이 빠졌다."""
        left = [("book_alert", "맞춤("), ("book_fill", "퇴직연금")]

        def note(k, t, **kw):
            if left and k == left[0][0] and left[0][1] in str(kw):
                left.pop(0)
                raise OSError(28, "No space left on device")
            self.notes.append((k, kw))
        mk = self.settle_setup(note)
        log = self.Log()
        b = SH.open_book(mk, log, sleep=lambda s: None)
        self.assertEqual(left, [])
        self.assertEqual(len(log.rows), 1)                                  # 한 번 다시 열었다
        b.on_clock(S("085000"))
        b.on_clock(S("085002"))
        al = [m for m in self.alerts() if "맞춤(" in m]
        self.assertEqual(sorted(m.split(":")[0] for m in al), ["일반", "퇴직연금"], al)
        self.assertEqual(b.owed, {})
        for k in ("gen", "pen"):
            self.assertEqual(len(b.s["acc"][k]["trades"]), 1)               # 두 번 팔지 않았다

    def test_adopted_book_keeps_what_is_owed_in_memory(self):
        """파일에서 다시 읽어 이어 가는 장부(adopt): 메모리의 빚이 맞다. 파일에 남았던 빚 가운데 그새 갚은 것은 다시 적지 않는다."""
        note, st = self.failing("book_alert", "알림 하나")
        b = self.book(D1, prev(D0), note=note)
        st["on"] = True
        b.tell("x", S("100000"), "알림 하나")
        self.assertIn("x", b.owed)
        b.save()                                                            # 빚이 파일에 남았다
        b.on_clock(S("100002"))                                             # 갚았다(파일에서도 빠진다)
        self.assertEqual(b.owed, {})
        b2 = self.book(D1, prev(D0), note=note)
        b2.adopt(b)
        b2.on_clock(S("100005"))
        self.assertEqual(sum("알림 하나" in m for m in self.alerts()), 1)


class DayOpenedThenDied(R4.Base):
    def co(self):
        t = {(G, D1): 4000.0, (P, D1): 12000.0, (G, D2): 3600.0, (P, D2): 11500.0}
        return lambda c, d: t.get((c, d))

    def test_day_opened_and_died_before_the_first_clock_is_counted(self):
        """D1 밤 몫 → D2 장날: 장부를 연 뒤 첫 시계 전에 죽음(판정도 주문도 없음) → D3. 고치기 전에는 D2를 세지 않으면서 D2 종가로 다시 매겨
        D2의 손익(−10%)이 어느 날의 줄에도 없었다(끝 돈 ≠ 다음 날 아침 돈)."""
        cal = lambda d: False                                               # noqa: E731
        self.night_lot(D1, prev(D0), closed=cal, close_of=self.co())
        self.book(D2, prev(D1), closed=cal, close_of=self.co())             # 열기만 하고 죽음
        n0 = len(self.notes)
        b = self.book(D3, prev(D2, 3600.0, 11500.0), closed=cal, close_of=self.co())
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual([x[0] for x in a["eq"]], [D1, D2], k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)            # 아침 돈 = 마지막 줄의 끝 돈
        self.assertLess(b.s["acc"]["gen"]["eq"][-1][2], -4.0)               # 밤 몫 50%를 든 채 4,000 → 3,600원
        self.assertTrue(any("넘겨 들고 있음" in m for m in self.alerts(n0)))

    def test_same_day_with_a_first_clock_is_as_before(self):
        cal = lambda d: False                                               # noqa: E731
        self.night_lot(D1, prev(D0), closed=cal, close_of=self.co())
        h = self.book(D2, prev(D1), closed=cal, close_of=self.co())
        h.on_clock(S("085000"))                                             # 시가 매도 주문이 생겼다 → 전에도 세던 날
        b = self.book(D3, prev(D2, 3600.0, 11500.0), closed=cal, close_of=self.co())
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual([x[0] for x in a["eq"]], [D1, D2], k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)

    def test_holiday_opened_and_died_is_still_not_counted(self):
        """휴장일(일봉 없음)에 열기만 하고 죽은 날은 전처럼 세지 않는다: 오늘 아침 돈 = 마지막 줄의 끝 돈."""
        cal = lambda d: d == D2                                             # noqa: E731
        self.night_lot(D1, prev(D0), closed=cal)
        self.book(D2, prev(D1), closed=cal)
        b = self.book(D3, prev(D1), closed=cal)
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual([x[0] for x in a["eq"]], [D1], k)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)


class StaleRowWithTheClosingPrint(R4.Base):
    def setup_day(self):
        """산 뒤 10:00에 멈춤(끝 줄을 적음) → 다시 떠서 밤에 산다 → 종가 단일가를 받음(밤 몫을 든다) → 끝 줄을 적기 전에 죽음."""
        b = self.book(D1, prev(D0), night=R4.NIGHT)
        self.buy_day(b)
        b.finish()
        row0 = list(R5.last_row(b))
        b = self.book(D1, prev(D0), night=R4.NIGHT)
        for c, p in ((G, 3600), (P, 11500)):
            b.on_tick(c, S("151900"), p, p + 5, p)
        b.on_index("kq", S("151900"), 970.0)
        b.on_clock(S("151901"))
        b.on_clock(S("152000"))
        b.on_close(G, S("153000"), 3600)
        b.on_close(P, S("153000"), 11500)
        for k in ("gen", "pen"):
            legs = b.s["acc"][k]["legs"]
            self.assertTrue(legs, k)
            self.assertTrue(all(g.get("mark_day") == D1 for g in legs.values()), legs)
        self.assertEqual(R5.last_row(b), row0)                              # 줄은 10:00의 값 그대로다
        return row0

    def test_row_is_rewritten_even_when_yesterdays_bar_is_late(self):
        """든 몫이 모두 어제 종가 단일가로 매겨져 있으면 끝 돈을 일봉 없이도 안다. 고치기 전에는 '든 것이 있고 일봉이 없다'며 틀린 줄을 뒀다."""
        row0 = self.setup_day()
        n0 = len(self.notes)
        b = self.book(D2, prev(D0), closed=lambda d: False)                 # 어제(D1)의 일봉이 아직 없다
        for k in ("gen", "pen"):
            a = b.s["acc"][k]
            self.assertEqual(a["eq"][-1][0], D1)
            self.assertEqual(round(a["eq0"]), a["eq"][-1][1], k)
        self.assertNotEqual(R5.last_row(b)[1], row0[1])
        al = [m for m in self.alerts(n0) if "끝 돈을 다시 적음" in m]
        self.assertEqual(len(al), 2, self.alerts(n0))
        self.assertTrue(all("종가 단일가를 받았다" in m for m in al), al)

    def test_lot_without_the_closing_print_still_waits_for_the_bar(self):
        """종가를 받지 못한 몫이 있으면 일봉 없이는 다시 적지 않는다(값을 모른다): 전과 같다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_tick(G, S("100000"), 3900, 3905, 3900)
        b.finish()
        row0 = list(R5.last_row(b))
        b = self.book(D1, prev(D0))                                         # 다시 떴지만 종가를 받지 못하고 죽음
        b.on_tick(G, S("140000"), 3700, 3705, 3700)
        b.save()                                                            # 그 값이 파일에 남아야 끝 줄과 어긋난다(없으면 '일봉을 기다린다'는 조건을 빼도 통과했다. 검토 7)
        self.assertNotEqual(round(b._eq(b.s["acc"]["gen"])), row0[1])
        n0 = len(self.notes)
        b2 = self.book(D2, prev(D0), closed=lambda d: False)
        self.assertEqual(R5.last_row(b2), row0)
        self.assertFalse(any("다시 적음" in m for m in self.alerts(n0)))


# ================================================================ 기록
class Flaky:
    """기록 파일 흉내: 반만 쓰고 실패 · 통째로 실패."""

    def __init__(self, f):
        self.f, self.mode = f, None

    def write(self, b):
        if self.mode == "fail":
            raise OSError(28, "No space left on device")
        if self.mode == "half":
            self.mode = "fail"
            return self.f.write(b[:len(b) // 2])
        return self.f.write(b)

    def tell(self):
        return self.f.tell()

    def truncate(self, n):
        return self.f.truncate(n)

    def seek(self, n):
        return self.f.seek(n)

    def close(self):
        self.f.close()


class LogIsAllOrNothing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = SH.Log(os.path.join(self.tmp.name, "log.jsonl"))
        self.addCleanup(self.log.close)

    def lines(self):
        with open(self.log.path, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_failed_line_leaves_nothing_behind(self):
        for i in range(3):
            self.log.w(S("090000") + i, "tick", n=i)
        fk = self.log.f = Flaky(self.log.f)
        for mode in ("fail", "half"):
            fk.mode = mode
            for _ in range(30):                                             # 같은 줄을 서른 번 다시 적어 본다(빚진 알림을 1초마다 다시 적는 것처럼)
                with self.assertRaises(OSError):
                    self.log.w(S("090010"), "book_alert", msg="한글 알림 — 적지 못한다")
            self.assertEqual((self.log.seq, len(self.log.rows), len(self.lines())), (3, 3, 3), mode)
        fk.mode = None
        self.log.w(S("090011"), "book_alert", msg="한글 알림 — 적지 못한다")
        self.log.w(S("090012"), "tick", n=9)
        rows = [json.loads(x) for x in self.lines()]                        # 반쪽 줄이 없다(모두 읽힌다)
        self.assertEqual([r["seq"] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual(sum(r["kind"] == "book_alert" for r in rows), 1)   # 한꺼번에 쏟아지지 않는다
        self.assertTrue(SH.verify_log(self.log.path))

    def test_bytes_are_what_they_were(self):
        """버퍼를 없앴어도 파일의 모양은 전과 같다(UTF-8, 줄마다 \\n, 앞 줄의 해시)."""
        r1 = self.log.w(S("090000"), "start", msg="시작 — 가")
        r2 = self.log.w(None, "alert", msg="알림")
        with open(self.log.path, "rb") as f:
            raw = f.read()
        self.assertEqual(raw, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in (r1, r2)).encode("utf-8"))
        self.assertEqual(r1["prev"], "0" * 16)
        self.assertEqual(r2["t"], None)
        self.assertTrue(SH.verify_log(self.log.path))

    @unittest.skipUnless(sys.platform == "darwin", "RLIMIT_FSIZE로 진짜 쓰기 실패를 낸다")
    def test_real_write_failure(self):
        """진짜 파일에서: 파일 크기 한도에 걸려 쓰기가 실패하는 동안 줄이 쌓이지 않고, 풀리면 이어서 적힌다(따로 띄운 파이썬에서)."""
        code = r'''
import json, os, resource, sys
sys.path.insert(0, sys.argv[1])
from live import shadow as SH
log = SH.Log(sys.argv[2])
for i in range(50):
    log.w(1, "pad", x="x" * 100)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, (os.path.getsize(log.path) + 40, hard))    # 다음 줄은 40바이트만 들어간다(반쪽 줄)
bad = 0
for i in range(25):
    try:
        log.w(2, "book_alert", msg="적지 못하는 알림 %s" % ("가" * 60))
    except OSError:
        bad += 1
resource.setrlimit(resource.RLIMIT_FSIZE, (hard, hard))
log.w(3, "book_alert", msg="적지 못하는 알림")
log.w(4, "end")
log.close()
rows = [json.loads(x) for x in open(log.path, encoding="utf-8")]
print(bad, len(rows), sum(r["kind"] == "book_alert" for r in rows), SH.verify_log(log.path), rows[-1]["seq"])
'''
        r = subprocess.run([sys.executable, "-c", code, ROOT, os.path.join(self.tmp.name, "real.jsonl")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["25", "52", "1", "True", "52"], r.stdout + r.stderr)


# ================================================================ 화면
class Reader(unittest.TestCase):
    def live(self, rows, day="20261228"):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "shadow_%s_live.jsonl" % day)
            with open(p, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            return [a["msg"] for a in WB._sh_live([p], day, tmp)["alerts"]]

    def test_ledger_switched_off_alert_survives_the_cut(self):
        """'장부 오류 → 장부를 끈다'는 장부가 아니라 실시간 프로그램이 적는 알림이다: 장부 알림만 골라 남겨서, 그 뒤의 알림 여섯에 밀려 사라졌다."""
        for msg in ("장부 오류(on_tick — AssertionError: 현금이 마이너스) → 오늘은 장부를 끈다. 그림자 매매는 계속한다.",
                    "장부를 열지 못해 장부 없이 돈다(RuntimeError: 장부 파일을 읽지 못함)"):
            rows = [{"kind": "start", "t": "08:36:00"}, {"kind": "alert", "t": "10:00:00", "msg": msg}]
            rows += [{"kind": "alert", "t": "11:%02d:00" % i, "msg": "연결 끊김 %d" % i} for i in range(9)]
            msgs = self.live(rows)
            self.assertIn(msg, msgs)
            self.assertEqual(len(msgs), 7)                                  # 남기는 하나 + 마지막 여섯
            self.assertEqual(msgs[0], msg)                                  # 시간 순서 그대로

    def test_late_alert_from_another_day_is_kept(self):
        stale = "일반: 들고 있는데 233740 체결이 30초째 없음 — 손실 한도를 잴 수 없다"
        rows = [{"kind": "start", "t": "08:36:00"}]
        rows += [{"kind": "book_alert", "t": "09:%02d:00" % i, "msg": stale} for i in range(12)]        # 앞에 장부 알림이 열 넘게 있어야 '앞 10 · 뒤 20'에 저절로 들지 않는다(검토 7: 맨 앞에 두면 남기는 말을 빼도 통과했다)
        rows += [{"kind": "book_alert", "t": "09:30:00", "msg": "20261224에 적지 못한 알림 — 밤 판정을 하지 못해 사지 않음: 재료 없음"}]
        rows += [{"kind": "book_alert", "t": "10:%02d:00" % i, "msg": stale} for i in range(40)]
        msgs = self.live(rows)
        self.assertEqual(sum("적지 못한 알림" in m for m in msgs), 1)
        self.assertEqual(len(msgs), 31)                                     # 앞 10 + 뒤 20 + 남기는 하나


# ================================================================ 점검
class LateCheckAlerts(unittest.TestCase):
    def row(self, name, st=PF.FAIL, todo=""):
        return {"name": name, "st": st, "msg": name + " 안 됨", "todo": todo}

    def ring(self, path, now, bad, stage="late"):
        """알림을 실제로 보내 보고(파일에만) 울린 것의 줄 이름을 돌려준다."""
        out = []
        for level, msg, key in PF.alerts_for(stage, "20261228", bad):
            r = NT.send(level, "장 전 점검", msg, key=key, source="preflight", now=now, path=path, sinks=())
            if not r.get("muted"):
                out.append(msg.split(": ", 1)[1].split(" — ")[0])
        return out

    def test_resolving_one_by_one_does_not_ring_again(self):
        """프로그램 · 시세 받기 · 판정 준비가 한꺼번에 걸렸다가 하나씩 풀린다: 전에는 풀릴 때마다 남은 것이 새 이름으로 다시 울렸다."""
        with tempfile.TemporaryDirectory() as tmp:
            p, t0 = os.path.join(tmp, "notify.jsonl"), 1_800_000_000.0
            a, b, c = self.row("프로그램"), self.row("시세 받기"), self.row("판정 준비", PF.WARN)
            self.assertEqual(self.ring(p, t0, [a, b, c]), ["프로그램", "시세 받기", "판정 준비"])
            self.assertEqual(self.ring(p, t0 + 60, [a, c]), [])
            self.assertEqual(self.ring(p, t0 + 120, [c]), [])
            self.assertEqual(self.ring(p, t0 + 180, [self.row("망"), c]), ["망"])                  # 새로 걸린 줄은 바로 울린다
            self.assertEqual(self.ring(p, t0 + 240, [self.row("판정 준비", PF.FAIL)]), ["판정 준비"])   # 더 급해진 줄도
            self.assertEqual(self.ring(p, t0 + 240 + 601, [self.row("판정 준비", PF.FAIL)]), ["판정 준비"])   # 10분이 지나도 그대로면 다시

    def test_levels_and_the_cap(self):
        rows = [self.row("가"), self.row("나", PF.WARN, "할 일"), self.row("다"), self.row("라"), self.row("마"), self.row("바")]
        out = PF.alerts_for("late", "20261228", rows)
        self.assertEqual([x[0] for x in out], ["crit", "warn", "crit", "crit", "crit", "crit"])   # '안 됨'은 몇 줄이든 줄마다 따로 울린다(검토 7: 넷까지만 띄우면 다섯째가 묻힌다. tests/test_rev7.py)
        self.assertEqual(len({x[2] for x in out}), 6)
        self.assertIn("주의: 나 — 할 일", out[1][1])
        self.assertFalse(any("그 밖에" in x[1] for x in out))
        self.assertTrue(all(x[2].startswith("preflight-20261228-late-") for x in out))
        self.assertEqual(PF.alerts_for("late", "20261228", []), [])

    def test_eve_and_early_stay_one_alert(self):
        rows = [self.row("가"), self.row("나", PF.WARN, "할 일")]
        for stage in ("eve", "early"):
            out = PF.alerts_for(stage, "20261228", rows)
            self.assertEqual(len(out), 1)
            self.assertEqual((out[0][0], out[0][2]), ("crit", "preflight-20261228-" + stage))
            self.assertIn("안 됨 1 · 주의 1: 가 — 가 안 됨 / 나 — 할 일", out[0][1])
        self.assertEqual(PF.alerts_for("eve", "20261228", [self.row("나", PF.WARN)])[0][0], "warn")


class DemoDayWording(TP.Base):
    def test_health_does_not_say_never(self):
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        self.w("collect/data/shadow/run_20261223.txt", "== 08:35:01 띄움(pid 700)\n== 08:35:20 그림자 매매 시작(주문 없음, 시세만 받음)\n!! 14:10:00 그림자 매매가 장중에 죽음(끝난 값 1) — 연달아 1번째(오늘 1번째)\n"
               "!! 15:30:10 키움 등록이 모의 서버인 채로 장이 끝남 — 모의로 바뀐 뒤로는 붙지 못했다\n== 15:30:10 끝(모의 등록이라 붙지 못함). 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n")
        s = H.status(self.root, "20261223", day0 + S("153100"), S("153100"), [], 2, False)
        self.assertEqual(s["state"], "done")
        self.assertIn("모의 서버인 채로 끝남", s["msg"])
        self.assertNotIn("한 번도", s["msg"])


# ================================================================ 실행
class HoursTable(unittest.TestCase):
    """띄우는 스크립트 안의 그날 시각 표 = live/preflight.py의 표(= python3 -m live.preflight --hours)."""

    def setUp(self):
        with open(os.path.join(ROOT, "live", "run_shadow.sh"), encoding="utf-8") as f:
            sh = f.read()
        m = re.search(r"(?ms)^# HOURS-BEGIN\n(.*?)^# HOURS-END$", sh)
        self.assertTrue(m)
        self.block = m.group(1)

    def want(self, day):
        o, c = PF.hours(day)
        return " ".join("%02d%02d" % (x // 3600, x // 60 % 60) for x in (c, o - 600, o + 300, c - 1200))

    def test_every_special_day_and_ordinary_days(self):
        special = sorted(set(PF.LATE_OPEN) | set(PF.LATE_CLOSE))
        self.assertTrue(special)
        for day in special + ["20261228", "20261230", "20270105", "20271117", "20271119", "20280103"]:
            r = subprocess.run(["/bin/bash", "-c", 'set -u\nD="$1"\n' + self.block + '\necho "$CL $B1 $B2 $B3"', "x", day], capture_output=True, text=True)
            self.assertEqual((r.stdout.strip(), r.stderr), (self.want(day), ""), day)

    def test_table_lists_exactly_the_special_days(self):
        self.assertEqual(sorted(re.findall(r"(?m)^\s*(\d{8})\)", self.block)), sorted(set(PF.LATE_OPEN) | set(PF.LATE_CLOSE)))

    def test_launcher_asks_nothing_before_its_first_line(self):
        """'띄움' 줄 앞에서는 파이썬을 부르지 않는다(멈추면 생존 확인이 종일 '띄우는 중'으로 읽는다)."""
        with open(os.path.join(ROOT, "live", "run_shadow.sh"), encoding="utf-8") as f:
            head = f.read().split('echo "== $(date +%T) 띄움(pid $$)"')[0]
        code = "\n".join(x.split("#")[0] for x in head.splitlines() if not x.lstrip().startswith("#"))
        self.assertNotIn("python", code.replace('say() { python3 -m live.notify', ""))


@unittest.skipUnless(sys.platform == "darwin" and os.path.exists("/bin/date"), "맥의 date · bash 3.2로 띄우는 스크립트를 돌린다")
class Launcher(R4.LauncherBox):
    def sleeps(self, r):
        return [x for x in r["calls"] if x.startswith("sleep") and x != "sleep 2"]

    # ---- 다시 띄우기의 한도
    def test_two_minute_outage_around_the_open_is_survived(self):
        """08:59:55부터 2분 남짓 뜨자마자 죽는다. '검토 5'의 고침(여는 시각 둘레는 10초씩)은 횟수 한도를 그대로 둬 09:00:45에 그날을 끝냈다.
        이제는 처음 다섯 번은 10초씩, 그 뒤 20 · 30 · 40 · 50초로 늘려 기다린 합이 보통 때와 같은 190초를 채울 때까지 띄운다."""
        r = self.run_sh("20261228 085900", "085955 1\n" + "+0 1\n" * 7 + "154005 0\n")
        lives = self.lives(r)
        self.assertEqual(len(lives), 9, r["log"])
        self.assertEqual(self.sleeps(r), ["sleep %d" % n for n in (10, 10, 10, 10, 10, 20, 30, 40)])
        self.assertGreaterEqual(lives[-1][:8], "09:02:00")                  # 2분 뒤에도 띄우고 있다
        self.assertLess(lives[5][:8], "09:00:50")                           # 처음 다섯 번은 빠르다
        self.assertNotIn("[died-final]", r["notify"])
        self.assertEqual(r["notify"].count("[died]"), 8)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")

    def test_first_restarts_around_the_open_are_still_quick(self):
        r = self.run_sh("20261228 085730", "+0 1\n+0 1\n154005 0\n")
        self.assertEqual(self.sleeps(r), ["sleep 10", "sleep 10"])
        self.assertLess(self.lives(r)[-1][:8], "08:58:10")

    def test_gives_up_after_the_same_total_wait(self):
        r = self.run_sh("20261228 085900", "085955 1\n" + "+0 1\n" * 9)
        self.assertEqual(len(self.lives(r)), 10)
        self.assertEqual(self.sleeps(r), ["sleep %d" % n for n in (10, 10, 10, 10, 10, 20, 30, 40, 50)])   # 합 190초 = 보통 때의 10 + 20 + 40 + 60 + 60
        self.assertIn("연달아 10번째라 다시 띄우지 않는다", r["notify"])
        self.assertEqual(r["notify"].count("[died-final]"), 1)
        self.assertEqual(r["notify"].count("[died]"), 9)

    def test_away_from_the_open_it_is_as_before(self):
        r = self.run_sh("20261228 100000", "+3 1\n" * 6)
        self.assertEqual(len(self.lives(r)), 6)
        self.assertEqual(self.sleeps(r), ["sleep %d" % n for n in (10, 20, 40, 60, 60)])
        self.assertIn("연달아 6번째라 다시 띄우지 않는다", r["notify"])

    def test_long_run_starts_the_count_and_the_wait_again(self):
        r = self.run_sh("20261228 085900", "085955 1\n+0 1\n+0 1\n+3600 1\n+0 1\n154005 0\n")
        self.assertEqual(self.sleeps(r), ["sleep 10", "sleep 10", "sleep 10", "sleep 10", "sleep 20"])   # 한 시간 돈 뒤의 죽음은 처음으로 센다(10:0x는 여는 시각 둘레가 아니다)
        self.assertNotIn("[died-final]", r["notify"])

    # ---- 모의 등록
    def test_demo_first_seen_after_the_close_rings(self):
        """15:29:50에 죽고 10초 뒤 다시 뜨는데 그새 등록이 모의로 바뀌어 있다(끝난 값 3을 닫는 시각 뒤에 처음 봄): 전에는 아무 알림도 가지 않았다."""
        r = self.run_sh("20261228 083500", "152950 1\n+0 3\n")
        self.assertIn("모의 서버인 채로 장이 끝남 — 모의로 바뀐 뒤로는 붙지 못했다", r["log"])
        self.assertNotIn("한 번도", r["log"])
        self.assertRegex(r["log"], r"(?m)^== 15:30:0\d 끝\(모의 등록이라 붙지 못함\)\. ")
        self.assertEqual(r["notify"].count("[server]"), 1)
        self.assertIn("장 끝 무렵", [x for x in r["notify"].splitlines() if "[server]" in x][0])
        self.assertIn("[crit]", [x for x in r["notify"].splitlines() if "[server]" in x][0])

    def test_demo_seen_before_the_close_rings_once(self):
        r = self.run_sh("20261228 083500", "152900 3\n153035 3\n")
        self.assertEqual(r["notify"].count("[server]"), 1)
        self.assertNotIn("장 끝 무렵", r["notify"])

    # ---- --test
    def run_args(self, start, *args, **env):
        now = subprocess.run(["/bin/date", "-j", "-f", "%Y%m%d %H%M%S", start, "+%s"], capture_output=True, text=True, check=True).stdout.strip()
        self.put("ctl/now", now + "\n")
        self.put("ctl/runs", "154005 0\n")
        self.put("ctl/calls.log", "")
        e = dict({"HOME": os.path.join(self.w, "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "ko_KR.UTF-8"}, **env)
        r = subprocess.run(["/bin/bash", os.path.join(self.w, "repo", "live", "run_shadow.sh")] + list(args), env=e, capture_output=True, text=True, timeout=60)
        return r, self.get("ctl/calls.log")

    def test_test_flag_alone_is_refused(self):
        """손으로 --test 만 주면 진짜 실행이 뜨는데 명령줄은 시험처럼 보였다(생존 확인이 그 스크립트를 세지 않는다)."""
        r, calls = self.run_args("20261228 100000", "--test")
        self.assertEqual(r.returncode, 2)
        self.assertIn("SHADOW_UNTIL=HHMMSS", r.stderr)
        self.assertEqual(calls, "")
        self.assertFalse(os.path.exists(os.path.join(self.w, "repo", "collect")))    # 아무것도 만들지 않았다

    def test_test_run_still_works(self):
        r, calls = self.run_args("20261228 100000", SHADOW_UNTIL="100500")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls.count(" live --test --until 100500"), 1)

    # ---- 읽는 사이에 끝난 프로세스
    def test_process_gone_after_its_start_was_read(self):
        """뜬 날은 읽혔는데 명령줄을 읽기 전에 끝난 시험 실행: 전에는 '오늘 뜬 진짜'로 읽혀 '이미 돌고 있음'으로 그만뒀다(그날 실행 없음)."""
        p = self.dummy(R4.TEST_CMD)
        p.kill()
        p.wait()
        os.remove(os.path.join(self.w, "ctl", "ps_cmd_%d" % p.pid))        # 뜬 날(ps_lstart)은 남아 있다
        self.put("ctl/pgrep_out", "%d\n" % p.pid)
        r = self.run_sh("20261228 083500", "154005 0\n")
        self.assertNotIn("이미 돌고 있음", r["log"])
        self.assertEqual(len(self.lives(r)), 1)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")

    def orphan(self):
        """이 시험의 자식이 아닌 프로세스(끝나면 곧바로 사라진다. 자식이면 거둘 때까지 남아 kill -0이 듣는다)."""
        pid = int(subprocess.run(["/bin/sh", "-c", "/bin/sleep 120 > /dev/null 2>&1 & echo $!"], capture_output=True, text=True, check=True).stdout)

        def reap():
            try:
                os.kill(pid, 9)
            except OSError:
                pass
        self.addCleanup(reap)
        return pid

    def test_holder_gone_while_its_command_was_read(self):
        """자물쇠를 쥔 것을 가릴 때: 살아 있는지 본 뒤 명령줄을 읽기 전에 끝난 시험 실행은 '진짜'로 세어져 말없이 그만뒀다. 이제는 명령줄을 읽은 뒤에 보고,
        그렇게 해서 살아 있는 것이 하나도 없으면 한 번 더 띄운다."""
        pid = self.orphan()
        self.put("ctl/ps_lstart_%d" % pid, "Mon Dec 28 08:31:00 2026\n")
        self.put("stubs/ps", '''#!/bin/bash
CTL="$(dirname "$0")/../ctl"
pid="${@: -1}"
case "$*" in
  *"command="*)
    if [ -f "$CTL/arm" ] && [ "$pid" = "$(cat "$CTL/arm")" ]; then      # 명령줄을 읽으려는 바로 그때 끝난다
      kill -9 "$pid" 2> /dev/null
      for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do kill -0 "$pid" 2> /dev/null || break; /bin/sleep 0.1; done
      exit 0
    fi
    cat "$CTL/ps_cmd_$pid" 2> /dev/null ;;
  *) cat "$CTL/ps_lstart_$pid" 2> /dev/null ;;
esac
''', 0o755)
        self.put("ctl/arm", "%d\n" % pid)
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % pid)                      # 띄우기 앞 · 시험 찾기에는 안 보이고, 자물쇠를 쥔 것을 찾을 때 보인다
        r = self.run_sh("20261228 083500", "+3 4\n154005 0\n")
        self.assertNotIn("이미 도는 그림자 매매가 있어", r["log"])
        # 살아 있는 것이 하나도 없다 = 자물쇠는 이미 풀렸다 → 한 번 더 띄운다. '검토 6'의 고침은 여기서 '오늘은 돌지 않는다'로 그만뒀고 이 시험이 그 결과를 굳혀 두었다(검토 7)
        self.assertIn("자물쇠를 쥐었던 그림자 매매가 그새 끝남 — 한 번 더 띄운다", r["log"])
        self.assertNotIn("자물쇠는 잡혀 있는데", r["log"])
        self.assertEqual(len(self.lives(r)), 2)
        self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
        self.assertEqual(r["notify"], "")


if __name__ == "__main__":
    unittest.main()
