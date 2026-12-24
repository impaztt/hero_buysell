"""고친 것만 본 넷째 검토(팀 8 검토 8: '검토 7'의 고침을 다시 본 두 검토)에서 나온 것.

실행(live/run_shadow.sh): 되풀이된 모의 등록 알림이 앞 알림에서 10분 안이면 알림 쪽이 묻는데 부른 쪽은 알린 것으로 알던 것(이름을 달리한다),
  고침을 되돌려도 통과하던 시험 둘(자물쇠를 쥔 것이 명령줄을 읽힌 뒤에 끝난 경우 · 자물쇠를 못 쥔 것(끝난 값 4)이 모의 표시를 지우는 경우).
점검(live/preflight.py): 주의가 다섯 줄 이상이면 하나씩 풀릴 때마다 남은 것이 새 일처럼 다시 울리던 것(묶지 않는다),
  이름이 같은 줄을 순서로 가르던 것(글로 가른다. 지금의 점검에는 함께 걸리는 같은 이름의 줄이 없다는 것도 본다).
실시간(live/shadow.py ShadowDay): 가상 매도 줄을 한 번 못 적으면 장부가 종가 단일가를 받지 못하던 것(전부터 있던 것. 그 체결은 다시 오지 않는다),
  장부를 다시 읽었다는 알림을 못 적으면 실패한 일을 다시 하지 않던 것, '전날 종가가 다름 → 쉰다'의 알림을 못 적으면 판정이 장부 · 기록에 닿지 않던 것,
  끊김 줄을 못 적으면 같은 끊김을 또 적던 것, 하루의 마지막 줄을 못 적으면 요약이 없던 것.
기록(live/shadow.py Log · verify_log): 한글 글자 가운데서 끊긴 반쪽 줄에서 오류를 내던 것, 글로 바꿀 수 없는 줄이 들고 있는 줄에 들어가면 그 뒤로 한 줄도 못 적던 것,
  닫을 때 반쪽 줄 · 버린 줄 수를 빠뜨리던 것.
장부(live/book.py): 상태를 저장한 뒤 알리던 남은 일곱 자리(그 틈에 죽으면 알림이 빠짐), 고침을 되돌려도 통과하던 것들(경고 · 체결 못 받음의 빚, tell은 저장하지 않는다, 1초마다 저장하지 않는다).
"""
import json
import os
import random
import tempfile
import time
import unittest
from unittest import mock

from live import book as BK
from live import notify as NT
from live import preflight as PF
from live import shadow as SH
from tests import test_chaos as CH
from tests import test_preflight as TP
from tests import test_rev3 as R3
from tests import test_rev4 as R4
from tests import test_rev7 as R7

S, G, P, K = R4.S, R4.G, R4.P, CH.K
D0, D1 = R4.D0, R4.D1
prev = R4.prev


def ring(path, now, bad, day="20261228"):
    """뜬 뒤 점검의 알림을 진짜 알림 쪽(live/notify.py)에 넣어, 실제로 울린 글만 돌려준다."""
    out = []
    for level, msg, key in PF.alerts_for("late", day, bad):
        if not NT.send(level, "장 전 점검", msg, key=key, source="preflight", now=now, path=path, sinks=()).get("muted"):
            out.append(msg)
    return out


def row(name, st=PF.WARN, msg=None, todo=""):
    return {"name": name, "st": st, "msg": msg or name + " 걸림", "todo": todo}


# ---------------------------------------------------------------- 점검: 뜬 뒤 점검의 알림
class LateAlerts(unittest.TestCase):
    def test_resolving_one_warning_does_not_ring_the_rest(self):
        """주의 일곱 줄이 하나씩 풀린다(띄우는 중인 08:50 ~ 08:59에는 1분마다 다시 본다): 앞의 넷만 따로 띄우고 나머지를 묶던 때에는,
        앞의 줄이 풀릴 때마다 묶음의 줄이 앞으로 올라와 새 일처럼 울리고 묶음의 이름도 바뀌어 또 울렸다(새로 걸린 것 없이 다섯 번)."""
        rows = [row(x) for x in ("전원", "덮개", "잠 막기", "망", "시계", "디스크", "어제 자료")]
        with tempfile.TemporaryDirectory() as tmp:
            p, t0 = os.path.join(tmp, "notify.jsonl"), 1_800_000_000.0
            self.assertEqual(len(ring(p, t0, rows)), 7)                     # 줄마다 한 번(묶지 않는다)
            again = []
            for i in range(1, 7):                                           # 30초마다 맨 앞의 줄이 풀린다
                again += ring(p, t0 + 30 * i, rows[i:])
            self.assertEqual(again, [])
            new = ring(p, t0 + 200, rows[5:] + [row("그해의 기준")])          # 새로 걸린 줄만 울린다
            self.assertEqual(len(new), 1)
            self.assertIn("그해의 기준", new[0])
        out = PF.alerts_for("late", "20261228", rows)
        self.assertEqual(len({x[2] for x in out}), 7)
        self.assertFalse(any("그 밖에" in x[1] for x in out))
        self.assertEqual([x[0] for x in PF.alerts_for("late", "20261228", [row("가", PF.FAIL)] + rows)], ["crit"] + ["warn"] * 7)

    def test_same_named_rows_are_told_apart_by_text_not_by_order(self):
        """이름이 같은 줄이 여럿일 때 순서로 가르면(둘째는 #2), 앞에 새 줄이 끼는 순간 새 문제가 옛 이름을 물려받아 묻히고 옛 문제가 다시 울린다."""
        a = row("덮개", msg="닫혀 있음(충전기 있음)", todo="열어 둔다")
        b = row("덮개", msg="덮개 상태를 읽지 못함")
        c = row("덮개", msg="배터리 41%로 도는 중", todo="충전기를 꽂는다")

        def keys(rows):
            return [x[2] for x in PF.alerts_for("late", "20261228", rows)]
        (ka, kb), (kb2, ka2) = keys([a, b]), keys([b, a])
        self.assertEqual((ka, kb), (ka2, kb2))                              # 순서가 바뀌어도 줄마다 같은 이름
        self.assertNotEqual(ka, kb)
        self.assertEqual(keys([c, b, a])[1:], [kb, ka])                     # 같은 이름의 줄이 더 걸려도 그대로
        self.assertEqual(keys([a, c])[1], keys([a, dict(c, msg="배터리 39%로 도는 중")])[1])   # 숫자만 바뀐 글은 같은 이름(배터리 %가 내려갈 때마다 울리지 않는다)
        self.assertEqual(len(set(keys([a, dict(a)]))), 2)                   # 이름도 글도 같아도 둘째가 첫째에 묻히지 않는다
        self.assertEqual(keys([a]), keys([row("덮개", msg="다른 글")]))       # 이름이 하나뿐이면 전처럼 이름만으로(글이 바뀌어도 같은 알림)
        with tempfile.TemporaryDirectory() as tmp:
            p, t0 = os.path.join(tmp, "notify.jsonl"), 1_800_000_000.0
            self.assertEqual(len(ring(p, t0, [a, b])), 2)
            new = ring(p, t0 + 60, [c, a, b])                               # 앞에 새 줄이 낀다: 새 줄만 울린다
            self.assertEqual(len(new), 1, new)
            self.assertIn("충전기를 꽂는다", new[0])


