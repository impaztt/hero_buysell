"""고친 것만 본 셋째 검토(팀 8 검토 7: '검토 6'의 고침을 다시 본 두 검토)에서 나온 열 가지와 뒤처리 하나.

기록(live/shadow.py Log): 적지 못한 줄을 버리던 것(가상 주문 · 체결 줄이 기록에서 영영 빠짐), 반쪽 줄을 지우지 못하면 다음 줄이 그 뒤에 붙던 것,
  읽을 수 없는 줄에서 verify_log가 오류를 내던 것.
장부(live/book.py): 못 적은 알림이 '다음 저장' 때에야 파일에 남던 것(한도에 닿은 뒤 주문 줄에서 죽으면 한도만 남고 알림이 없다 · 저장할 일이 없는 낮 ·
  체결도 지수도 없이 끝난 날), 갚은 뒤 빈 묶음이 파일에 남던 것.
실시간(live/shadow.py ShadowDay): 판정 · 시가 줄을 적지 못하면 장부가 그 판정 · 시가를 영영 모르던 것, 가상 매수 줄.
실행(live/run_shadow.sh): 끝났지만 거두지 않은 프로세스를 '도는 진짜'로 세던 것, 자물쇠를 쥔 것이 읽는 사이에 끝나면 그날을 그만두던 것(tests/test_rev6.py에서 고침),
  실전으로 한 번 붙은 뒤의 모의 등록에 말이 없던 것, --test 가 첫 인자가 아니면 막지 못하던 것.
점검(live/preflight.py): OFF · STOP 두 줄의 이름이 같아 둘째 알림이 묻히던 것, 다섯째로 걸린 줄이 울리지 않던 것, 2028년 첫 거래일.
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

from live import book as BK
from live import notify as NT
from live import preflight as PF
from live import shadow as SH
from tests import test_chaos as CH
from tests import test_rev4 as R4

S, G, P, K = R4.S, R4.G, R4.P, CH.K
D0, D1, D2, D3 = R4.D0, R4.D1, R4.D2, R4.D3
prev = R4.prev


class Flaky:
    """기록 파일 흉내. fail: match가 든 줄의 쓰기를 이만큼 실패시킨다(half면 반만 쓰고). cut: 지우기(truncate)를 이만큼 실패시킨다."""

    def __init__(self, f):
        self.f, self.fail, self.match, self.half, self.cut = f, 0, b"", False, 0

    def write(self, b):
        if self.fail and self.match in b:
            self.fail -= 1
            if self.half:
                self.f.write(b[:len(b) // 2])
            raise OSError(28, "No space left on device")
        return self.f.write(b)

    def tell(self):
        return self.f.tell()

    def truncate(self, n):
        if self.cut:
            self.cut -= 1
            raise OSError(5, "Input/output error")
        return self.f.truncate(n)

    def seek(self, n, whence=0):
        return self.f.seek(n, whence)

    def close(self):
        self.f.close()


# ================================================================ 기록
class LogKeepsWhatItCouldNotWrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = SH.Log(os.path.join(self.tmp.name, "log.jsonl"))
        self.addCleanup(self.log.close)
        self.fk = self.log.f = Flaky(self.log.f)

    def lines(self):
        with open(self.log.path, encoding="utf-8") as f:
            return f.read().splitlines()

    def rows(self):
        return [json.loads(x) for x in self.lines()]

    def test_order_and_fill_lines_come_out_later_once_and_in_order(self):
        """가상 주문 · 체결 줄은 장부가 다시 적지 않는다(장부 파일에는 이미 있다): '검토 6'의 고침 뒤로는 쓰기가 한 번 실패하면 기록에서 영영 빠졌다."""
        self.log.w(S("090000"), "start")
        self.fk.fail = 99
        for kind, kw in (("book_order", {"id": "가"}), ("book_fill", {"px": 4000}), ("virtual_order", {"code": G})):
            with self.assertRaises(OSError):                                # 적는 쪽은 전처럼 오류를 받는다(장부는 파일에서 다시 읽어 이어 간다)
                self.log.w(S("090010"), kind, **kw)
        self.assertEqual((len(self.lines()), self.log.seq, len(self.log.late)), (1, 1, 3))   # 파일 · 번호는 그대로, 줄은 들고 있다
        self.fk.fail = 0
        self.log.w(S("090020"), "alert", msg="다음 줄")
        rows = self.rows()
        self.assertEqual([r["kind"] for r in rows], ["start", "book_order", "book_fill", "virtual_order", "alert"])
        self.assertEqual([r["seq"] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual((rows[1]["t"], rows[1]["id"]), ("09:00:10", "가"))  # 시각은 그 일이 있던 때의 것
        self.assertEqual(self.log.late, [])
        self.assertTrue(SH.verify_log(self.log.path))
        self.log.w(S("090030"), "tick")
        self.assertEqual(len(self.lines()), 6)                              # 다시 나오지 않는다

    def test_order_is_kept_while_it_keeps_failing(self):
        self.fk.fail = 2
        for name in ("가", "나"):
            with self.assertRaises(OSError):                                # '나'를 적으려 할 때 먼저 '가'를 다시 적다가 또 실패한다
                self.log.w(1, "book_order", id=name)
        self.log.w(2, "book_order", id="다")
        self.assertEqual([r["id"] for r in self.rows()], ["가", "나", "다"])
        self.assertTrue(SH.verify_log(self.log.path))

    def test_ledger_alert_is_not_kept(self):
        """장부의 알림은 장부가 빚으로 두고 스스로 다시 적는다: 여기서도 들고 있으면 두 번 적힌다."""
        self.fk.fail = 3
        for _ in range(3):
            with self.assertRaises(OSError):
                self.log.w(S("090010"), "book_alert", msg="장부가 다시 적는 알림")
        self.assertEqual(self.log.late, [])
        self.log.w(S("090011"), "book_alert", msg="장부가 다시 적는 알림")
        self.assertEqual(sum(r["kind"] == "book_alert" for r in self.rows()), 1)

    def test_too_many_kept_lines(self):
        self.log.KEEP = 5
        self.fk.fail = 99
        for i in range(8):
            with self.assertRaises(OSError):
                self.log.w(S("090000") + i, "gap", n=i)
        self.assertEqual(([x[2]["n"] for x in self.log.late], self.log.lost), ([3, 4, 5, 6, 7], 3))
        self.fk.fail = 0
        self.log.w(S("090100"), "end")
        rows = self.rows()
        self.assertEqual([r["kind"] for r in rows], ["gap"] * 5 + ["alert", "end"])
        self.assertIn("오래된 3줄을 버림", rows[5]["msg"])                   # 말없이 버리지 않는다
        self.assertEqual(self.log.lost, 0)
        self.assertTrue(SH.verify_log(self.log.path))

    def test_close_writes_what_is_left(self):
        self.fk.fail = 1
        with self.assertRaises(OSError):
            self.log.w(1, "book_fill", px=4000)
        self.log.close()
        self.assertEqual([r["kind"] for r in self.rows()], ["book_fill"])
        self.log.close()                                                    # 두 번 닫아도 된다

    def test_half_line_that_could_not_be_erased_is_erased_next_time(self):
        self.log.w(1, "a")
        self.fk.fail, self.fk.half, self.fk.cut = 1, True, 1
        with self.assertRaises(OSError):
            self.log.w(2, "book_order", id="반만 적힌 줄")
        self.assertIsNotNone(self.log.torn)
        with open(self.log.path, "rb") as f:
            self.assertFalse(f.read().endswith(b"\n"))                      # 반쪽 줄이 남아 있다
        self.log.w(3, "c")
        self.assertEqual([r["kind"] for r in self.rows()], ["a", "book_order", "c"])
        self.assertIsNone(self.log.torn)
        self.assertTrue(SH.verify_log(self.log.path))

    def test_half_line_that_can_never_be_erased_does_not_swallow_the_next_line(self):
        """입출력 오류로 지우기도 안 되는 때: 전에는 다음 줄이 반쪽 줄 뒤에 붙어 읽을 수 없는 한 줄이 됐고, verify_log가 오류를 내 그날의 요약을 쓰지 못했다."""
        self.log.w(1, "a")
        self.fk.fail, self.fk.half, self.fk.cut = 1, True, 99
        with self.assertRaises(OSError):
            self.log.w(2, "book_alert", msg="반만 적힌 줄")
        self.log.w(3, "c")
        self.log.w(4, "d")
        lines = self.lines()
        self.assertEqual(len(lines), 4)
        self.assertEqual([json.loads(x)["kind"] for i, x in enumerate(lines) if i != 1], ["a", "c", "d"])
        with self.assertRaises(ValueError):
            json.loads(lines[1])
        self.assertIs(SH.verify_log(self.log.path), False)                  # 오류를 내지 않고 '온전하지 않다'고 답한다


# ================================================================ 장부
class DebtsReachTheFile(R4.Base):
    def failing(self, kind, match="", times=99):
        st = {"n": 0, "on": False}

        def note(k, t, **kw):
            if st["on"] and k == kind and match in str(kw) and st["n"] < times:
                st["n"] += 1
                raise OSError(28, "No space left on device")
            self.notes.append((k, kw))
        return note, st

    def file(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_limit_alert_survives_dying_on_the_order_line(self):
        """한도에 닿음 → 한도 · 전량 매도를 저장 → 주문 줄을 적다가 쓰기 실패 → 죽음. 전에는 파일에 한도만 남고 알림(빚)은 메모리에만 있어 다시 켜도 알림이 없었다."""
        note, st = self.failing("book_order", "매도")
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        b.on_tick(G, S("100000"), 3590, 3595, 3590)                         # −10%대: 알리기만
        st["on"] = True
        with self.assertRaises(OSError):
            b.on_tick(G, S("110000"), 3190, 3195, 3190)                     # −20%대: 한도
        f = self.file()
        self.assertTrue(f["acc"]["gen"]["halted"])
        self.assertEqual(list(f.get("owed") or {}), ["halt:gen:" + D1])     # 한도와 같은 저장에 빚이 실렸다
        self.assertFalse(any("모두 팔고" in m for m in self.alerts()))
        n0 = len(self.notes)
        b2 = self.book(D1, prev(D0))                                        # 다시 뜸
        b2.on_clock(S("110005"))
        b2.on_clock(S("110010"))
        self.assertEqual(sum("모두 팔고" in m for m in self.alerts(n0)), 1, self.alerts(n0))
        self.assertNotIn("owed", self.file())                               # 갚은 뒤에는 빈 묶음도 남기지 않는다

    def test_written_limit_alert_leaves_nothing_in_the_file(self):
        """쓰기가 실패하지 않는 보통 날: 알림은 한 번 적히고 파일에는 빚이 남지 않는다(파일의 모양이 전과 같다)."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b.on_tick(G, S("100000"), 3590, 3595, 3590)
        b.on_tick(G, S("110000"), 3190, 3195, 3190)
        b.on_tick(G, S("110001"), 3185, 3190, 3185)
        self.assertEqual((sum("한도는" in m for m in self.alerts()), sum("모두 팔고" in m for m in self.alerts())), (1, 1))
        self.assertNotIn("owed", self.file())
        self.assertEqual((b.owed, b.s["acc"]["gen"]["legs"]), ({}, {}))

    def test_plain_alert_debt_is_saved_within_a_second(self):
        """들고만 있는 낮에는 저장할 일이 없다: '체결이 없음' 알림을 적지 못한 채 죽으면 빚이 사라졌다(다음 저장 때에야 파일에 남았다)."""
        note, st = self.failing("book_alert", "초째 없음")
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        st["on"] = True
        t = S("090015") + BK.LIMIT["stale_sec"] + 1
        b.on_clock(t)                                                       # 알림을 적지 못함
        self.assertEqual(len(b.owed), 2)
        b.on_clock(t + 1)                                                   # 다음 시계의 첫머리: 다시 적어 보고, 안 되면 파일에 남긴다
        self.assertEqual(sorted(self.file().get("owed") or {}), sorted(b.owed))
        n0 = len(self.notes)
        b2 = self.book(D1, prev(D0))                                        # 죽었다 다시 뜸
        b2.on_clock(t + 5)
        b2.on_clock(t + 6)
        self.assertEqual(sorted(m.split(":")[0] for m in self.alerts(n0) if "초째 없음" in m), ["일반", "퇴직연금"])
        self.assertFalse(any(k.startswith("stale:") and "None" not in k for k in (self.file().get("owed") or {})))

    def test_last_call(self):
        note, st = self.failing("book_alert", "알림 하나", times=2)
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        st["on"] = True
        b.tell("x:1", S("100000"), "알림 하나")                              # 실패 1
        self.assertIn("x:1", b.owed)
        b.last_call()                                                       # 실패 2 → 셋째에 적힌다
        self.assertEqual((b.owed, self.alerts().count("알림 하나")), ({}, 1))
        self.assertNotIn("owed", self.file())
        note, st = self.failing("book_alert", "알림 둘")
        b = self.book(D1, prev(D0), note=note)
        st["on"] = True
        b.tell("x:2", None, "알림 둘")
        self.assertNotIn("owed", self.file())
        b.last_call()                                                       # 끝내 못 적으면 파일에 남는다
        self.assertEqual(list(self.file()["owed"]), ["x:2"])

    def test_adopted_debt_rides_on_the_next_save(self):
        """쓰기 오류 뒤 파일에서 다시 읽은 장부는 앞 장부가 저장하지 못한 빚을 이어받아, 다시 한 일의 저장에 같이 싣는다(시계 · 체결이 아닌 일은 빚을 따로 저장하지 않는다)."""
        note, st = self.failing("book_alert", "알림 하나")
        old = self.book(D1, prev(D0), note=note)
        self.buy_day(old)
        st["on"] = True
        old.tell("x:1", S("100000"), "알림 하나")
        self.assertNotIn("owed", self.file())
        new = self.book(D1, prev(D0), note=note)
        new.adopt(old)
        new.save()
        self.assertEqual(list(self.file()["owed"]), ["x:1"])

    def test_debt_carried_over_two_days_says_its_day_once(self):
        note, st = self.failing("book_alert", "밤 판정을")
        b = self.book(D1, prev(D0), note=note)
        self.buy_day(b)
        st["on"] = True
        b.on_clock(S("154000"))
        b.finish()
        b = self.book(D2, prev(D1), closed=lambda d: False, note=note)       # 다음 날도 온종일 적지 못한다
        b.on_clock(S("085000"))
        b.on_clock(S("154000"))
        b.finish()
        self.assertEqual(sorted(self.file()["owed"]), ["night?", "night?@" + D1])
        st["on"] = False
        n0 = len(self.notes)
        b = self.book(D3, prev(D2), closed=lambda d: False)
        b.on_clock(S("085000"))
        al = sorted(m for m in self.alerts(n0) if "밤 판정을" in m)
        self.assertEqual([m.split(" — ")[0] for m in al], [D1 + "에 적지 못한 알림", D2 + "에 적지 못한 알림"], al)
        self.assertTrue(all(m.count("적지 못한 알림") == 1 for m in al), al)   # 이틀을 넘겨도 '그날 것'이라는 말은 한 번
        self.assertNotIn("owed", self.file())


