"""장 전 점검(live/preflight.py): 맥의 상태를 가짜로 바꿔 사흘의 사고(12-21 ~ 23)와 고장 나는 길을 다시 만든다."""
import contextlib
import io
import json
import os
import re
import tempfile
import time
import unittest

from live import preflight as PF

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PM_IDLE = " sleep                1\n displaysleep         0\n"
PM_HELD = " sleep                1 (sleep prevented by powerd, caffeinate)\n"
AS_HELD = "Assertion status system-wide:\n   PreventUserIdleSystemSleep     1\n   PreventSystemSleep             1\n   PreventSystemSleepSecurityIndicator 0\n"
AS_IDLE = "Assertion status system-wide:\n   PreventUserIdleSystemSleep     1\n   PreventSystemSleep             0\n   PreventSystemSleepSecurityIndicator 0\n"
SCHED_REPEAT = "Repeating power events:\n  wakepoweron at 8:35AM weekdays only\nScheduled power events:\n"
SCHED_EARLY = "Repeating power events:\n  wakepoweron at 8:20AM weekdays only\nScheduled power events:\n"


class Fake:
    """Probe 대신 넣는 가짜. 기본값은 '아무 문제 없는 아침'."""

    def __init__(self, home, **kw):
        self.v = dict(ac=True, pct=90, lid=False, pm=PM_IDLE, sched=SCHED_REPEAT, route={"gw": "10.0.0.1", "if": "en0"}, mac="aa:bb:cc:dd:ee:01", dns=True, skew=0.1,
                      tz=32400, disk=500.0, pids=[], uv="/x/uv", uv_off=(True, [""]), now=0.0)
        self.v.update(kw)
        self._home = home

    def now(self): return self.v["now"]
    def power(self): return {"ac": self.v["ac"], "pct": self.v["pct"]}
    def lid_closed(self): return self.v["lid"]
    def pm(self): return self.v["pm"]
    def sched(self): return self.v["sched"]
    def assertions(self): return self.v.get("asserts", "")
    def route(self): return self.v["route"]
    def gw_mac(self, gw): return self.v["mac"]
    def resolves(self, host): return self.v["dns"]
    def skew(self): return self.v["skew"]
    def tz_offset(self): return self.v["tz"]
    def disk_free_gb(self, path): return self.v["disk"]
    def pids(self, pattern=None): return self.v["pids"]
    def born(self, pid): return self.v.get("born", {}).get(pid)
    def uv(self): return self.v["uv"]
    def uv_offline(self, uv, pins, cwd): return self.v["uv_off"]
    def home(self): return self._home


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root, self.home = os.path.join(self.t.name, "repo"), os.path.join(self.t.name, "home")
        self.sh = os.path.join(self.root, "collect", "data", "shadow")
        for d in ("collect/data/long", "collect/data/shadow", "sim", "live"):
            os.makedirs(os.path.join(self.root, d))
        os.makedirs(os.path.join(self.home, "Library", "LaunchAgents"))
        os.makedirs(os.path.join(self.home, ".local", "share", "uv", "tools", "kwcli"))
        self.w("sim/fastpup.py", 'NYSE_OFF = set("20260101 20261225 "\n               "20270101 20271224".split())\n')
        self.w("live/run_shadow.sh", "P=$(uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.fastpup --prepare)\n")
        self.w("collect/data/rethink.json", json.dumps({"params": {"B": {"2026": {"a": 0.58, "g": 0.5}, "2027": {"a": 0.55, "g": 0.6}}}}))
        self.bars("20261222")
        with open(os.path.join(self.home, "Library", "LaunchAgents", PF.LABEL + ".plist"), "w") as f:
            f.write("<string>%s</string>" % os.path.join(self.root, "live", "run_shadow.sh"))

    def w(self, rel, text):
        with open(os.path.join(self.root, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def bars(self, last):
        for c in ("233740", "122630"):
            self.w("collect/data/long/%s.csv" % c, "date,o,h,l,c,v\n20261221,1,2,1,2,9\n%s,1,2,1,2,9\n" % last)

    def go(self, stage="early", day="20261223", now_s=8 * 3600 + 20 * 60, net=True, **kw):
        ts = time.mktime(time.strptime(day, "%Y%m%d")) + now_s
        self.fake = Fake(self.home, now=ts, **kw)
        pf = PF.Preflight(self.root, self.fake, day=day, now_s=now_s, stage=stage, net=net)
        rows = pf.run()
        return {r["name"]: r for r in rows}, PF.summary(rows)[1], rows

    def st(self, rows, name):
        return rows[name]["st"]


class Calendar(unittest.TestCase):
    def test_trading_days_around_the_year_end(self):
        self.assertFalse(PF.is_trading("20261225"))                    # 성탄절
        self.assertFalse(PF.is_trading("20261226"))                    # 토
        self.assertEqual(PF.prev_trading("20261228"), "20261224")
        self.assertEqual(PF.next_trading("20261230"), "20270104")      # 12-31 휴장 · 신정 · 주말
        self.assertEqual(PF.prev_trading("20270104"), "20261230")

    def test_late_open_days_match_the_live_program(self):
        from live import shadow as SH
        for d in SH.LATE_DAYS:
            if d > "20261223":
                self.assertIn(d, PF.LATE_OPEN)
        self.assertEqual(SH.session_shift("20270104", "20261230"), (3600, 0))   # 새해 첫 거래일은 10시에 연다
        self.assertIn("20270104", PF.LATE_OPEN)

    def test_pins_match_the_live_path(self):
        for rel in ("live/run_shadow.sh", "live/shadow.py"):
            with open(os.path.join(REPO, rel), encoding="utf-8") as f:
                s = f.read()
            for pin in PF.PINS:
                self.assertIn(pin, s, "%s에 %s가 없음 — live/preflight.py의 PINS를 맞춘다" % (rel, pin))

    def test_quiet_limit(self):
        self.assertEqual(PF.quiet_limit(9 * 3600 + 30, "20261223"), 360)        # 9:00:30은 아직 장 전 한도
        self.assertEqual(PF.quiet_limit(10 * 3600, "20261223"), 45)
        self.assertEqual(PF.quiet_limit(9 * 3600 + 1800, "20270104"), 360)      # 10시에 여는 날의 9:30
        self.assertEqual(PF.quiet_limit(16 * 3600, "20261223"), 360)


class HolidayFlag(unittest.TestCase):
    """--holiday <날>: 실행 스크립트가 '프로그램이 장중에 스스로 끝난 날이 휴장일 표에 있는가'를 묻는다(점검은 하지 않는다)."""

    def ask(self, day):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = PF.main(["--holiday", day])
        return code, out.getvalue().strip()

    def test_table_day(self):
        self.assertEqual(self.ask("20261225"), (0, "성탄절"))
        self.assertEqual(self.ask("20270101"), (0, "신정"))

    def test_other_days(self):
        for day in ("20261224", "20261228"):                             # 장날
            self.assertEqual(self.ask(day), (1, ""), day)

    def test_guessed_lunar_holiday(self):
        self.assertEqual(self.ask("20270208"), (2, "설 연휴(추정)"))       # 어림한 날짜: 표가 아니므로 조용히 넘기지 않는다(약한 알림)


class Early(Base):
    def test_good_morning_is_all_ok(self):
        rows, code, raw = self.go()
        self.assertEqual(code, 0, PF.render(raw, "h"))
        self.assertEqual(self.st(rows, "전원"), PF.OK)
        self.assertIn("아직 띄우기 전", rows["프로그램"]["msg"])
        self.assertNotIn("판정 준비", rows)                                    # 뜬 뒤의 점검은 late에서만

    def test_dec21_battery_and_lid_closed(self):
        """12-21: 배터리 100% · 덮개 닫힘 → 09:27까지 잠들어 판정을 놓쳤다."""
        rows, code, _ = self.go(ac=False, pct=100, lid=True, sched="Scheduled power events:\n")
        self.assertEqual(code, 2)
        self.assertEqual((self.st(rows, "전원"), self.st(rows, "덮개"), self.st(rows, "깨우기 예약")), (PF.FAIL, PF.FAIL, PF.WARN))
        self.assertIn("충전기", rows["전원"]["todo"])
        self.assertIn("sudo pmset repeat wakeorpoweron MTWRF 08:35:30", rows["깨우기 예약"]["todo"])   # 지킴이가 없으면 08:35 직후
        self.assertTrue(rows["깨우기 예약"].get("standing"))                     # 한 번만 하면 되는 설정은 날마다 울리지 않는다
        self.assertFalse(rows["전원"].get("standing"))

    def test_lid_closed_on_charger_is_a_warning_only(self):
        rows, code, _ = self.go(lid=True)
        self.assertEqual((self.st(rows, "덮개"), code), (PF.WARN, 1))

    def test_lid_closed_with_disablesleep_is_ok(self):
        rows, _, _ = self.go(lid=True, ac=False, pm=PM_IDLE + " SleepDisabled        1\n")
        self.assertEqual((self.st(rows, "덮개"), self.st(rows, "잠 막기")), (PF.OK, PF.OK))

    def test_no_route_and_no_dns(self):
        rows, code, _ = self.go(route=None)
        self.assertEqual((self.st(rows, "망"), code), (PF.FAIL, 2))
        rows, code, _ = self.go(dns=False)
        self.assertEqual(self.st(rows, "망"), PF.FAIL)
        self.assertIn("이름을 찾지 못함", rows["망"]["msg"])

    def test_no_net_flag_skips_network_checks(self):
        rows, code, _ = self.go(net=False, dns=False, skew=99.0)
        self.assertEqual((self.st(rows, "망"), self.st(rows, "시계"), code), (PF.SKIP, PF.SKIP, 0))

    def test_clock(self):
        self.assertEqual(self.st(self.go(tz=-18000)[0], "시계"), PF.FAIL)       # 여행 중: 시간대가 서울이 아님
        self.assertEqual(self.st(self.go(skew=15.0)[0], "시계"), PF.FAIL)
        self.assertEqual(self.st(self.go(skew=-3.0)[0], "시계"), PF.WARN)
        self.assertEqual(self.st(self.go(skew=None)[0], "시계"), PF.SKIP)

    def test_disk(self):
        self.assertEqual(self.st(self.go(disk=0.5)[0], "디스크"), PF.FAIL)
        self.assertEqual(self.st(self.go(disk=3.0)[0], "디스크"), PF.WARN)

    def test_yesterday_daily_was_not_run(self):
        self.bars("20261221")
        rows, code, _ = self.go()
        self.assertEqual((self.st(rows, "어제 자료"), code), (PF.WARN, 1))
        self.assertIn("20261222", rows["어제 자료"]["msg"])

    def test_missing_year_threshold_fails(self):
        """해가 바뀐 첫날 rethink.json에 그해가 없으면 프로그램은 '기준이 없음 → 쉰다'가 된다."""
        self.w("collect/data/rethink.json", json.dumps({"params": {"B": {"2026": {"a": 0.58, "g": 0.5}}}}))
        self.bars("20261230")
        rows, code, _ = self.go(day="20270104")
        self.assertEqual((self.st(rows, "그해의 기준"), code), (PF.FAIL, 2))
        self.assertIn("10:00", rows["장 날"]["msg"])

    def test_us_holiday_table_runs_out(self):
        self.bars("20271130")
        self.assertEqual(self.st(self.go(day="20271201")[0], "미국 휴장일 표"), PF.WARN)
        self.bars("20261222")
        self.w("sim/fastpup.py", 'NYSE_OFF = set("20250101 20251225".split())\n')
        self.assertEqual(self.st(self.go()[0], "미국 휴장일 표"), PF.FAIL)       # 2026년에 표가 2025년에서 끝남 → 아침 준비가 날마다 실패

    def test_broken_book_fails(self):
        self.w("collect/data/shadow/book_live.json", "{broken")
        self.assertEqual(self.st(self.go()[0], "가상 장부"), PF.FAIL)
        self.w("collect/data/shadow/book_live.json", json.dumps({"day": "20261222", "acc": {"gen": {}, "pen": {}}}))
        self.assertEqual(self.st(self.go()[0], "가상 장부"), PF.OK)

    def test_off_and_stop_files(self):
        self.w("collect/data/shadow/OFF", "")
        self.w("collect/data/shadow/STOP", "")
        rows, code, raw = self.go()
        self.assertEqual(code, 1)
        self.assertEqual([(r["name"], r["st"]) for r in raw if "OFF" in r["name"] or "STOP" in r["name"]], [("OFF 파일", PF.WARN), ("STOP 파일", PF.WARN)])   # 이름이 달라야 뜬 뒤 점검의 알림에서 서로 묻히지 않는다(검토 7. tests/test_rev7.py)

    def test_yesterdays_process_is_found_before_launch(self):
        """배터리가 바닥나 잠든 맥이 다음 날 깨면 어제의 프로그램이 살아 있다 → 08:20 점검에서 잡는다."""
        rows, code, _ = self.go(pids=[4242], born={4242: "20261222"})
        self.assertEqual((self.st(rows, "프로그램"), code), (PF.FAIL, 2))
        self.assertIn("kill 4242", rows["프로그램"]["todo"])
        rows, code, _ = self.go(pids=[4242], born={4242: "20261223"})            # 오늘 08:00 뒤 로그인하며 뜬 것
        self.assertEqual(self.st(rows, "프로그램"), PF.OK)
        self.assertIn("오늘 뜬 것", rows["프로그램"]["msg"])

    def test_launch_agent_missing_or_other_repo(self):
        plist = os.path.join(self.home, "Library", "LaunchAgents", PF.LABEL + ".plist")
        with open(plist, "w") as f:
            f.write("<string>/somewhere/else/live/run_shadow.sh</string>")
        self.assertEqual(self.st(self.go()[0], "자동 실행"), PF.WARN)
        os.remove(plist)
        self.assertEqual(self.st(self.go()[0], "자동 실행"), PF.WARN)

    def test_keepalive_and_watch_agent_are_told(self):
        rows, _, _ = self.go()
        self.assertIn("다시 띄우는 설정은 없음", rows["자동 실행"]["msg"])          # 지금 등록된 것에는 KeepAlive가 없다
        self.assertEqual(self.st(rows, "지킴이"), PF.SKIP)
        la = os.path.join(self.home, "Library", "LaunchAgents")
        with open(os.path.join(la, PF.LABEL + ".plist"), "a") as f:
            f.write("<key>KeepAlive</key>")
        open(os.path.join(la, PF.WATCH + ".plist"), "w").close()
        rows, _, _ = self.go()
        self.assertNotIn("다시 띄우는 설정은 없음", rows["자동 실행"]["msg"])
        self.assertNotIn("지킴이", rows)

    def test_wake_before_the_launch_needs_something_to_hold_the_mac(self):
        """이 맥은 쉬면 1분 뒤 잠든다. 08:20에 깨워도 그때 뜨는 것이 없으면 08:35 전에 다시 잠든다 → 지킴이가 없으면 08:35 직후를 권한다."""
        rows, code, _ = self.go(sched=SCHED_EARLY)                                # 지킴이 없음 · 08:20에 깨움
        self.assertEqual((code, self.st(rows, "깨우기 예약")), (1, PF.WARN))
        self.assertIn("08:20", rows["깨우기 예약"]["msg"])
        self.assertIn("다시 잠든다", rows["깨우기 예약"]["msg"])
        self.assertIn("MTWRF 08:35:30", rows["깨우기 예약"]["todo"])
        self.assertTrue(rows["깨우기 예약"].get("standing"))
        with open(os.path.join(self.home, "Library", "LaunchAgents", PF.WATCH + ".plist"), "w") as f:
            f.write("<string>%s</string>" % os.path.join(self.root, "live", "watch.sh"))
        rows, _, _ = self.go(sched=SCHED_EARLY)                                   # 지킴이가 08:20에 떠서 붙잡는다
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.OK)
        rows, _, _ = self.go(sched="Scheduled power events:\n")                   # 지킴이가 있으면 08:20:30을 권한다
        self.assertIn("MTWRF 08:20:30", rows["깨우기 예약"]["todo"])
        rows, _, _ = self.go(sched=SCHED_EARLY.replace("8:20AM", "8:00AM"))       # 지킴이는 08:19부터 본다 → 08:00은 일러서 다시 잠든다
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.WARN)

    def test_wake_time_reading(self):
        self.assertEqual(PF.wake_minute("wakepoweron at 8:35AM weekdays only"), 8 * 60 + 35)
        self.assertEqual(PF.wake_minute("wake at 12:05AM every day"), 5)
        self.assertEqual(PF.wake_minute("wakepoweron at 1:10PM weekdays only"), 13 * 60 + 10)
        self.assertEqual(PF.wake_minute("wakepoweron at 08:35:30 weekdays only"), 8 * 60 + 35)
        self.assertIsNone(PF.wake_minute("wakepoweron weekdays only"))
        rows, _, _ = self.go()                                                    # 08:35(직후)면 됨
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.OK)
        rows, _, _ = self.go(sched=SCHED_REPEAT.replace("8:35AM", "9:10AM"))      # 너무 늦다
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.WARN)
        self.assertIn("늦다", rows["깨우기 예약"]["msg"])
        rows, _, _ = self.go(sched=SCHED_EARLY, pm=" sleep                0\n")   # 쉬어도 잠들지 않는 설정이면 일찍 깨워도 된다
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.OK)
        rows, _, _ = self.go(sched=SCHED_EARLY, pm=" sleep                30\n")  # 15분 안에는 잠들지 않는다
        self.assertEqual(self.st(rows, "깨우기 예약"), PF.OK)

    def test_packages_not_in_cache_and_tools_missing(self):
        rows, code, _ = self.go(uv_off=(False, ["error: Network connectivity is disabled"]))
        self.assertEqual((self.st(rows, "판정 패키지"), code), (PF.FAIL, 2))
        self.assertIn("uv run --with numpy==2.5.5 --with scikit-learn==1.10.0", rows["판정 패키지"]["todo"])
        self.assertEqual(self.st(self.go(uv=None)[0], "uv"), PF.FAIL)
        os.rmdir(os.path.join(self.home, ".local", "share", "uv", "tools", "kwcli"))
        self.assertEqual(self.st(self.go()[0], "키움 도구"), PF.FAIL)

    def test_weekend_and_holiday(self):
        rows, code, _ = self.go(day="20261226")
        self.assertEqual(self.st(rows, "장 날"), PF.SKIP)
        self.assertNotIn("프로그램", rows)
        rows, code, _ = self.go(day="20261225")
        self.assertEqual(self.st(rows, "장 날"), PF.WARN)
        self.assertIn("성탄절", rows["장 날"]["msg"])

    def test_calendar_table_end_is_told(self):
        self.bars("20271230")
        self.w("sim/fastpup.py", 'NYSE_OFF = set("20280101".split())\n')
        self.w("collect/data/rethink.json", json.dumps({"params": {"B": {"2028": {"a": 0.58, "g": 0.5}}}}))
        _, _, raw = self.go(day="20280103")
        self.assertTrue(any(r["name"] == "장 날" and r["st"] == PF.WARN and "표가" in r["msg"] for r in raw))


