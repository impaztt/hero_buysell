"""살아 있는지 보기(live/health.py): 밖에서 보는 '지금 받고 있는가'."""
import json
import os
import tempfile
import time
import unittest

from live import health as H

DAY = "20261223"


def S(hhmmss):
    return int(hhmmss[:2]) * 3600 + int(hhmmss[2:4]) * 60 + int(hhmmss[4:])


class Status(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = self.t.name
        self.sh = os.path.join(self.root, "collect", "data", "shadow")
        os.makedirs(self.sh)
        self.day0 = time.mktime(time.strptime(DAY, "%Y%m%d"))

    def w(self, name, text, age=None, now_s=None):
        p = os.path.join(self.sh, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        if age is not None:
            ts = self.day0 + now_s - age
            os.utime(p, (ts, ts))

    def ev(self, *events):
        self.w("shadow_%s_live.jsonl" % DAY, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))

    def st(self, hhmmss, ps=((92619, DAY),), weekday=2):
        now_s = S(hhmmss)
        return H.status(self.root, DAY, self.day0 + now_s, now_s, list(ps) if ps is not None else None, weekday)

    def test_receiving(self):
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=8, now_s=S("100000"))
        self.ev({"kind": "market_event", "type": "connected", "values": {}}, {"kind": "decision", "go": False})
        s = self.st("100000")
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("ok", 0))
        self.assertIn("쉰다", s["msg"])

    def test_dec22_dead_link_looks_alive_but_quiet(self):
        """12-22 13:50 ~ 15:02: 프로세스는 살아 있고 연결도 '붙음'인데 아무것도 오지 않았다."""
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=600, now_s=S("140000"))
        self.ev({"kind": "market_event", "type": "connected", "values": {}})
        s = self.st("140000")
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("quiet", 2))
        self.assertIn("600초", s["msg"])

    def test_quiet_limit_is_loose_before_open(self):
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=200, now_s=S("085500"))
        self.assertEqual(self.st("085500")["state"], "ok")                     # 장 전에는 6분까지 조용할 수 있다
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=200, now_s=S("093000"))
        self.assertEqual(self.st("093000")["state"], "quiet")

    def test_dec21_never_received(self):
        """12-21: 08:35에 떴지만 잠들어 09:27까지 한 줄도 못 받았다."""
        self.ev({"kind": "market_event", "type": "disconnected", "values": {"error": "gaierror: [Errno 8] nodename nor servname provided, or not known"}})
        s = self.st("090500")
        self.assertEqual(s["state"], "quiet")
        self.assertIn("한 줄도 받지 못함", s["msg"])
        self.assertIn("망", s["todo"])

    def test_ip_refused_hint(self):
        self.ev({"kind": "market_event", "type": "disconnected", "values": {"error": "RuntimeError: [8050] IP 미등록"}})
        self.assertIn("IP 등록", self.st("090500")["todo"])

    def test_not_running_in_session(self):
        s = self.st("100000", ps=())
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("down", 3))

    def test_unknown_process_list_is_not_down(self):
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=5, now_s=S("100000"))
        self.assertEqual(self.st("100000", ps=None)["state"], "ok")            # 프로세스 목록을 못 읽었으면 받은 흔적으로만 본다

    def test_yesterdays_process_left_over(self):
        """배터리가 바닥나 최대 절전 → 다음 날 아침에 깨면 어제의 프로그램이 그대로 살아 있다."""
        s = self.st("085000", ps=((4242, "20261222"),))
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("stale", 4))
        self.assertIn("4242", s["todo"])

    def test_waiting_and_done(self):
        self.assertEqual(self.st("082000", ps=())["state"], "wait")
        self.assertEqual(self.st("100000", ps=(), weekday=5)["state"], "wait")
        self.assertEqual(self.st("160000", ps=())["state"], "done")
        self.w("OFF", "")
        self.assertEqual(self.st("100000", ps=())["state"], "wait")

    def test_normal_end_and_early_end(self):
        self.w("run_%s.txt" % DAY, "== 08:35:01 그림자 매매 시작\n== 15:40:00 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다\n")
        self.assertEqual(self.st("154030", ps=())["state"], "done")
        self.w("run_%s.txt" % DAY, "== 08:35:01 그림자 매매 시작\n== 10:12:07 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다\n")
        s = self.st("101500", ps=())
        self.assertEqual(s["state"], "down")                                    # 장중에 끝났다 = 죽었다
        self.assertIn("10:12:07", s["msg"])

    def test_closed_market_day_is_done_not_down(self):
        self.w("run_%s.txt" % DAY, "== 08:35:01 그림자 매매 시작\n== 10:30:05 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다\n")
        self.ev({"kind": "alert", "msg": "10:30이 지났고 붙어서 37분을 들었는데 체결도 지수도 없음 — 장이 열리지 않은 날로 보고 끝낸다."})
        self.assertEqual(self.st("110000", ps=())["state"], "done")

    def test_listed_holiday_is_quiet_without_alarm(self):
        """12-25(성탄절): 프로그램은 뜨지만 아무것도 오지 않는 것이 정상 → 울리지 않는다. 10:30에 스스로 끝난 뒤에도."""
        now_s = S("093000")
        day0 = time.mktime(time.strptime("20261225", "%Y%m%d"))
        s = H.status(self.root, "20261225", day0 + now_s, now_s, [(1, "20261225")], 4)
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("wait", 0))
        self.assertIn("성탄절", s["msg"])
        s = H.status(self.root, "20261225", day0 + S("110000"), S("110000"), [], 4)
        self.assertEqual(s["state"], "done")
        s = H.status(self.root, "20261225", day0 + S("093000"), S("093000"), [], 4)       # 10:30 전인데 떠 있지 않다 → 띄우지 못한 것
        self.assertEqual(s["state"], "down")

    def test_wrongly_listed_holiday_still_shows_receiving(self):
        """휴장일 표가 틀려 장이 열린 날: 시세가 오면 '받는 중'으로 보인다(표는 조용함을 봐줄 뿐이다)."""
        day0 = time.mktime(time.strptime("20261225", "%Y%m%d"))
        p = os.path.join(self.sh, "live_record_20261225.jsonl")
        open(p, "w").close()
        os.utime(p, (day0 + S("100000") - 3, day0 + S("100000") - 3))
        s = H.status(self.root, "20261225", day0 + S("100000"), S("100000"), [(1, "20261225")], 4)
        self.assertEqual(s["state"], "ok")

    def test_late_open_day_uses_the_loose_limit_until_ten(self):
        day0 = time.mktime(time.strptime("20270104", "%Y%m%d"))
        p = os.path.join(self.sh, "live_record_20270104.jsonl")
        open(p, "w").close()
        os.utime(p, (day0 + S("093000") - 100, day0 + S("093000") - 100))
        self.assertEqual(H.status(self.root, "20270104", day0 + S("093000"), S("093000"), [(1, "20270104")], 0)["state"], "ok")       # 10시에 여는 날의 09:30: 100초 조용해도 된다
        os.utime(p, (day0 + S("100500") - 100, day0 + S("100500") - 100))
        self.assertEqual(H.status(self.root, "20270104", day0 + S("100500"), S("100500"), [(1, "20270104")], 0)["state"], "quiet")

    def test_heartbeat_tells_decider_is_not_ready(self):
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=3, now_s=S("090130"))
        self.w("heartbeat.json", json.dumps({"day": DAY, "ts": self.day0 + S("090128"), "decider_ok": False, "decided": False, "halted": False, "ticks": 10}))
        s = self.st("090130")
        self.assertEqual(s["state"], "quiet")
        self.assertIn("판정 서버", s["msg"])
        self.w("heartbeat.json", json.dumps({"day": DAY, "ts": self.day0 + S("080000"), "decider_ok": False, "decided": False}))   # 옛 박동은 쓰지 않는다
        self.assertEqual(self.st("090130")["state"], "ok")

    def test_latest_log_is_used_after_a_restart(self):
        self.w("shadow_%s_live.jsonl" % DAY, json.dumps({"kind": "market_event", "type": "disconnected", "values": {"error": "x"}}) + "\n", age=3000, now_s=S("110000"))
        self.w("shadow_%s_live_103000.jsonl" % DAY, json.dumps({"kind": "market_event", "type": "connected", "values": {}}) + "\n", age=10, now_s=S("110000"))
        self.w("live_record_%s.jsonl" % DAY, "x\n", age=4, now_s=S("110000"))
        s = self.st("110000")
        self.assertEqual((s["state"], s["conn"]), ("ok", "connected"))