class NoTwins(TP.Network):
    late = TP.Late.late

    def test_no_two_alerting_rows_share_a_name(self):
        """뜬 뒤 점검에서 함께 걸려 울리는 줄은 이름이 서로 다르다(같으면 글로 가르지만 이름이 다른 것이 먼저다): 맥 · 망 · 파일의 상태를 무작위로 400가지.
        OFF · STOP 두 줄이 한 이름을 쓰던 것(검토 7) 같은 줄이 다시 생기면 여기서 걸린다."""
        r = random.Random(8)
        most, seen = 0, set()
        with mock.patch.object(TP, "Fake", R4.Fake2):
            for i in range(400):
                for f in os.listdir(self.sh):
                    os.remove(os.path.join(self.sh, f))
                self._rec_age = 5
                if r.random() < .8:
                    self.late_files(run=r.choice(["== 08:35:01 1초 판정 준비 1번째\n준비 끝: 20261223\n", "!! 접근 토큰을 새로 받지 못함: NameResolutionError\n",
                                                  "!! 접근 토큰을 새로 받지 못함: [8050] IP가 등록되지 않았습니다\n", "== 08:50:05 띄움(pid 812)\n"]),
                                    pkl=r.random() < .6, rec_age=r.choice([None, 5, 400, 4000]))
                if r.random() < .5:
                    self.conn(r.choice(["connected", "disconnected"]), err=r.choice(["", "8050"]))
                for name in ("OFF", "STOP"):
                    if r.random() < .25:
                        self.w("collect/data/shadow/" + name, "")
                if r.random() < .3:
                    self.w("collect/data/shadow/book_live.json", r.choice(["{broken", json.dumps({"day": "20261222", "acc": {"gen": {}, "pen": {}}})]))
                self.bars(r.choice(["20261222", "20261222", "20261218"]))
                kw = dict(ac=r.random() < .6, pct=r.choice([5, 23, 60, 100]), lid=r.random() < .4,
                          pm=r.choice([TP.PM_IDLE, TP.PM_HELD, " sleep                0\n", TP.PM_IDLE + " SleepDisabled        1\n"]),
                          sched=r.choice([TP.SCHED_REPEAT, TP.SCHED_EARLY, "", "Scheduled power events:\n"]), asserts=r.choice([TP.AS_HELD, TP.AS_IDLE, ""]),
                          route=r.choice([{"gw": "10.0.0.1", "if": "en0"}, {"gw": "192.168.0.1", "if": "en0"}, None]), mac=r.choice(["aa:bb:cc:dd:ee:01", "11:22:33:44:55:66"]),
                          dns=r.random() < .7, skew=r.choice([0.1, -3.0, 15.0, 99.0, None]), tz=r.choice([32400, -18000]), disk=r.choice([500.0, 3.0, 0.5]),
                          pids=r.choice([[], [4242], [4242, 4243]]), born=r.choice([{}, {4242: "20261223"}, {4242: "20261222"}]),
                          uv=r.choice(["/x/uv", None]), uv_off=r.choice([(True, [""]), (False, ["x"])]), launching=r.choice([True, False, None]))
                _, _, raw = self.late(now_s=S(r.choice(["085010", "085700", "090500", "101500", "152500"])), **kw)
                bad = [x for x in raw if x["st"] in (PF.FAIL, PF.WARN) and not x.get("standing")]
                names = [x["name"] for x in bad]
                self.assertEqual(len(names), len(set(names)), (i, names))
                keys = [x[2] for x in PF.alerts_for("late", "20261223", bad)]
                self.assertEqual(len(keys), len(set(keys)), (i, names))
                most = max(most, len(bad))
                seen.update(names)
        self.assertGreaterEqual(most, 8)                                    # 여러 줄이 함께 걸리는 상태를 실제로 지나갔다
        for name in ("OFF 파일", "STOP 파일", "프로그램", "판정 준비", "시세 받기", "키움 접속", "전원", "망"):
            self.assertIn(name, seen)


# ---------------------------------------------------------------- 실행: 띄우는 스크립트(가짜 도구 안에서만)
class Launcher(R4.LauncherBox):
    def demo_lines(self, r):
        return [x for x in r["notify"].splitlines() if "모의 서버" in x]

    def test_repeated_demo_alert_has_its_own_name(self):
        """모의 등록을 알림 → 되돌려 돌다가 죽음 → 또 모의: 둘째 알림은 76초 뒤다. 같은 이름(server)이면 알림 쪽이 10분 동안 묻는데 스크립트는
        알린 것으로 알아(DEMO=1) 그 뒤로는 모의인 채 끝까지 말이 없었다. 전의 시험은 부른 횟수만 세어 이것을 놓쳤다."""
        r = self.run_sh("20261228 083500", "+3 3\n+3 1\n+3 3\n154005 0\n")
        lines = self.demo_lines(r)
        self.assertEqual(len(lines), 2, r["notify"])
        self.assertIn(" [server] ", lines[0] + " ")
        self.assertIn(" [server-2] ", lines[1] + " ")
        self.assertEqual(len(self.lives(r)), 4)
        with tempfile.TemporaryDirectory() as tmp:                          # 진짜 알림 쪽에 같은 간격으로 넣어 본다
            p, t0 = os.path.join(tmp, "notify.jsonl"), 1_800_000_000.0
            got = [bool(NT.send("crit", "그림자 매매", "모의 서버", key=k, source="run_shadow", now=t0 + dt, path=p, sinks=()).get("muted"))
                   for k, dt in (("server", 0), ("server-2", 76), ("server", 77))]
            self.assertEqual(got, [False, False, True])                     # 이름이 다르면 울리고, 같으면 묻힌다
        r = self.run_sh("20261229 083500", "+3 3\n+3 3\n+3 3\n154005 0\n")   # 모의인 채로 이어지면 전처럼 한 번만, 처음 이름으로
        self.assertEqual(len(self.demo_lines(r)), 1, r["notify"])
        self.assertNotIn("[server-2]", r["notify"])

    def test_demo_seen_only_after_the_close_uses_the_next_name_too(self):
        """아침에 모의를 알리고 되돌려 돌다가 장 끝 무렵에 죽고, 다시 뜨다 또 모의에 걸린 날: 장 끝의 알림도 다른 이름으로 나간다."""
        r = self.run_sh("20261228 083500", "+3 3\n153105 1\n")              # 모의(알림) → 15:31:05에 죽음 → 닫는 시각 뒤라 다시 띄우지 않는다
        self.assertEqual(len(self.demo_lines(r)), 1, r["notify"])
        r = self.run_sh("20261229 083500", "+3 3\n152955 1\n+3 3\n")        # 모의(알림) → 15:29:55에 죽음 → 10초 뒤 다시 뜸 → 모의인 채 닫는 시각을 넘김
        lines = self.demo_lines(r)
        self.assertEqual(len(lines), 2, r["notify"])
        self.assertIn(" [server] ", lines[0] + " ")
        self.assertIn(" [server-2] ", lines[1] + " ")
        self.assertIn("장 끝 무렵", lines[1])

    def test_lock_miss_does_not_reopen_the_demo_alert(self):
        """모의 등록(3) → 자물쇠를 못 쥠(4. 쥐었던 것은 그새 끝남) → 또 모의(3): 그 사이 실전에 붙은 적이 없으므로 다시 알리지 않는다.
        끝난 값 4에도 모의 표시를 지우게 고쳐 놓아도 통과하던 것을 막는다."""
        r = self.run_sh("20261228 083500", "+3 3\n+3 4\n+3 3\n154005 0\n")
        self.assertEqual(len(self.demo_lines(r)), 1, r["notify"])
        self.assertIn("한 번 더 띄운다", r["log"])
        self.assertEqual(len(self.lives(r)), 4)

    def test_holder_that_ended_after_its_command_was_read(self):
        """자물쇠를 쥔 것을 찾을 때 ps가 그림자 매매의 명령줄을 줬지만 그 직후 끝난 프로세스(kill -0 이 안 된다): 쥔 것으로 세지 않고 한 번 더 띄운다.
        명령줄은 멀쩡해 명령줄 검사로는 못 가린다. kill -0 을 빼도 통과하던 것을 막는다(빼면 '이미 도는 것이 있다'로 그만둬 그날 실행이 없다)."""
        gone = 99999999                                                     # 있을 수 없는 번호(맥의 pid는 99998까지)
        self.put("ctl/ps_cmd_%d" % gone, R4.REAL_CMD + "\n")
        self.put("ctl/ps_lstart_%d" % gone, "Mon Dec 28 08:31:00 2026\n")
        self.put("ctl/pgrep_seq", "-\n-\n%d\n" % gone)                      # 띄우기 앞 · 시험 찾기에는 안 보이고, 자물쇠를 쥔 것을 찾을 때 보인다
        r = self.run_sh("20261228 083500", "+3 4\n154005 0\n")
        self.assertIn("자물쇠를 쥐었던 그림자 매매가 그새 끝남 — 한 번 더 띄운다", r["log"])
        self.assertNotIn("이미 도는 그림자 매매가 있어", r["log"])
        self.assertEqual((len(self.lives(r)), r["notify"]), (2, ""))