# ================================================================ 실시간
class LedgerHearsEvenIfTheLineFails(R4.Base):
    def day(self, kind, times=1, **kw):
        d = CH.Day(self, **kw)
        st, orig = {"n": times}, d.log.w

        def w(t, k, **kv):
            if k == kind and st["n"]:
                st["n"] -= 1
                raise OSError(28, "No space left on device")
            return orig(t, k, **kv)
        d.log.w = w
        return d

    def feed(self, d, hhmmss, *xs):
        """live()의 고리처럼: 체결 하나를 다루다 오류가 나면 건너뛰고 다음 것을 받는다."""
        d.now, bad = S(hhmmss), 0
        for x in xs or [("idle", S(hhmmss))]:
            try:
                d.d.feed(x)
            except OSError:
                bad += 1
        return bad

    def morning(self, d, g=4700.0, p=12000.0):
        bad = self.feed(d, "090005", CH.tk(K, "090005", 56000, 56000.0), CH.tk(G, "090005", g, g), CH.tk(P, "090005", p, p))
        bad += self.feed(d, "090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        for h in ("090031", "090032", "090040"):
            bad += self.feed(d, h, CH.tk(G, h, g), CH.tk(P, h, p), ("idle", S(h)))
        return bad

    def test_decision_reaches_the_ledger(self):
        """판정 줄을 적지 못한 날: 판정은 이미 정해져 다음 체결에서 다시 오지 않는다 → 전에는 장부가 그날의 판정을 영영 몰라 사지 않았다."""
        d = self.day("decision", path=self.path)
        self.assertEqual(self.morning(d), 1)
        self.assertIsNotNone(d.d.book)
        self.assertTrue((d.d.book.s["decision"] or {}).get("go"))
        self.assertEqual((sorted(d.legs("gen")), sorted(d.legs("pen"))), (["day"], ["day"]))

    def test_open_reaches_the_ledger(self):
        """밤 몫을 든 다음 날 시가 줄을 적지 못함: 시가는 다시 오지 않는다 → 전에는 장부가 시가 단일가에 팔지 못했다."""
        self.night_lot(D0, prev("20261211"))
        d = self.day("open", path=self.path, prev=prev(D0))
        self.feed(d, "085900")                                              # 시계: 시가 매도를 만든다
        self.assertEqual(sorted(d.legs("gen")), ["night"])
        self.assertEqual(self.feed(d, "090005", CH.tk(G, "090005", 4100.0, 4100.0)), 1)
        self.assertEqual(d.legs("gen"), {})
        tr = d.d.book.s["acc"]["gen"]["trades"][-1]
        self.assertEqual((tr["leg"], tr["sell"]), ("night", 4100.0))

    def test_virtual_buy_line_is_written_once(self):
        """Log가 적지 못한 줄을 들고 있다가 뒤에 적으므로, 자리(pos)를 줄보다 먼저 잡아야 한다: 줄이 먼저면 다음 체결에서 또 사려 들어 같은 줄이 두 번 남는다."""
        d = CH.Day(self)
        log = SH.Log(os.path.join(self.tmp.name, "log.jsonl"))
        self.addCleanup(log.close)
        d.log = d.d.log = log
        fk = log.f = Flaky(log.f)
        fk.match, fk.fail = b'"virtual_order"', 1
        self.assertEqual(self.morning(d), 1)
        log.w(None, "alert", msg="끝")
        with open(log.path, encoding="utf-8") as f:
            rows = [json.loads(x) for x in f.read().splitlines()]
        self.assertEqual(sorted(r["code"] for r in rows if r["kind"] == "virtual_order" and r["side"] == "매수"), sorted([G, P]))   # 종목마다 한 줄
        self.assertTrue(SH.verify_log(log.path))

    def test_day_without_data_still_leaves_the_debt_in_the_file(self):
        """체결도 지수도 없이 끝난 날은 장부의 하루로 세지 않는다(finish를 부르지 않는다) → 전에는 그날 적지 못한 알림이 마지막 기회도 저장도 없이 사라졌다."""
        self.night_lot(D0, prev("20261211"))
        d = self.day("book_alert", times=99, path=self.path, prev=prev(D0))
        d.d.book.tell("x:1", None, "밤 몫을 든 채 온종일 못 붙은 날의 알림")
        d.d.moved = True                                                    # 15:39의 시계도 건너뛰는 길(날이 바뀐 채 끝남)로 본다: 남는 것은 마지막 기회뿐이다
        d.now = S("154000")
        with open(self.path, encoding="utf-8") as f:
            self.assertNotIn("owed", json.load(f))
        d.d.finish()
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(list(json.load(f)["owed"]), ["x:1"])


# ================================================================ 점검
class LateCheckAlerts(unittest.TestCase):
    def row(self, name, st=PF.FAIL, todo=""):
        return {"name": name, "st": st, "msg": name + " 안 됨", "todo": todo}

    def ring(self, path, now, bad):
        out = []
        for level, msg, key in PF.alerts_for("late", "20261228", bad):
            r = NT.send(level, "장 전 점검", msg, key=key, source="preflight", now=now, path=path, sinks=())
            if not r.get("muted"):
                out.append(msg.split(": ", 1)[1].split(" — ")[0])
        return out

    def test_fifth_failing_row_rings_at_once(self):
        """넷이 걸린 채 다섯째가 새로 '안 됨'이 된다: 전에는 넷째 알림의 글에 '그 밖에 1건'으로 붙어, 그 알림이 10분 안이라 울리지 않았다."""
        with tempfile.TemporaryDirectory() as tmp:
            p, t0 = os.path.join(tmp, "notify.jsonl"), 1_800_000_000.0
            four = [self.row(x) for x in ("전원", "망", "잠 깨기", "자료")]
            self.assertEqual(self.ring(p, t0, four), ["전원", "망", "잠 깨기", "자료"])
            self.assertEqual(self.ring(p, t0 + 60, four + [self.row("프로그램")]), ["프로그램"])
            self.assertEqual(self.ring(p, t0 + 120, four + [self.row("프로그램"), self.row("시세 받기")]), ["시세 받기"])

    def test_off_and_stop_both_ring(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "notify.jsonl")
            self.assertEqual(self.ring(p, 1_800_000_000.0, [self.row("OFF 파일", PF.WARN), self.row("STOP 파일", PF.WARN)]), ["OFF 파일", "STOP 파일"])
        same = PF.alerts_for("late", "20261228", [self.row("같은 이름", PF.WARN), self.row("같은 이름", PF.WARN)])
        self.assertEqual(len({x[2] for x in same}), 2)                      # 이름이 같은 줄이 둘이어도 둘째가 첫째에 묻히지 않는다(가르는 법은 tests/test_rev8.py)

    def test_warnings_are_not_bundled_either(self):
        """'주의'를 넷까지만 따로 띄우고 나머지를 한 건으로 묶던 것은 검토 8에서 없앴다(앞의 줄이 풀릴 때마다 남은 것이 다시 울렸다. tests/test_rev8.py)."""
        rows = [self.row(x, PF.WARN) for x in "가나다라마바"]
        out = PF.alerts_for("late", "20261228", rows)
        self.assertEqual([x[0] for x in out], ["warn"] * 6)
        self.assertEqual(len({x[2] for x in out}), 6)
        self.assertFalse(any("그 밖에" in x[1] for x in out))
        more = PF.alerts_for("late", "20261228", rows + [self.row("사", PF.WARN)])
        self.assertEqual([x[2] for x in more[:6]], [x[2] for x in out])     # 새 줄이 끼어도 앞의 줄의 이름은 그대로
        mixed = PF.alerts_for("late", "20261228", rows + [self.row("아")])
        self.assertEqual([(x[0], x[1].split(" — ")[0]) for x in mixed if x[0] == "crit"], [("crit", "안 됨: 아")])


class Hours(unittest.TestCase):
    def first_of(self, year):
        d = datetime.date(year, 1, 1)
        while not PF.is_trading(d.strftime("%Y%m%d")):
            d += datetime.timedelta(days=1)
        return d.strftime("%Y%m%d")

    def test_both_ways(self):
        """여닫는 시각은 세 곳에 있다(live/shadow.py의 규칙 · live/preflight.py의 표 · 띄우는 스크립트의 표). 한쪽에만 있는 날이 없어야 한다:
        전에는 실시간 프로그램에서 표 쪽으로만 맞대 봐서, 2028년 첫 거래일(프로그램은 스스로 10:00으로 본다)이 표에 없는 것을 놓쳤다."""
        for d in sorted(set(PF.LATE_OPEN) | set(PF.LATE_CLOSE)):            # 표 → 프로그램
            off, off_c = SH.session_shift(d, PF.prev_trading(d))
            self.assertEqual((off, off_c), (3600 if d in PF.LATE_OPEN else 0, PF.LATE_CLOSE.get(d, 0)), d)
        days = [self.first_of(y) for y in (2027, 2028)] + [d for d in SH.LATE_DAYS if d >= "20261224"]
        self.assertEqual(days[:2], ["20270104", "20280103"])
        for d in days:                                                      # 프로그램 → 표
            off, off_c = SH.session_shift(d, PF.prev_trading(d))
            self.assertEqual(PF.hours(d), (9 * 3600 + off, 15 * 3600 + 1800 + off_c), d)
        for d in ("20261228", "20270105", "20280104"):                      # 보통 날
            self.assertEqual((SH.session_shift(d, PF.prev_trading(d)), PF.hours(d)), ((0, 0), (9 * 3600, 15 * 3600 + 1800)), d)

    def test_off_and_stop_rows_have_their_own_names(self):
        with open(os.path.join(R4.ROOT, "live", "preflight.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertEqual((src.count('self.add("OFF 파일", WARN'), src.count('self.add("STOP 파일", WARN'), src.count('self.add("OFF · STOP", WARN')), (1, 1, 0))


# ================================================================ 실행
@unittest.skipUnless(sys.platform == "darwin" and os.path.exists("/bin/date"), "맥의 date · bash 3.2로 띄우는 스크립트를 돌린다")
class Launcher(R4.LauncherBox):
    def run_args(self, start, *args, **env):
        now = subprocess.run(["/bin/date", "-j", "-f", "%Y%m%d %H%M%S", start, "+%s"], capture_output=True, text=True, check=True).stdout.strip()
        self.put("ctl/now", now + "\n")
        self.put("ctl/runs", "154005 0\n")
        self.put("ctl/calls.log", "")
        e = dict({"HOME": os.path.join(self.w, "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "ko_KR.UTF-8"}, **env)
        r = subprocess.run(["/bin/bash", os.path.join(self.w, "repo", "live", "run_shadow.sh")] + list(args), env=e, capture_output=True, text=True, timeout=60)
        return r, self.get("ctl/calls.log")

    def test_any_argument_is_refused(self):
        """--test 가 첫 인자가 아니면(--until 100500 --test) 막지 못해, 진짜 실행이 뜨는데 명령줄은 시험처럼 보였다. 이 스크립트는 인자를 받지 않는다."""
        for args in (("--until", "100500", "--test"), ("x",), ("--test", "--until", "100500"), ("--test",)):
            with self.subTest(args=args):
                r, calls = self.run_args("20261228 100000", *args)
                self.assertEqual(r.returncode, 2)
                self.assertIn("인자를 받지 않는다", r.stderr)
                self.assertEqual(calls, "")
                self.assertFalse(os.path.exists(os.path.join(self.w, "repo", "collect")))

    def test_defunct_process_is_not_a_running_one(self):
        """끝났지만 부모가 아직 거두지 않은 프로세스는 kill -0 이 되고 ps는 <defunct> · (이름)을 준다(번호를 다른 프로그램이 이어 쓴 경우도 같다):
        전에는 --test 가 안 보여 '오늘 뜬 진짜'로 읽고 '이미 돌고 있음'으로 그만뒀다(그날 실행 없음)."""
        for cmd in ("<defunct>", "(python3.13)", "/usr/bin/vim live/shadow.py"):
            with self.subTest(cmd=cmd):
                p = self.dummy(cmd)
                self.put("ctl/pgrep_out", "%d\n" % p.pid)
                r = self.run_sh("20261228 083500", "154005 0\n")
                self.assertNotIn("이미 돌고 있음", r["log"])
                self.assertEqual(len(self.lives(r)), 1)
                self.assertRegex(r["log"], r"(?m)^== 15:40:0\d 끝\. ")
                self.assertIsNone(p.poll())                                 # 건드리지 않았다

    def test_lock_with_only_a_defunct_holder_is_tried_once_more(self):
        p = self.dummy("(python3.13)")
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % p.pid)                    # 띄우기 앞 · 시험 찾기에는 안 보이고, 자물쇠를 쥔 것을 찾을 때 보인다
        r = self.run_sh("20261228 083500", "+3 4\n154005 0\n")
        self.assertIn("자물쇠를 쥐었던 그림자 매매가 그새 끝남 — 한 번 더 띄운다", r["log"])
        self.assertNotIn("이미 도는 그림자 매매가 있어", r["log"])
        self.assertEqual((len(self.lives(r)), r["notify"]), (2, ""))
        self.assertIsNone(p.poll())

    def test_real_holder_is_still_respected(self):
        p = self.dummy(R4.REAL_CMD)
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % p.pid)
        r = self.run_sh("20261228 083500", "+3 4\n")
        self.assertIn("이미 도는 그림자 매매가 있어 이 실행은 그만둔다", r["log"])
        self.assertEqual((len(self.lives(r)), r["notify"]), (1, ""))
        self.assertIsNone(p.poll())

    def test_demo_alert_rings_again_after_a_real_run(self):
        """아침에 모의 등록을 알린 뒤 되돌려 돌다가(죽어서 다시 띄움) 또 모의로 바뀌면 다시 알린다. 전에는 그날 한 번 알린 뒤로는 말이 없었다."""
        r = self.run_sh("20261228 083500", "+3 3\n+3 1\n+3 3\n154005 0\n")
        self.assertEqual(r["notify"].count("모의 서버"), 2, r["notify"])     # 둘째는 다른 이름으로 나간다(같은 이름이면 10분 안이라 알림 쪽이 묻는다. tests/test_rev8.py)
        self.assertEqual(len(self.lives(r)), 4)
        r = self.run_sh("20261229 083500", "+3 3\n+3 3\n+3 3\n154005 0\n")   # 모의인 채로 이어지면 한 번만
        self.assertEqual(r["notify"].count("모의 서버"), 1, r["notify"])


if __name__ == "__main__":
    unittest.main()
