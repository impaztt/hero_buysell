"""알리는 길 하나(live/notify.py)"""
import contextlib
import io
import json
import os
import tempfile
import unittest

from live import notify as N


class Send(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.path = os.path.join(self.t.name, "sub", "notify.jsonl")
        self.got = []
        self.old = dict(N.SINKS)
        N.register("mac", lambda rec: self.got.append((rec["level"], rec["title"], rec["msg"])) or True)
        self.addCleanup(lambda: (N.SINKS.clear(), N.SINKS.update(self.old)))

    def rows(self):
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def test_writes_file_and_calls_sink(self):
        r = N.send("crit", "그림자 매매", "충전기가\n꽂혀 있지 않음", key="power", now=1000.0, path=self.path)
        self.assertEqual(r["sent"], ["mac"])
        self.assertEqual(self.got, [("crit", "그림자 매매", "충전기가 꽂혀 있지 않음")])      # 줄바꿈은 뺀다
        self.assertEqual(self.rows()[0]["key"], "power")

    def test_same_key_is_muted_for_ten_minutes(self):
        N.send("warn", "t", "m", key="k", now=1000.0, path=self.path)
        r2 = N.send("warn", "t", "m", key="k", now=1000.0 + 599, path=self.path)
        r3 = N.send("warn", "t", "m", key="k", now=1000.0 + 601, path=self.path)
        self.assertTrue(r2.get("muted"))
        self.assertFalse(r3.get("muted"))
        self.assertEqual(len(self.got), 2)
        self.assertEqual(len(self.rows()), 3)                                            # 울리지 않은 것도 파일에는 남는다

    def test_worse_level_is_not_muted(self):
        N.send("warn", "t", "m", key="k", now=1000.0, path=self.path)
        r = N.send("crit", "t", "m2", key="k", now=1010.0, path=self.path)
        self.assertFalse(r.get("muted"))
        self.assertEqual([g[0] for g in self.got], ["warn", "crit"])

    def test_no_key_is_never_muted(self):
        for i in range(3):
            N.send("warn", "t", "m", now=1000.0 + i, path=self.path)
        self.assertEqual(len(self.got), 3)

    def test_ok_rings_once_only_after_a_problem(self):
        self.assertTrue(N.send("ok", "t", "다시 받는 중", key="health", now=1.0, path=self.path).get("muted"))   # 울린 적이 없다
        N.send("crit", "t", "끊김", key="health", now=2.0, path=self.path)
        self.assertFalse(N.send("ok", "t", "다시 받는 중", key="health", now=3.0, path=self.path).get("muted"))
        self.assertTrue(N.send("ok", "t", "다시 받는 중", key="health", now=4.0, path=self.path).get("muted"))
        r = N.send("crit", "t", "또 끊김", key="health", now=5.0, path=self.path)                                # 풀린 뒤의 새 문제는 10분 안이어도 울린다
        self.assertFalse(r.get("muted"))
        self.assertEqual([g[0] for g in self.got], ["crit", "ok", "crit"])

    def test_info_goes_to_file_only(self):
        r = N.send("info", "t", "m", now=1.0, path=self.path)
        self.assertEqual((r["sent"], self.got), ([], []))
        self.assertEqual(len(self.rows()), 1)

    def test_broken_sink_does_not_raise_and_file_is_kept(self):
        def boom(rec):
            raise RuntimeError("알림 센터가 막힘")
        N.register("mac", boom)
        r = N.send("crit", "t", "m", now=1.0, path=self.path)
        self.assertEqual(r["failed"], ["mac(RuntimeError)"])
        self.assertEqual(len(self.rows()), 1)

    def test_unwritable_path_does_not_raise(self):
        blocker = os.path.join(self.t.name, "file")
        open(blocker, "w").close()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            r = N.send("crit", "t", "m", now=1.0, path=os.path.join(blocker, "x", "notify.jsonl"))   # 폴더 자리에 파일이 있다
        self.assertIn("알림을 파일에 남기지 못함", err.getvalue())                                  # 표준 오류에라도 남긴다
        self.assertEqual(r["sent"], ["mac"])                                                     # 파일에 못 남겨도 알림은 간다

    def test_phone_slot_sends_nothing(self):
        self.assertFalse(N.sink_phone({"level": "crit", "title": "t", "msg": "m"}))
        r = N.send("crit", "t", "m", now=1.0, path=self.path, sinks=("mac", "phone"))
        self.assertEqual((r["sent"], r["failed"]), (["mac"], ["phone"]))

    def test_tail(self):
        for i in range(5):
            N.send("info", "t", "m%d" % i, now=float(i), path=self.path)
        self.assertEqual([r["msg"] for r in N.tail(2, self.path)], ["m3", "m4"])
        self.assertEqual(N.tail(2, os.path.join(self.t.name, "none.jsonl")), [])

    def test_broken_characters_do_not_lose_the_alert(self):
        """launchd에는 로캘이 없어 셸의 cut -c가 한글 가운데를 자른다 → 인자에 짝 없는 대리 문자가 들어온다(팀 8 검토 F2).
        그대로 두면 알림 센터가 인자를 거절하고 파일에도 쓰지 못한다."""
        cut = "아침 판정 준비가 실패(kq 20261222 · ks 2026\udcec\udc9e)"            # 바이트로 잘린 글이 sys.argv로 들어온 모양
        r = N.send("warn", "그림자 매매", cut, key="prepare", now=1000.0, path=self.path)
        self.assertEqual(r["sent"], ["mac"])
        self.assertNotIn("\udcec", self.got[0][2])
        self.got[0][2].encode("utf-8")                                                   # 알림 센터로 넘길 수 있는 글이다
        self.assertIn("아침 판정 준비가 실패", self.rows()[0]["msg"])                     # 파일에도 남았다

    def test_a_write_that_fails_for_any_reason_does_not_raise(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            r = N.send("warn", "t", "m", key="k\udcff", now=1000.0, path=self.path)     # 이름(key)에 쓸 수 없는 글자: 파일 쓰기가 OSError가 아닌 오류로 실패한다
        self.assertEqual(r["sent"], ["mac"])                                             # 알림은 떴다
        self.assertIn("파일에 남기지 못함", err.getvalue())


class Mac(unittest.TestCase):
    def test_text_is_passed_as_arguments_not_as_script(self):
        seen = []

        class R:
            returncode = 0
        ok = N.sink_mac({"level": "crit", "title": 'a"b', "msg": 'x" & do shell script "rm -rf ~" & "' + "가" * 400}, run=lambda cmd, **kw: seen.append(cmd) or R())
        self.assertTrue(ok)
        cmd = seen[0]
        script = [cmd[i + 1] for i, x in enumerate(cmd) if x == "-e"]
        self.assertFalse(any("rm -rf" in s or 'a"b' in s for s in script))                # 글은 스크립트에 섞이지 않는다
        self.assertIn('sound name "Sosumi"', script[1])
        self.assertEqual(cmd[-2], '[급함] a"b')
        self.assertLessEqual(len(cmd[-1]), N.MAX_LEN)

    def test_failed_osascript_is_reported(self):
        class R:
            returncode = 1
        self.assertFalse(N.sink_mac({"level": "warn", "title": "t", "msg": "m"}, run=lambda cmd, **kw: R()))


if __name__ == "__main__":
    unittest.main()