# ================================================================ 기록
class Streak(R7.Flaky):
    """match가 든 줄부터 이어지는 fail번의 쓰기를(무슨 줄이든) 실패시킨다."""

    on = False

    def write(self, b):
        if not self.on and self.match in b:
            self.on = True
        if self.on and self.fail:
            self.fail -= 1
            raise OSError(28, "No space left on device")
        return self.f.write(b)


class LogAgain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = SH.Log(os.path.join(self.tmp.name, "log.jsonl"))
        self.addCleanup(self.log.close)
        self.fk = self.log.f = R7.Flaky(self.log.f)

    def rows(self):
        with open(self.log.path, encoding="utf-8") as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def test_verify_log_with_a_line_cut_inside_a_korean_letter(self):
        """지우지 못한 반쪽 줄이 한글 글자 가운데서 끊긴 파일: 글로 열어 줄을 꺼내면 try 밖에서 UnicodeDecodeError가 나 그날의 요약을 쓰지 못했다."""
        self.log.w(S("090000"), "start")
        self.log.w(S("090001"), "alert", msg="가상 계좌 알림 — 한글이 든 줄")
        self.log.close()
        with open(self.log.path, "rb") as f:
            good = f.read()
        self.assertTrue(SH.verify_log(self.log.path))
        line = good.splitlines(True)[1]
        bad = 0
        for cut in range(1, len(line) - 1):                                 # 둘째 줄을 끊을 수 있는 모든 자리
            with open(self.log.path, "wb") as f:
                f.write(good + line[:cut])
            self.assertIs(SH.verify_log(self.log.path), False, cut)
            try:
                line[:cut].decode("utf-8")
            except UnicodeDecodeError:
                bad += 1
        self.assertGreater(bad, 10)                                         # 글자 가운데서 끊긴 경우가 실제로 들어 있었다

    def test_line_that_cannot_become_text_is_not_kept(self):
        """앞의 밀린 줄에서 실패하면 지금 줄은 한 번도 글로 바뀌지 않은 채 들어온다. 바꿀 수 없는 줄을 들고 있으면 그 뒤로 한 줄도 못 적는다."""
        self.fk.match, self.fk.fail = b'"a"', 2
        with self.assertRaises(OSError):
            self.log.w(S("090000"), "a", n=1)
        with self.assertRaises(OSError):                                    # 밀린 줄(a)에서 또 실패 → 이 줄은 들지 않는다
            self.log.w(S("090001"), "b", bad={1, 2})
        self.assertEqual(([x[1] for x in self.log.late], self.log.unfit), (["a"], 1))
        self.log.w(S("090002"), "c", n=3)
        self.log.w(S("090003"), "d", n=4)
        rows = self.rows()
        self.assertEqual([r["kind"] for r in rows], ["a", "alert", "c", "d"])
        self.assertIn("글로 바꿀 수 없는 줄 1줄을 버림", rows[1]["msg"])
        self.assertEqual((self.log.late, self.log.unfit), ([], 0))
        self.assertTrue(SH.verify_log(self.log.path))

    def test_kept_line_keeps_the_time_and_values_of_its_moment(self):
        v = {"n": 1, "xs": [1, 2]}
        self.fk.match, self.fk.fail = b'"a"', 1
        with self.assertRaises(OSError):
            self.log.w(S("090000"), "a", v=v, t2=(1, 2))
        v["n"], _ = 2, v["xs"].append(3)                                    # 적지 못한 뒤에 값이 바뀌었다
        self.log.w(S("090500"), "b")
        rows = self.rows()
        self.assertEqual([(r["kind"], r["t"]) for r in rows], [("a", "09:00:00"), ("b", "09:05:00")])
        self.assertEqual((rows[0]["v"], rows[0]["t2"]), ({"n": 1, "xs": [1, 2]}, [1, 2]))
        self.assertTrue(SH.verify_log(self.log.path))

    def test_kept_line_is_written_with_the_same_bytes(self):
        """들고 있다가 적은 줄은 바로 적혔을 때와 글자까지 같다(번호 · 해시만 적히는 때의 것)."""
        kw = dict(code=G, side="매수", qty=10, px=4700.0, why=None, ok=True, nan=float("nan"), d={1: "하나", "b": [1.5, (2, 3)]}, msg="한글 · 기호 — %")
        other = SH.Log(os.path.join(self.tmp.name, "other.jsonl"))
        self.addCleanup(other.close)
        other.w(S("090000"), "x", **kw)
        self.fk.match, self.fk.fail = b'"x"', 1
        with self.assertRaises(OSError):
            self.log.w(S("090000"), "x", **kw)
        self.log.close()
        other.close()
        with open(self.log.path, "rb") as a, open(other.path, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_close_erases_a_half_line_when_nothing_is_kept(self):
        """장부의 알림은 들고 있지 않는다(장부가 스스로 다시 적는다) → 반쪽 줄만 남고 들고 있는 줄이 없을 수 있다. 닫을 때 지우지 않으면 온전한 기록이 '깨짐'으로 읽힌다."""
        self.log.w(S("090000"), "start")
        self.fk.match, self.fk.fail, self.fk.half, self.fk.cut = b"book_alert", 1, True, 1
        with self.assertRaises(OSError):
            self.log.w(S("090001"), "book_alert", msg="알림")
        self.assertEqual((self.log.late, self.log.torn is not None), ([], True))
        self.assertFalse(SH.verify_log(self.log.path))
        self.log.close()
        self.assertTrue(SH.verify_log(self.log.path))
        self.assertEqual([r["kind"] for r in self.rows()], ["start"])

    def test_close_says_how_many_lines_were_dropped(self):
        with mock.patch.object(SH.Log, "KEEP", 3):
            self.fk.match, self.fk.fail = b'"x"', 5
            for i in range(5):
                with self.assertRaises(OSError):
                    self.log.w(S("090000") + i, "x", n=i)
            self.assertEqual(self.log.lost, 2)
            self.log.close()
        rows = self.rows()
        self.assertEqual([r.get("n") for r in rows[:3]], [2, 3, 4])
        self.assertIn("오래된 2줄을 버림", rows[3]["msg"])
        self.assertTrue(SH.verify_log(self.log.path))

    def test_closing_twice_with_lines_still_kept(self):
        self.fk.match, self.fk.fail = b'"x"', 99
        with self.assertRaises(OSError):
            self.log.w(S("090000"), "x")
        self.log.close()
        self.assertEqual(len(self.log.late), 1)
        self.log.close()                                                    # 이미 닫힌 파일: 오류 없이


# ================================================================ 장부
class Kill(BaseException):
    """프로세스가 그 자리에서 죽은 것(except Exception에 잡히지 않는다)."""


class SavedThenTold(R4.Base):
    """상태를 저장한 뒤 알림 줄을 적기 전에 죽는다 → 다시 켠 장부가 그 알림을 적는가. 고치기 전의 일곱 자리는 저장 → 알림 차례라 알림이 빠졌다."""

    def dying(self, word):
        """word가 든 알림 줄에서 죽는 note."""
        def note(kind, t, **kw):
            if kind == "book_alert" and word in kw.get("msg", ""):
                raise Kill
            self.notes.append((kind, kw))
        return note

    def again(self, day, pv, at, word, n=1, **kw):
        """다시 뜬 장부: 시계 두 번 안에 word가 든 알림이 n번 적히고, 장부 파일에 빚이 남지 않는다."""
        n0 = len(self.notes)
        b = self.book(day, pv, **kw)
        b.on_clock(at)
        b.on_clock(at + 2)
        self.assertEqual(len([m for m in self.alerts(n0) if word in m]), n, self.alerts(n0))
        with open(self.path, encoding="utf-8") as f:
            self.assertNotIn("owed", json.load(f))
        return b

    def test_day_buy_not_made(self):
        b = self.book(D1, prev(D0), note=self.dying("사지 않음"))
        b.on_clock(S("085000"))
        for c, p in ((G, 4000), (P, 12000)):
            b.on_open(c, S("090010"), p)
            b.on_tick(c, S("090010"), p, p + 5, p)
        with self.assertRaises(Kill):
            b.on_decision(True, "시험", S("091100"), S("090010"))           # 시가 뒤 650초: 사지 않는다
        self.again(D1, prev(D0), S("091101"), "일반: 산다였지만 시가 뒤")

    def test_day_buy_cancelled(self):
        b = self.book(D1, prev(D0), note=self.dying("거둠"))
        b.on_clock(S("085000"))
        for c, p in ((G, 4000), (P, 12000)):
            b.on_open(c, S("090010"), p)
            b.on_tick(c, S("090010"), p, p + 5, p)
        b.on_decision(True, "시험", S("090014"), S("090010"))
        with self.assertRaises(Kill):
            b.on_tick(G, S("090200"), 4000, 4005, 4000)                     # 주문 뒤 1분 넘게 체결이 없었다
        b2 = self.again(D1, prev(D0), S("090201"), "낮 매수를 거둠")
        self.assertEqual([o["st"] for o in b2.s["acc"]["gen"]["orders"].values()], ["cancel"])

    def test_open_sell_missed_then_sent_to_the_close(self):
        self.night_lot(D0, prev("20261211"))
        b = self.book(D1, prev(D0), note=self.dying("시가에 팔지 못한"))
        b.on_clock(S("085000"))
        b.last[G] = (S("090020"), 4000.0, 4005.0, 4000.0)                   # 시가 처리 없이 시가 뒤의 체결을 봤다(시가 처리가 빠진 날)
        with self.assertRaises(Kill):
            b.on_clock(S("090021"))
        self.again(D1, prev(D0), S("090022"), "시가에 팔지 못한 매도를 바로 판다")
        b = self.book(D1, prev(D0), note=self.dying("종가 단일가로 돌림"))
        with self.assertRaises(Kill):
            b.on_clock(S("152000"))                                         # 그 뒤로 체결이 없어 15:20까지 못 팔았다
        b3 = self.again(D1, prev(D0), S("152001"), "바로 팔지 못한 매도를 종가 단일가로 돌림", n=2)   # 일반 · 퇴직연금
        self.assertEqual({o["how"] for a in b3.s["acc"].values() for o in a["orders"].values() if o["side"] == "sell"}, {"close"})

    def test_day_buy_waited_for_a_first_print_that_never_came(self):
        b = self.book(D1, prev(D0), note=self.dying("체결이 없어 사지 않음"))
        b.on_clock(S("085000"))
        b.on_decision(True, "시험", S("090014"), S("090010"))               # 그 종목의 오늘 체결을 아직 못 봤다 → 기다린다
        self.assertTrue(b.s["acc"]["gen"].get("wait_buy"))
        with self.assertRaises(Kill):
            b.on_clock(S("091100"))
        self.again(D1, prev(D0), S("091101"), "일반: 산다였지만 시가 뒤")

    def night_go(self, note, stop=False):
        b = self.book(D1, prev(D0), night=R4.NIGHT, note=note)
        if stop:
            b.stop_buys("멈춤 파일(STOP)")
        for c, p in ((G, 4000), (P, 12000)):
            b.on_tick(c, S("151900"), p, p + 5, p)
        b.on_index("kq", S("151900"), 970.0)
        return b

    def test_night_buy_blocked(self):
        b = self.night_go(self.dying("밤에 산다였지만"), stop=True)
        with self.assertRaises(Kill):
            b.on_clock(S("151901"))
        self.assertTrue(b.s["night"]["go"])
        b2 = self.book(D1, prev(D0), night=R4.NIGHT)                        # 다시 뜸(멈춤은 메모리의 것이라 풀려 있다. 이 계좌의 밤 매수는 이미 다뤘다)
        n0 = len(self.notes)
        b2.on_clock(S("151902"))
        b2.on_clock(S("151904"))
        self.assertEqual(len([m for m in self.alerts(0) if "일반: 밤에 산다였지만 사지 않음(" in m]), 1, self.alerts(n0))
        self.assertNotIn("night", {o["leg"] for o in b2.s["acc"]["gen"]["orders"].values()})

    def test_night_decided_then_restarted_after_1520(self):
        def note(kind, t, **kw):
            if kind == "book_night":
                raise Kill                                                  # 밤 판정을 저장한 바로 뒤에 죽는다(계좌는 아직 다루지 않았다)
            self.notes.append((kind, kw))
        b = self.night_go(note)
        with self.assertRaises(Kill):
            b.on_clock(S("151901"))
        b = self.book(D1, prev(D0), night=R4.NIGHT, note=self.dying("15:20을 넘김"))
        with self.assertRaises(Kill):
            b.on_clock(S("152005"))
        self.again(D1, prev(D0), S("152006"), "밤에 산다였지만 사지 않음(밤 판정 뒤 다시 켜져 15:20을 넘김)", n=2, night=R4.NIGHT)

    def test_warning_and_missed_fill(self):
        """검토 7에서 고친 두 자리: 빚을 장부 파일에 남기지 않게 되돌려도 통과하던 시험을 채운다."""
        b = self.book(D1, prev(D0), note=self.dying("한도는"))
        self.buy_day(b)
        with self.assertRaises(Kill):
            b.on_tick(G, S("100000"), 3590, 3595, 3590)                     # −10%대: 알리기만
        self.again(D1, prev(D0), S("100001"), "일반 계좌가 오늘")
        b = self.book(D1, prev(D0), note=self.dying("체결을 받지 못함"))
        b.on_clock(S("152000"))                                             # 종가 주문
        with self.assertRaises(Kill):
            b.on_clock(S("153900"))                                         # 종가 단일가가 오지 않았다
        self.again(D1, prev(D0), S("153901"), "매도 — 체결을 받지 못함", n=2)

    def test_tell_does_not_save(self):
        """tell은 하던 일의 중간에 불린다(하루를 넘기는 도중 · 주문을 다루는 도중): 적힌 알림 때문에 저장하면 중간 모습이 파일에 남는다."""
        b = self.book(D1, prev(D0))
        n = []
        b.save = lambda: n.append(1)
        b.tell("x:1", S("100000"), "알림 하나")
        self.assertEqual((n, self.alerts()), ([], ["알림 하나"]))
        self.assertNotIn("owed", b.s)

    def test_unpaid_debt_is_saved_once_not_every_second(self):
        def note(kind, t, **kw):
            if kind == "book_alert":
                raise OSError(28, "No space left on device")
            self.notes.append((kind, kw))
        b = self.book(D1, prev(D0), note=note)
        b.tell("x:1", S("100000"), "적지 못하는 알림")
        save, n = b.save, []

        def counted():
            n.append(1)
            save()
        b.save = counted
        for i in range(1, 6):
            b.on_clock(S("100000") + i)
        self.assertEqual(len(n), 1)                                         # 빚이 파일에 없을 때 한 번만
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(list(json.load(f)["owed"]), ["x:1"])


# ================================================================ 실시간
class TickIsFinishedEvenIfALineFails(R7.LedgerHearsEvenIfTheLineFails):
    def real_log(self, d, cls=R7.Flaky, name="log.jsonl"):
        log = SH.Log(os.path.join(self.tmp.name, name))
        self.addCleanup(log.close)
        d.log = d.d.log = log
        d.d.book.note = lambda kind, t, **kw: log.w(t, kind, **kw)
        log.f = cls(log.f)
        return log, log.f

    def rows(self, log):
        with open(log.path, encoding="utf-8") as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def to_the_close(self, d, g=4700.0):
        for t in range(S("090100"), S("151801"), 600):
            h = SH.hms(t).replace(":", "")
            self.feed(d, h, CH.tk(K, h, 56000.0), CH.tk(G, h, g), CH.tk(P, h, 12000.0), ("idle", t))
        self.feed(d, "152000")

    def close_prints(self, d, g=4690.0):
        return self.feed(d, "153010", CH.tk(G, "153010", g, 4700.0), CH.tk(P, "153010", 11990.0, 12000.0), ("idle", S("153010")))

    def whole_day(self, fail):
        path = os.path.join(self.tmp.name, "book_%d.json" % fail)
        d = CH.Day(self, path=path)
        log, fk = self.real_log(d, name="log_%d.jsonl" % fail)
        self.assertEqual(self.morning(d), 0)
        self.to_the_close(d)
        self.assertEqual((sorted(d.legs("gen")), sorted(d.legs("pen"))), (["day"], ["day"]))
        fk.match, fk.fail = "장 마감 단일가 참여".encode(), fail                # 그림자 매매의 가상 매도 줄(15:20 뒤의 첫 체결 = 마감 단일가에서 적는다)
        bad = self.close_prints(d)
        legs = (d.legs("gen"), d.legs("pen"))
        d.now = S("154000")
        s = d.d.finish()
        log.close()
        return d, log, s, bad, legs

    def test_sell_line_fails_once_and_the_ledger_still_gets_the_close(self):
        """가상 매도 줄과 마감 단일가는 같은 체결에서 일어난다. 줄을 한 번 못 적으면 전에는 장부가 종가를 받지 못해 낮 몫을 든 채 하루를 끝냈다."""
        d0, log0, s0, bad0, legs0 = self.whole_day(0)
        d1, log1, s1, bad1, legs1 = self.whole_day(1)
        self.assertEqual((bad0, bad1), (0, 1))
        self.assertEqual((legs0, legs1), (({}, {}), ({}, {})))              # 두 계좌 모두 종가에 팔았다
        for k in ("gen", "pen"):
            a0, a1 = d0.d.book.s["acc"][k], d1.d.book.s["acc"][k]
            self.assertEqual((a1["cash"], a1["eq"], a1["trades"]), (a0["cash"], a0["eq"], a0["trades"]))
        self.assertEqual([r["sell"] for r in s1["rows"]], [r["sell"] for r in s0["rows"]])       # 그림자 매매 쪽의 판 값도
        self.assertEqual(d1.d.closing, d0.d.closing)
        key = lambda r: {k: v for k, v in r.items() if k not in ("seq", "prev")}
        self.assertEqual(sorted(json.dumps(key(r), sort_keys=True) for r in self.rows(log1)),
                         sorted(json.dumps(key(r), sort_keys=True) for r in self.rows(log0)))   # 줄은 하나도 빠지지 않고 겹치지도 않는다(차례만 다르다)
        self.assertTrue(SH.verify_log(log1.path))

    def test_restarted_near_the_close_and_the_first_line_fails(self):
        """장 끝 무렵에 다시 뜬 프로세스의 첫 체결이 마감 단일가다: 그 체결에서 적는 줄(늦게 붙음 · 시가 칸)을 못 적어도 장부는 종가를 받는다."""
        d = CH.Day(self, path=self.path)
        self.assertEqual(self.morning(d), 0)
        self.assertEqual(sorted(d.legs("gen")), ["day"])
        for word in ("late_start", '"open"'):
            with self.subTest(word=word):
                d2 = CH.Day(self, path=self.path, start="152600")           # 다시 뜸: 장부는 파일에서 이어 간다
                self.assertEqual(sorted(d2.legs("gen") if word == "late_start" else d2.legs("pen")), ["day"])
                log, fk = self.real_log(d2, name="again_%s.jsonl" % word.strip('"'))
                self.feed(d2, "152600")                                     # 시계: 종가 주문
                fk.match, fk.fail = word.encode(), 1
                c, px = (G, 4690.0) if word == "late_start" else (P, 11990.0)
                self.assertEqual(self.feed(d2, "153010", CH.tk(c, "153010", px, px + 10)), 0 if word == "late_start" else 1)
                self.assertEqual(d2.legs("gen" if c == G else "pen"), {})
                self.assertEqual(d2.d.closing[c], (S("153010"), px))

    def test_gap_line_fails_once(self):
        """끊김 줄을 못 적으면 전에는 마지막 체결 시각을 고치지 못해 다음 체결이 같은 끊김을 또 적었고(두 줄), 멈춤도 한 체결 늦었다."""
        d = CH.Day(self, path=self.path)
        log, fk = self.real_log(d)
        self.assertEqual(self.morning(d), 0)
        fk.match, fk.fail = b'"gap"', 1
        self.assertEqual(self.feed(d, "090500", CH.tk(G, "090500", 4700.0)), 0)                 # 090040 뒤 260초
        self.assertEqual((len(d.d.gaps), bool(d.d.g.halt_reason), d.d.book.pause[0]), (1, True, S("090500") + 600))
        self.assertEqual(self.feed(d, "090501", CH.tk(G, "090501", 4700.0), ("idle", S("090501"))), 0)
        log.w(None, "alert", msg="끝")
        self.assertEqual((len(d.d.gaps), len([r for r in self.rows(log) if r["kind"] == "gap"])), (1, 1))
        self.assertTrue(SH.verify_log(log.path))

    def test_wrong_previous_close_alert_fails_once(self):
        """'전날 종가가 다름 → 쉰다': 알림 줄을 못 적으면 전에는 판정이 정해진 채 장부도 기록도 그것을 몰랐다."""
        d = CH.Day(self, path=self.path)
        log, fk = self.real_log(d)
        d.d.dec.prev_wrong = lambda *a: ["233740 전날 종가: 자료 1 · 키움 2"]
        fk.match, fk.fail = "옛것이거나".encode(), 1
        self.assertEqual(self.morning(d), 0)
        self.assertIsNotNone(d.d.t_dec)
        self.assertEqual((d.d.book.s["decision"] or {}).get("go"), False)
        rows = self.rows(log)
        self.assertEqual(len([r for r in rows if r["kind"] == "decision"]), 1)
        self.assertEqual(len([r for r in rows if r["kind"] == "alert" and "옛것이거나" in r["msg"]]), 1)

    def test_three_failed_writes_from_the_decision_line(self):
        """판정 줄부터 쓰기가 세 번 이어 실패: 장부를 다시 읽었다는 알림도 못 적는다. 전에는 그 오류가 밖으로 나가 실패한 일을 다시 하지 않았다(일반만 사고 퇴직연금은 말없이 안 삼)."""
        for n in (1, 2, 3):
            with self.subTest(n=n):
                path = os.path.join(self.tmp.name, "b%d.json" % n)
                d = CH.Day(self, path=path)
                log, fk = self.real_log(d, Streak, "l%d.jsonl" % n)
                d.d.book_make = lambda: BK.Book(path, "20261215", 10_000_000, prev_close=lambda c: None, weight=lambda c: 1.0,
                                                note=lambda kind, t, **kw: log.w(t, kind, **kw))
                fk.match, fk.fail = b'"decision"', n
                self.morning(d)
                self.assertIsNotNone(d.d.book)
                self.assertEqual((sorted(d.legs("gen")), sorted(d.legs("pen"))), (["day"], ["day"]))
                log.w(None, "alert", msg="끝")
                self.assertEqual(len([r for r in self.rows(log) if r["kind"] == "decision"]), 1)
                self.assertTrue(SH.verify_log(log.path))

    def test_last_lines_of_the_day_fail_and_the_summary_is_still_made(self):
        d = CH.Day(self, go=False, path=self.path)
        log, fk = self.real_log(d)
        self.assertEqual(self.morning(d), 0)
        self.to_the_close(d)
        self.close_prints(d)
        d.now = S("154000")
        fk.match, fk.fail = b'"end"', 1
        s = d.d.finish()                                                    # 전에는 여기서 오류가 나 요약 파일을 쓰지 못했다
        self.assertEqual((s["day"], s["decision"]["go"], [x[1] for x in log.late]), ("20261215", False, ["end"]))
        log.close()
        self.assertEqual((self.rows(log)[-1]["kind"], log.late), ("end", []))
        self.assertTrue(SH.verify_log(log.path))

    def test_stored_decision_and_late_open_reach_the_ledger(self):
        """검토 7에서 고친 두 자리(받아 둔 판정 · 시가 칸으로 받은 시가): 고침을 되돌려도 통과하던 시험을 채운다."""
        d = self.day("decision", path=self.path)
        d.d.dec.mode = "stored"
        d.d.dec.decide = lambda day, opens, idx=None: {"day": day, "go": True, "pup2": 0.6, "gz": 0.0, "a": 0.58, "g": 0.5, "reason": "시험", "source": "stored"}
        self.assertEqual(self.morning(d), 1)
        self.assertTrue((d.d.book.s["decision"] or {}).get("go"))
        path = os.path.join(self.tmp.name, "night.json")
        self.night_lot(D0, prev("20261211"), path=path)
        d = self.day("open", path=path, prev=prev(D0))
        self.feed(d, "085900")                                              # 시계: 시가 매도를 만든다
        self.assertEqual(self.feed(d, "091000", CH.tk(G, "091000", 4100.0, 4080.0)), 1)         # 9:10에야 온 첫 체결(시가 칸 4,080)
        o = [o for o in d.d.book.s["acc"]["gen"]["orders"].values() if o["side"] == "sell"]
        self.assertEqual([x["how"] for x in o], ["now"])                    # 장부가 시가(늦게 붙음)를 들었다 → 바로 파는 주문으로 바꿨다
        self.assertTrue(any("늦게 붙음" in m for m in d.log.msgs()))

    def test_anomaly_line_fails_and_the_print_is_still_used(self):
        """시각이 거꾸로 찍힌 체결을 알리는 줄을 못 적어도 그 체결은 다룬다(장부가 값을 본다)."""
        d = CH.Day(self, path=self.path)
        log, fk = self.real_log(d)
        self.assertEqual(self.morning(d), 0)
        self.assertEqual(self.feed(d, "090100", CH.tk(G, "090100", 4700.0)), 0)
        fk.match, fk.fail = "거꾸로".encode(), 1
        self.assertEqual(self.feed(d, "090101", CH.tk(G, "090050", 4650.0)), 0)
        self.assertEqual(d.d.book.last[G][1], 4650.0)
        log.w(None, "alert", msg="끝")
        self.assertEqual(len([r for r in self.rows(log) if r["kind"] == "anomaly"]), 1)

    def test_every_last_line_of_the_day_fails(self):
        """끊긴 채 끝난 날의 마지막 줄들(장 끝 기록 없음 · 기록이 끝남 · 판정 못 함 · 끝): 하나도 못 적어도 요약은 나온다."""
        class Kinds(R7.Flaky):
            def write(self, b):
                if self.fail and any(('"kind": "%s"' % k).encode() in b for k in ("alert", "decision", "end")):
                    raise OSError(28, "No space left on device")
                return self.f.write(b)
        d = CH.Day(self, path=self.path)
        log, fk = self.real_log(d, Kinds)
        self.assertEqual(self.morning(d), 0)                                # 샀다. 그 뒤로 체결이 없다(끊김)
        d.now, fk.fail = S("154000"), 1
        s = d.d.finish()
        self.assertTrue(s["no_close"])
        self.assertEqual(sorted(x[1] for x in log.late), ["alert", "alert", "alert", "end"])
        fk.fail = 0
        log.close()
        self.assertEqual([r["kind"] for r in self.rows(log)][-4:], ["alert", "alert", "alert", "end"])
        d = CH.Day(self, path=os.path.join(self.tmp.name, "none.json"))     # 지수만 오고 종목 체결이 없던 날: 판정 못 함 줄
        log, fk = self.real_log(d, Kinds, "none.jsonl")
        self.feed(d, "090030", ("index", "kq", S("090030"), 760.0, 760.0))
        d.now, fk.fail = S("154000"), 1
        s = d.d.finish()
        self.assertEqual((s["decision"]["go"], sorted(x[1] for x in log.late)), (False, ["decision", "end"]))


class RedoneTickLeavesItsOwnOrderToTheNextPrint(R4.Base):
    """주문 줄을 못 적으면 장부를 파일에서 다시 읽고 같은 체결을 다시 넣는다. 실패한 시도가 그 체결을 보고 만든 주문은 파일에 남아 있어,
    그대로 두면 다음 체결이 아니라 그 체결의 값에 셈해져 좋게 적혔다(한도 매도는 한 체결 앞의 더 높은 값, 첫 체결을 기다린 낮 매수는 더 싼 값)."""
    feed, morning = R7.LedgerHearsEvenIfTheLineFails.feed, R7.LedgerHearsEvenIfTheLineFails.morning   # 도구만 빌린다(시험은 물려받지 않는다)
    real_log, rows = TickIsFinishedEvenIfALineFails.real_log, TickIsFinishedEvenIfALineFails.rows

    def book_again(self, d, log, path):
        d.d.book_make = lambda: BK.Book(path, "20261215", 10_000_000, prev_close=lambda c: None, weight=lambda c: 1.0,
                                        note=lambda kind, t, **kw: log.w(t, kind, **kw))

    def to_the_limit(self, fail, cls=R7.Flaky):
        path = os.path.join(self.tmp.name, "lim_%d.json" % fail)
        d = CH.Day(self, path=path)
        log, fk = self.real_log(d, cls, "lim_%d.jsonl" % fail)
        self.book_again(d, log, path)
        self.assertEqual(self.morning(d), 0)
        fk.match, fk.fail = b'"book_order"', fail                           # 아침 뒤의 첫 주문 줄 = 일반 계좌의 한도 매도
        px, t, bad, seen = 4700.0, S("100000"), 0, []
        for i in range(11):                                                 # 2.5%씩(값 튐 3%에 안 걸리게): 아홉째 체결에서 한도 −20%에 닿아 주문을 만들고, 열째 체결의 매수호가에 판다
            px = float(round(px * 0.975))
            h = SH.hms(t).replace(":", "")
            bad += self.feed(d, h, CH.tk(G, h, px), CH.tk(K, h, 56000.0), ("idle", t))
            seen.append((px, dict(d.legs("gen"))))
            t += 10
        log.w(None, "alert", msg="끝")
        return d, log, bad, seen

    def test_limit_sell_is_filled_at_the_next_print(self):
        d0, log0, bad0, seen0 = self.to_the_limit(0)
        for fail, cls in ((1, R7.Flaky), (2, Streak)):                      # 한 번 / 다시 읽었다는 알림까지 두 번 이어서
            with self.subTest(fail=fail):
                d1, log1, bad1, seen1 = self.to_the_limit(fail, cls)
                self.assertEqual((bad0, bad1), (0, 0))                      # 장부가 다시 읽어 이어 가므로 체결 하나도 버리지 않는다
                self.assertEqual(seen1, seen0)                              # 체결마다 든 수량이 같다(같은 체결에서 팔렸다)
                a0, a1 = d0.d.book.s["acc"]["gen"], d1.d.book.s["acc"]["gen"]
                self.assertTrue(a0["halted"] and a1["halted"])
                self.assertEqual((a1["cash"], a1["trades"], a1["legs"]), (a0["cash"], a0["trades"], {}))
                fills = lambda log: [(r["t"], r["px"], r["qty"]) for r in self.rows(log) if r["kind"] == "book_fill" and r["side"] == "매도"]
                self.assertEqual(fills(log1), fills(log0))
                self.assertEqual(len(fills(log1)), 1)
                self.assertEqual(len([r for r in self.rows(log1) if r["kind"] == "book_order" and r["side"] == "매도"]), 1)   # 못 적은 주문 줄도 한 번 적힌다
                self.assertEqual(len([r for r in self.rows(log1) if "한도" in str(r.get("msg")) and "모두 팔고" in str(r.get("msg"))]), 1)   # 한도 알림도 한 번
                self.assertTrue(SH.verify_log(log1.path))
        sold = [px for px, legs in seen0 if not legs][0]
        self.assertEqual(d0.d.book.s["acc"]["gen"]["trades"][-1]["sell"], sold)   # 수량이 없어진 그 체결의 값(= 한도에 닿은 다음 체결)에 팔렸다

    def first_print_late(self, fail):
        """판정 때 229200의 오늘 체결이 아직 없다(늦게 열림) → 첫 체결에서 크기를 정해 주문하고 그 다음 체결의 매도호가에 산다."""
        path = os.path.join(self.tmp.name, "wb_%d.json" % fail)
        d = CH.Day(self, path=path)
        log, fk = self.real_log(d, name="wb_%d.jsonl" % fail)
        self.book_again(d, log, path)
        bad = self.feed(d, "090005", CH.tk(K, "090005", 56000, 56000.0), CH.tk(G, "090005", 4700.0, 4700.0))
        bad += self.feed(d, "090030", ("index", "kq", S("090030"), 760.0, 760.0), ("index", "ks", S("090030"), 5260.0, 5260.0), ("idle", S("090030")))
        bad += self.feed(d, "090031", CH.tk(G, "090031", 4700.0), ("idle", S("090031")))
        self.assertTrue(d.d.book.s["acc"]["pen"].get("wait_buy"))
        self.assertEqual((sorted(d.legs("gen")), d.legs("pen")), (["day"], {}))
        fk.match, fk.fail = b'"book_order"', fail                           # 다음 주문 줄 = 퇴직연금의 낮 매수(첫 체결에서 만든다)
        bad += self.feed(d, "090040", CH.tk(P, "090040", 12000.0, 12000.0), ("idle", S("090040")))
        first = dict(d.legs("pen"))
        bad += self.feed(d, "090041", CH.tk(P, "090041", 12050.0), ("idle", S("090041")))
        log.w(None, "alert", msg="끝")
        return d, log, bad, first

    def test_day_buy_that_waited_for_the_first_print_is_filled_at_the_next_print(self):
        d0, log0, bad0, first0 = self.first_print_late(0)
        d1, log1, bad1, first1 = self.first_print_late(1)
        self.assertEqual((bad0, bad1, first0, first1), (0, 0, {}, {}))      # 첫 체결에서는 아직 사지 않았다(전에는 줄을 못 적은 쪽만 첫 체결의 값에 샀다)
        a0, a1 = d0.d.book.s["acc"]["pen"], d1.d.book.s["acc"]["pen"]
        self.assertEqual(a0["legs"]["day"]["buy"], 12050.0 + SH.tick_size(12050.0))   # 다음 체결의 매도호가
        self.assertEqual((a1["cash"], a1["legs"]), (a0["cash"], a0["legs"]))
        self.assertEqual(len([r for r in self.rows(log1) if r["kind"] == "book_order" and r["acc"] == "퇴직연금"]), 1)
        self.assertTrue(SH.verify_log(log1.path))

    def test_only_the_named_orders_wait(self):
        """다시 넣는 체결에서 미루는 것은 실패한 시도가 만든 주문뿐이다: 그 앞에 만들어 둔 주문(같은 초라도)은 그 체결에 셈한다."""
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        q, i = b.s["acc"]["gen"]["legs"]["day"]["qty"], "%s:x:sell" % D1
        self.assertIsNotNone(b._order("gen", "day", "sell", q, "now", S("100000"), name="x"))
        b.on_tick(G, S("100000"), 3990.0, 3995.0, 3990.0, redo={("gen", i)})
        self.assertEqual(b.s["acc"]["gen"]["legs"]["day"]["qty"], q)        # 이름이 넘어온 주문: 이번에는 셈하지 않는다
        b.on_tick(G, S("100000"), 3980.0, 3985.0, 3980.0, redo={("pen", i), ("gen", "%s:y:sell" % D1)})
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})                     # 다른 계좌 · 다른 이름이 넘어온 것은 상관없다: 같은 초의 체결에 셈한다
        self.assertEqual(b.s["acc"]["gen"]["trades"][-1]["sell"], 3980.0)

    def test_made_orders_are_those_of_this_print_only(self):
        b = self.book(D1, prev(D0))
        self.buy_day(b)
        b._order("gen", "day", "sell", 1, "now", S("100000"), name="x")
        self.assertEqual(b._made, [("gen", "%s:x:sell" % D1)])
        b.on_tick(K, S("100001"), 56000.0, 56005.0, 56000.0)                # 다음 체결(어느 종목이든)에서 비운다
        self.assertEqual(b._made, [])