class Network(Base):
    def conn(self, kind, err=""):
        with open(os.path.join(self.sh, "shadow_20261223_live.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"seq": 1, "t": "08:57:28", "kind": "market_event", "type": kind, "values": {"try": 1, "error": err}}) + "\n")

    def test_known_network_is_learned_when_connected_and_compared_next_morning(self):
        rows, _, _ = self.go()
        self.assertEqual(self.st(rows, "키움에 등록된 망"), PF.SKIP)             # 아는 망이 아직 없다
        self.conn("connected")
        self.late_files()
        rows, _, _ = self.go(stage="late", now_s=8 * 3600 + 50 * 60, pids=[1], pm=PM_HELD)
        self.assertEqual(self.st(rows, "키움에 등록된 망"), PF.OK)
        with open(os.path.join(self.sh, "net_ok.json")) as f:
            saved = f.read()
        self.assertNotIn("aa:bb", saved)                                        # 공유기 주소를 그대로 남기지 않는다
        self.assertNotIn("10.0.0.1", saved)
        rows, _, _ = self.go(day="20261224")
        self.assertEqual(self.st(rows, "키움에 등록된 망"), PF.OK)
        self.bars("20261223")
        rows, code, _ = self.go(day="20261224", route={"gw": "192.168.0.1", "if": "en0"}, mac="11:22:33:44:55:66")   # 다른 와이파이
        self.assertEqual(self.st(rows, "키움에 등록된 망"), PF.WARN)
        self.assertIn("8050", rows["키움에 등록된 망"]["msg"])

    def late_files(self, run="== 08:35:01 1초 판정 준비 1번째\n준비 끝: 20261223\n", pkl=True, rec_age=5):
        self.w("collect/data/shadow/run_20261223.txt", run)
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        if pkl:
            p = os.path.join(self.sh, "fastpup_20261223.pkl")
            with open(p, "wb") as f:
                f.write(b"0" * 1_100_000)
            os.utime(p, (day0 + 8 * 3600 + 36 * 60, day0 + 8 * 3600 + 36 * 60))
        if rec_age is not None:
            p = os.path.join(self.sh, "live_record_20261223.jsonl")
            open(p, "w").close()
            self._rec_age = rec_age


class Late(Network):
    def late(self, now_s=8 * 3600 + 50 * 60, **kw):
        kw.setdefault("pids", [92619])
        kw.setdefault("pm", PM_HELD)
        ts = time.mktime(time.strptime("20261223", "%Y%m%d")) + now_s
        rec = os.path.join(self.sh, "live_record_20261223.jsonl")
        if os.path.exists(rec):
            os.utime(rec, (ts - self._rec_age, ts - self._rec_age))
        return self.go(stage="late", now_s=now_s, **kw)

    def test_all_up(self):
        self.conn("connected")
        self.late_files()
        rows, code, raw = self.late()
        self.assertEqual(code, 0, PF.render(raw, "h"))
        self.assertEqual([self.st(rows, k) for k in ("프로그램", "키움 접속", "판정 준비", "시세 받기", "잠 막기")], [PF.OK] * 5)

    def test_dec23_token_failed_and_prepare_missing(self):
        """12-23 08:57: 잠깐 깬 사이에 떠서 토큰 · 준비가 이름 찾기 실패로 헛돌았다."""
        self.late_files(run="!! 충전기가 꽂혀 있지 않음: 배터리가 닳거나 맥이 잠들면 기록이 끊긴다\n!! 접근 토큰을 새로 받지 못함: HTTPSConnectionPool(host='api.kiwoom.com'): NameResolutionError\n"
                            "== 08:46:18 1초 판정 준비 1번째\n  cause: dns error\n", pkl=False, rec_age=None)
        rows, code, _ = self.late(now_s=8 * 3600 + 57 * 60 + 30, ac=False, pct=23)
        self.assertEqual(code, 2)
        self.assertEqual((self.st(rows, "전원"), self.st(rows, "키움 접속"), self.st(rows, "판정 준비"), self.st(rows, "시세 받기")), (PF.FAIL, PF.WARN, PF.FAIL, PF.WARN))
        self.assertIn("9:02", rows["판정 준비"]["msg"])
        self.assertTrue(rows["키움 접속"].get("standing"))                       # 손쓸 것이 없는 줄은 울리지 않는다

    def test_ip_not_registered(self):
        self.late_files(run="!! 접근 토큰을 새로 받지 못함: [8050] IP가 등록되지 않았습니다\n")
        rows, code, _ = self.late()
        self.assertEqual(self.st(rows, "키움 접속"), PF.FAIL)
        self.assertIn("IP를 등록", rows["키움 접속"]["todo"])

    def test_not_running_and_running_twice(self):
        self.late_files()
        rows, code, _ = self.late(pids=[], pm=PM_IDLE)
        self.assertEqual((self.st(rows, "프로그램"), self.st(rows, "잠 막기"), code), (PF.FAIL, PF.FAIL, 2))
        self.assertEqual(self.st(self.late(pids=[1, 2])[0], "프로그램"), PF.WARN)

    def test_no_run_log_means_launchd_did_not_fire(self):
        rows, _, _ = self.late(pids=[])
        self.assertEqual(self.st(rows, "실행 기록"), PF.FAIL)

    def test_someone_elses_caffeinate_is_not_enough(self):
        """다른 프로그램이 '쉬는 잠'만 막고 있다(caffeinate -i): 덮개를 닫으면 잠든다 → 그림자 매매의 잠 막기가 죽었으면 안 됨."""
        self.late_files()
        rows, code, _ = self.late(pm=PM_HELD, asserts=AS_IDLE)
        self.assertEqual(self.st(rows, "잠 막기"), PF.FAIL)
        rows, code, _ = self.late(pm=PM_IDLE, asserts=AS_HELD)
        self.assertEqual(self.st(rows, "잠 막기"), PF.OK)

    def test_quiet_link_in_session(self):
        self.conn("connected")
        self.late_files(rec_age=50)
        self.assertEqual(self.st(self.late(now_s=10 * 3600)[0], "시세 받기"), PF.FAIL)     # 장중 45초 넘게 조용함
        self.late_files(rec_age=50)
        self.assertEqual(self.st(self.late(now_s=8 * 3600 + 50 * 60)[0], "시세 받기"), PF.OK)  # 장 전에는 6분까지 본다

    def test_old_prepare_file_is_refused(self):
        self.late_files()
        p = os.path.join(self.sh, "fastpup_20261223.pkl")
        day0 = time.mktime(time.strptime("20261223", "%Y%m%d"))
        os.utime(p, (day0 + 3 * 3600, day0 + 3 * 3600))                          # 새벽 3시에 만든 것(미국 장이 끝나기 전)
        self.assertEqual(self.st(self.late()[0], "판정 준비"), PF.FAIL)


class Eve(Base):
    def test_year_end_evening(self):
        """12-30 장 뒤: 다음 장 날은 01-04(10시), 오늘 일봉과 2027년 기준이 있어야 한다."""
        self.bars("20261230")
        rows, code, raw = self.go(stage="eve", day="20261230", now_s=16 * 3600)
        self.assertEqual(code, 0, PF.render(raw, "h"))
        self.assertIn("20270104", rows["장 날"]["msg"])
        self.assertIn("2027년 기준", rows["그해의 기준"]["msg"])
        self.assertNotIn("프로그램", rows)

    def test_daily_not_run_tonight(self):
        self.bars("20261222")
        rows, code, _ = self.go(stage="eve", day="20261223", now_s=16 * 3600)
        self.assertEqual(self.st(rows, "어제 자료"), PF.WARN)
        self.assertIn("20261223", rows["어제 자료"]["msg"])
        rows, code, _ = self.go(stage="eve", day="20261223", now_s=14 * 3600)    # 아직 장중: 오늘 줄은 없어도 된다
        self.assertEqual(self.st(rows, "어제 자료"), PF.OK)

    def test_battery_in_the_evening(self):
        self.bars("20261223")
        self.assertEqual(self.st(self.go(stage="eve", now_s=16 * 3600, ac=False, pct=80)[0], "전원"), PF.WARN)
        rows = self.go(stage="eve", now_s=16 * 3600, ac=False, pct=20)[0]
        self.assertEqual(self.st(rows, "전원"), PF.FAIL)
        self.assertTrue(rows["전원"].get("standing"))                            # 저녁의 전원 상태는 화면에만(내일 아침 08:20에 다시 본다)


class Notify(Base):
    """--notify: 오늘 손쓸 수 있는 것만 울린다."""

    def main(self, argv, day="20261223", now_s=8 * 3600 + 20 * 60, **kw):
        import contextlib
        import io
        from unittest import mock
        from live import notify as N
        sent = []
        ts = time.mktime(time.strptime(day, "%Y%m%d")) + now_s
        fake = Fake(self.home, now=ts, **kw)
        real = PF.Preflight

        def make(root, day=None, stage="early", net=True):
            return real(self.root, fake, day=day, now_s=now_s, stage=stage, net=net)
        with mock.patch.object(PF, "Preflight", make), mock.patch.object(N, "send", lambda *a, **k: sent.append((a, k))), contextlib.redirect_stdout(io.StringIO()) as out:
            code = PF.main(argv + ["--day", day])
        return code, sent, out.getvalue()

    def test_standing_setup_advice_alone_does_not_ring(self):
        code, sent, out = self.main(["--stage", "early", "--notify"], sched="Scheduled power events:\n")
        self.assertEqual((code, sent), (1, []))                                  # 깨우기 예약이 없다는 주의만 있다 → 화면에만
        self.assertIn("[주의] 깨우기 예약", out)

    def test_battery_rings_as_urgent_and_fail_comes_first(self):
        code, sent, _ = self.main(["--stage", "early", "--notify"], ac=False, pct=40, lid=True, dns=False, sched="")
        self.assertEqual(code, 2)
        (a, k), = sent
        self.assertEqual((a[0], k["key"], k["source"]), ("crit", "preflight-20261223-early", "preflight"))
        self.assertIn("안 됨 3", a[2])
        self.assertIn("전원 — 충전기를 꽂는다", a[2])
        self.assertNotIn("깨우기 예약", a[2])

    def test_warning_only_rings_as_warning(self):
        self.bars("20261221")
        code, sent, _ = self.main(["--stage", "early", "--notify"])
        self.assertEqual((code, sent[0][0][0]), (1, "warn"))
        self.assertIn("어제 자료", sent[0][0][2])

    def test_holiday_and_weekend_mornings_do_not_ring(self):
        for day in ("20261225", "20261226"):
            code, sent, _ = self.main(["--stage", "early", "--notify"], day=day, ac=False, pct=30)
            self.assertEqual(sent, [], day)

    def test_without_the_flag_nothing_is_sent(self):
        code, sent, _ = self.main(["--stage", "early"], ac=False, pct=30)
        self.assertEqual((code, sent), (2, []))

    def test_evening_rings_for_data_not_for_power(self):
        self.bars("20261222")                                                    # 오늘(12-23) 줄이 없다 = daily.sh를 아직 안 돌림
        code, sent, _ = self.main(["--stage", "eve", "--notify"], now_s=19 * 3600, ac=False, pct=30)
        (a, k), = sent
        self.assertEqual(a[0], "warn")                                           # 전원(안 됨)은 저녁에는 울리지 않으므로 주의로만
        self.assertIn("어제 자료", a[2])
        self.assertNotIn("전원", a[2])


class Parse(unittest.TestCase):
    def test_process_line(self):
        ok = ["92619 python -m live.shadow live", "7 /x/y/python3.13 -W ignore -m live.shadow live --test --until 091000", "8 Python -m live.shadow live"]
        no = ["92617 /opt/homebrew/bin/uv tool uvx --from kwcli python -m live.shadow live", "5 grep live.shadow live", "6 zsh -c tail -f x | grep 'python -m live.shadow live'",
              "9 python -m live.shadow reconcile --day 20261223", "10 python -m live.shadow lively"]
        self.assertTrue(all(PF.PROC_RE.match(x) for x in ok))
        self.assertFalse(any(PF.PROC_RE.match(x) for x in no))

    def test_probe_reads_pmset(self):
        class P(PF.Probe):
            def run(self, cmd, timeout=8, env=None):
                return 0, {"batt": "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t23%; discharging; 2:10 remaining present: true\n",
                           "ioreg": '  |   "AppleClamshellState" = Yes\n', "route": "   gateway: 10.0.0.1\n  interface: en0\n", "arp": "? (10.0.0.1) at AA:bb:cc:dd:ee:1 on en0 ifscope [ethernet]\n",
                           "sntp": "+0.012345 +/- 0.010000 time.apple.com 17.253.1.1\n"}[next(k for k in ("batt", "ioreg", "route", "arp", "sntp") if k in " ".join(cmd))]
        p = P()
        self.assertEqual(p.power(), {"ac": False, "pct": 23})
        self.assertIs(p.lid_closed(), True)
        self.assertEqual(p.route(), {"gw": "10.0.0.1", "if": "en0"})
        self.assertEqual(p.gw_mac("10.0.0.1"), "aa:bb:cc:dd:ee:1")
        self.assertAlmostEqual(p.skew(), 0.012345)

    def test_probe_reads_the_birth_day_of_a_process(self):
        class P(PF.Probe):
            def run(self, cmd, timeout=8, env=None):
                assert env.get("LC_ALL") == "C"                                  # 요일 · 달 이름이 영어로 나와야 읽는다
                return (0, "Tue Dec 22 08:35:20 2026    \n") if cmd[-1] == "7" else (1, "")
        self.assertEqual((P().born(7), P().born(8)), ("20261222", None))

    def test_render_and_stage(self):
        rows = [{"name": "전원", "st": PF.FAIL, "msg": "배터리", "todo": "충전기를 꽂는다"}, {"name": "덮개", "st": PF.OK, "msg": "열려 있음", "todo": ""}]
        text = PF.render(rows, "머리")
        self.assertIn("[안 됨] 전원: 배터리\n        → 할 일: 충전기를 꽂는다", text)
        self.assertIn("결과: 안 됨 1 · 주의 0 · 됨 1", text)
        self.assertEqual([PF.stage_for(s) for s in (8 * 3600 + 20 * 60, 8 * 3600 + 50 * 60, 16 * 3600)], ["early", "late", "eve"])


if __name__ == "__main__":
    unittest.main()