class Procs(unittest.TestCase):
    def test_only_python_processes_and_birth_day(self):
        class R:
            def __init__(self, out):
                self.stdout = out

        def run(cmd, **kw):
            if cmd[0] == "pgrep":
                return R("92617 /opt/homebrew/bin/uv tool uvx --from kwcli python -m live.shadow live\n92619 python -m live.shadow live\n77 zsh -c grep 'live.shadow live' x\n")
            return R("Tue Dec 22 08:35:20 2026    \n")
        self.assertEqual(H.procs(run), [(92619, "20261222")])

    def test_unreadable(self):
        def run(cmd, **kw):
            raise OSError("no pgrep")
        self.assertIsNone(H.procs(run))


class ClosedDayWording(Status):
    def closed(self, day):
        sh = os.path.join(self.root, "collect", "data", "shadow")
        with open(os.path.join(sh, "run_%s.txt" % day), "w", encoding="utf-8") as f:
            f.write("== 08:35:40 그림자 매매 시작(주문 없음, 시세만 받음)\n== 10:30:04 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile).\n")
        with open(os.path.join(sh, "shadow_%s_live.jsonl" % day), "w", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "alert", "msg": "10:30이 지났고 붙어서 37분을 들었는데 체결도 지수도 없음 — 장이 열리지 않은 날로 보고 끝낸다."}, ensure_ascii=False) + "\n")
        now_s = S("110000")
        return H.status(self.root, day, time.mktime(time.strptime(day, "%Y%m%d")) + now_s, now_s, [], 4 if day == "20261225" else 2)

    def test_table_holiday(self):
        s = self.closed("20261225")
        self.assertEqual(s["state"], "done")
        self.assertNotIn("표에는 없는", s["msg"])

    def test_closed_on_a_day_that_is_not_in_the_table(self):
        s = self.closed(DAY)                                                    # 끝난 것은 끝난 것이다(1분마다 울리지 않는다). 다만 표에 없는 날이라고 말한다
        self.assertEqual(s["state"], "done")
        self.assertIn("휴장일 표에는 없는 날", s["msg"])