class SaveTellOnce(R4.Base):
    def test_already_told_alert_leaves_no_debt_in_the_file(self):
        """이미 한 알림(같은 열쇠)이면 빚을 만들지 않는다: 만들면 저장한 뒤 죽었을 때 다시 뜬 장부가 같은 알림을 또 적는다."""
        b = self.book(D1, prev(D0))
        b.tell("toclose:gen", S("152000"), "일반: 바로 팔지 못한 매도를 종가 단일가로 돌림")
        save = b.save

        def dies_after_saving():
            save()
            raise Kill
        b.save = dies_after_saving
        with self.assertRaises(Kill):
            b._save_tell("toclose:gen", S("152001"), "일반: 바로 팔지 못한 매도를 종가 단일가로 돌림")
        with open(self.path, encoding="utf-8") as f:
            self.assertNotIn("owed", json.load(f))

    def test_quiet_saves_without_telling(self):
        b = self.book(D1, prev(D0))
        b._save_tell("toclose:gen", S("152000"), "알림", quiet=True)
        self.assertEqual((self.alerts(), b.owed, "toclose:gen" in b.told), ([], {}, False))
        with open(self.path, encoding="utf-8") as f:
            self.assertNotIn("owed", json.load(f))


# ================================================================ 읽는 쪽 · 프로그램 전체
def raw_tick(code, hhmmss, px):
    return json.dumps({"trnm": "REAL", "data": [{"type": "0B", "item": code, "values": {"20": hhmmss, "10": "+%d" % px, "11": "+15", "15": "10", "16": "+%d" % px, "27": "+%d" % (px + 5), "28": "+%d" % px, "290": "2"}}]}, ensure_ascii=False)