class LauncherWithoutTheProgram(Status):
    """띄우는 스크립트는 떠 있는데 파이썬이 아직 없을 때(팀 8 검토 F4): '스크립트를 띄운다'고 잘못 알리지 않는다."""

    def up(self, hhmmss, up=True):
        now_s = S(hhmmss)
        return H.status(self.root, DAY, self.day0 + now_s, now_s, [], 2, up)

    def test_starting_is_wait_not_down(self):
        self.w("run_%s.txt" % DAY, "== 08:35:12 망을 기다리는 중(이름 찾기가 안 됨)\n== 08:36:05 1초 판정 준비 1번째\n  cause: dns error\n")
        s = self.up("083630")
        self.assertEqual((s["state"], H.CODE[s["state"]]), ("wait", 0))
        self.assertIn("띄우는 중", s["msg"])
        self.assertEqual(self.up("083630", up=False)["state"], "down")          # 스크립트도 없으면 예전처럼
        self.assertEqual(self.up("083630", up=None)["state"], "down")           # 모르면 예전처럼

    def test_stuck_launcher_is_down_without_telling_to_start_another(self):
        self.w("run_%s.txt" % DAY, "== 08:36:05 1초 판정 준비 1번째\n")
        s = self.up("084400")
        self.assertEqual(s["state"], "down")
        self.assertIn("7분째", s["msg"])
        self.assertNotIn("를 띄운다", s["todo"])
        self.assertIn("또 띄우지 않는다", s["todo"])

    def test_demo_registration_says_what_to_do(self):
        self.w("run_%s.txt" % DAY, "== 08:35:40 그림자 매매 시작(주문 없음, 시세만 받음)\n"
               + "".join("!! 08:%02d:41 키움 등록이 실전 서버가 아님(지금 고른 것: 모의) — 붙지 않는다. 터미널에서 kiwoomcli auth switch <실전 별칭> 으로 되돌린다\n" % m for m in (35, 36, 37)))
        s = self.up("110000")
        self.assertEqual(s["state"], "down")
        self.assertIn("모의 서버", s["msg"])
        self.assertIn("kiwoomcli auth switch", s["todo"])
        self.assertNotIn("run_shadow.sh 를 띄운다", s["todo"])

    def test_restart_pause_is_wait(self):
        self.w("run_%s.txt" % DAY, "== 08:35:40 그림자 매매 시작(주문 없음, 시세만 받음)\n!! 11:00:00 그림자 매매가 장중에 죽음(끝난 값 137) — 1번째\n")
        self.assertEqual(self.up("110005")["state"], "wait")                    # 10초 뒤 다시 띄우기 전

    def test_launcher_process_line(self):
        class R:
            def __init__(self, out):
                self.stdout = out
        yes = ["812 /bin/bash /Users/x/IdeaProjects/hero_buysell/live/run_shadow.sh", "813 bash ./run_shadow.sh", "814 /bin/sh live/run_shadow.sh"]
        no = ["900 vim live/run_shadow.sh", "901 caffeinate -ims -w 812", "902 zsh -c grep run_shadow.sh x", "903 tail -f run_shadow.sh.log"]
        for line in yes:
            self.assertTrue(H.launcher(lambda cmd, **kw: R(line + "\n")), line)
        self.assertFalse(H.launcher(lambda cmd, **kw: R("\n".join(no) + "\n")))
        self.assertFalse(H.launcher(lambda cmd, **kw: R("")))

        def broken(cmd, **kw):
            raise OSError("no pgrep")
        self.assertIsNone(H.launcher(broken))


if __name__ == "__main__":
    unittest.main()