class ReadersSurviveATornLine(unittest.TestCase):
    """반만 적힌 줄이 한글 글자 가운데서 끊겨 있는 파일: 글로 열어 줄을 꺼내는 곳마다 UnicodeDecodeError로 죽었다(장 뒤 맞대기 · 다시 흘리기 · 새 날 재기)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.day = "20261215"
        torn = json.dumps({"trnm": "REAL", "data": [{"type": "0s", "item": "", "values": {"20": "090000", "215": "3", "msg": "장시작"}}]}, ensure_ascii=False).encode("utf-8")
        cut = torn.index("장시작".encode("utf-8")) + 1                       # '장'의 첫 바이트 뒤에서 끊긴다
        self.raw = raw_tick(G, "090005", 4700).encode() + b"\n" + torn[:cut] + raw_tick(G, "090006", 4705).encode() + b"\n" + raw_tick(G, "090007", 4710).encode() + b"\n"
        with self.assertRaises(UnicodeDecodeError):
            self.raw.decode("utf-8")

    def put(self, *parts):
        path = os.path.join(self.tmp.name, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(self.raw)
        return path

    def test_replay_reader(self):
        ticks = list(SH.ticks_from_live(self.put("live_record_%s.jsonl" % self.day), [G]))
        self.assertEqual([(t.t, t.price) for t in ticks], [(S("090005"), 4700.0), (S("090007"), 4710.0)])   # 끊긴 줄에 붙은 줄만 빠진다

    def test_parity_reader(self):
        from sim import parity as PA
        log = SH.Log(os.path.join(self.tmp.name, "shadow_%s_live.jsonl" % self.day))
        log.w(S("090005"), "open", code=G, price=4700.0)
        log.close()
        line = json.dumps({"seq": 2, "t": None, "kind": "alert", "msg": "한글이 든 알림"}, ensure_ascii=False).encode("utf-8")
        with open(log.path, "ab") as f:
            f.write(line[:line.index("한글".encode("utf-8")) + 2])
        with mock.patch.object(PA, "SH", self.tmp.name):
            x = PA.read_live(self.day)
        self.assertEqual((x["logs"], x["opens"][G]["px"]), (1, 4700.0))

    def test_preopen_reader(self):
        from sim import preopen_err as PE
        self.put("live_record_%s.jsonl" % self.day)
        with mock.patch.object(PE, "SH", self.tmp.name), mock.patch.object(PE, "CODES", [G]):
            r = PE.read(self.day)
        self.assertEqual([x[:2] for x in r["tr"][G]], [(S("090005"), 4700.0), (S("090007"), 4710.0)])

    def test_newseat_reader(self):
        from sim import newseat as NS
        self.put("shadow", "live_record_%s.jsonl" % self.day)
        with mock.patch.object(NS, "DATA", self.tmp.name):
            NS.asks(self.day, [(G, "090005")])                              # 오류 없이


class WholeRunsOnABadDisk(unittest.TestCase):
    def run_live(self, wrap, *a, **kw):
        logs = []

        class L(SH.Log):
            def __init__(s, *x, **k):
                super().__init__(*x, **k)
                s.f = wrap(s.f)
                logs.append(s)
        with mock.patch.object(SH, "Log", L):
            try:
                return R3.run_live(*a, **kw), logs
            except OSError as e:
                return e, logs

    def test_decision_line_cut_inside_a_korean_letter_and_never_erased(self):
        """판정 줄이 한글 글자 가운데서 끊기고 지우지도 못한 날: 전에는 하루 끝에 기록을 검사하다 죽어 그날의 요약이 없었다."""
        class F(R7.Flaky):
            done = False

            def write(self, b):
                if b'"kind": "decision"' in b and not self.done:
                    self.done = True
                    self.f.write(b[:b.index("시험".encode("utf-8")) + 1])
                    raise OSError(5, "Input/output error")
                return self.f.write(b)

            def truncate(self, n):
                raise OSError(5, "Input/output error")
        r, logs = self.run_live(F, "085900", R3.market, stop_at="090200")
        self.assertIsInstance(r, dict, r)
        self.assertEqual((r["rc"], r["summary"].get("day"), r["summary"].get("log_ok")), (0, R3.LIVE_DAY, False))
        self.assertIn("해시 사슬 깨짐", r["said"])

    def test_two_failed_writes_kill_the_process_but_the_kept_lines_are_written(self):
        """쓰기가 연달아 두 번 실패하면 프로세스는 전처럼 죽는다(다시 띄우는 것은 run_shadow.sh). 다만 들고 있던 줄을 닫으면서 한 번 더 적어 본다: 전에는 메모리와 같이 사라졌다."""
        class F(R7.Flaky):
            def write(self, b):
                if self.fail and SH.now_sec() >= S("100000"):
                    self.fail -= 1
                    raise OSError(28, "No space left on device")
                return self.f.write(b)

        def wrap(f):
            x = F(f)
            x.fail = 2
            return x
        drop = [1]
        flow = lambda now, ws: {"drop": 1} if now >= S("100000") and drop and drop.pop() else R3.market(now, ws)
        r, logs = self.run_live(wrap, "095900", flow, stop_at="100300")
        self.assertIsInstance(r, OSError, r)
        kinds = [(x["kind"], x.get("type") or (x.get("msg") or "")[:8]) for x in logs[-1].rows]
        self.assertIn(("market_event", "disconnected"), kinds)
        self.assertIn(("alert", "체결 처리 오류"), kinds)
        self.assertEqual(logs[-1].late, [])
        self.assertTrue(logs[-1].f.f.closed)

    def test_lines_never_written_are_counted_in_the_summary(self):
        class F(R7.Flaky):
            def write(self, b):
                if b'"kind": "end"' in b:
                    raise OSError(28, "No space left on device")
                return self.f.write(b)
        r, logs = self.run_live(F, "085900", R3.market, stop_at="090200")
        self.assertIsInstance(r, dict, r)
        self.assertEqual((r["rc"], r["summary"].get("log_unwritten"), r["summary"].get("log_ok")), (0, 1, True))
        self.assertIn("끝내 적지 못한 줄 1개", r["said"])
        r, logs = self.run_live(R7.Flaky, "085900", R3.market, stop_at="090200")
        self.assertNotIn("log_unwritten", r["summary"])                     # 보통 날의 요약은 전과 같다
        self.assertNotIn("적지 못한", r["said"])


if __name__ == "__main__":
    unittest.main()
