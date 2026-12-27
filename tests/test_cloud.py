"""서버(리눅스)에서 돌리기 위한 갈림(cloud/README.md). 맥에서 도는 시험이다: 리눅스 쪽 길은 가짜 탐침 · 글 검사로만 본다."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from live import notify as N          # noqa: E402
from live import preflight as PF      # noqa: E402
from tests.test_preflight import Base, Fake   # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()


class Server(Fake):
    def mac(self): return False
    def power(self): raise AssertionError("서버에서는 전원을 묻지 않는다")
    def lid_closed(self): raise AssertionError("서버에서는 덮개를 묻지 않는다")
    def sched(self): raise AssertionError("서버에서는 깨우기 예약을 묻지 않는다")


class PreflightOnServer(Base):
    def go(self, **kw):
        ts = time.mktime(time.strptime("20261223", "%Y%m%d")) + 8 * 3600 + 20 * 60
        pf = PF.Preflight(self.root, Server(self.home, now=ts, **kw), day="20261223", now_s=8 * 3600 + 20 * 60, stage="early", net=True)
        return {r["name"]: r for r in pf.run()}

    def test_skips_power_lid_sleep(self):
        unit = os.path.join(self.t.name, "hero-shadow.timer")
        with mock.patch.object(PF, "SYSTEMD_TIMER", unit):
            rows = self.go()
        self.assertEqual(rows["전원 · 덮개 · 잠"]["st"], PF.SKIP)
        for name in ("전원", "덮개", "잠 막기", "깨우기 예약", "지킴이"):
            self.assertNotIn(name, rows)
        self.assertEqual(rows["자동 실행"]["st"], PF.WARN)                       # 등록 파일이 없다
        self.assertTrue(rows["자동 실행"].get("standing"))                       # 한 번 하면 되는 설정: 알림으로 울리지 않는다
        self.assertIn("setup_server.sh --install", rows["자동 실행"]["todo"])
        for name in ("시계", "디스크"):                                           # 나머지 점검은 그대로 돈다
            self.assertEqual(rows[name]["st"], PF.OK, rows[name])

    def test_process_list_asks_for_full_command_lines(self):
        """리눅스의 pgrep -fl은 이름만 낸다(명령줄 전체는 -fa) → 서버에서 그림자 매매가 '안 떠 있음'으로 읽혔다. 맥의 명령은 그대로다."""
        self.assertEqual(PF.pgrep_full("x", "darwin"), ["pgrep", "-fl", "x"])
        self.assertEqual(PF.pgrep_full("x", "linux"), ["pgrep", "-fa", "x"])
        self.assertEqual(PF.pgrep_full("x"), ["pgrep", "-fl" if sys.platform == "darwin" else "-fa", "x"])
        for name in ("preflight.py", "health.py"):
            self.assertNotRegex(read("live", name), r'"pgrep", "-f[la]",')                  # 플랫폼을 가리는 한 곳(pgrep_full)만 거친다
        line = "4242 /usr/bin/python3 -m live.shadow live"                                  # 리눅스 pgrep -fa의 한 줄도 같은 꼴로 읽힌다
        self.assertEqual(PF.shadow_pid(line), 4242)
        self.assertIsNone(PF.shadow_pid("4242 python3"))                                    # -fl이 내던 꼴(이름만)은 읽히지 않는다

    def test_timer_file_present(self):
        unit = os.path.join(self.t.name, "hero-shadow.timer")
        open(unit, "w").close()
        with mock.patch.object(PF, "SYSTEMD_TIMER", unit):
            rows = self.go()
        self.assertEqual(rows["자동 실행"]["st"], PF.OK)

    def test_mac_path_unchanged_when_probe_has_no_mac(self):
        ts = time.mktime(time.strptime("20261223", "%Y%m%d")) + 8 * 3600 + 20 * 60
        rows = {r["name"]: r for r in PF.Preflight(self.root, Fake(self.home, now=ts), day="20261223", now_s=8 * 3600 + 20 * 60, stage="early", net=True).run()}
        self.assertIn("전원", rows)
        self.assertNotIn("전원 · 덮개 · 잠", rows)


class Chrony(unittest.TestCase):
    def test_parse(self):
        self.assertAlmostEqual(PF.chrony_skew("Reference ID : A\nSystem time     : 0.000123456 seconds slow of NTP time\nLast offset : +0.1"), 0.000123456)
        self.assertAlmostEqual(PF.chrony_skew("System time     : 2.500000000 seconds fast of NTP time"), -2.5)
        self.assertIsNone(PF.chrony_skew("506 Cannot talk to daemon"))
        self.assertIsNone(PF.chrony_skew(""))

    def test_probe_uses_chrony_off_mac(self):
        class P(PF.Probe):
            def mac(self): return False
            def run(self, cmd, timeout=8, env=None):
                self.cmd = cmd
                return 0, "System time     : 0.250000000 seconds slow of NTP time\n"
        p = P()
        self.assertAlmostEqual(p.skew(), 0.25)
        self.assertEqual(p.cmd[0], "chronyc")


class NotifyOffMac(unittest.TestCase):
    def test_file_only(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(N.sys, "platform", "linux"):
            path = os.path.join(t, "notify.jsonl")
            r = N.send("crit", "그림자 매매", "서버에서", key="k", now=1000.0, path=path)
            self.assertEqual((r["sent"], r["failed"]), ([], []))                 # 맥 알림 센터를 부르지 않았고 실패로도 세지 않는다
            self.assertEqual(json.loads(open(path, encoding="utf-8").read().splitlines()[0])["msg"], "서버에서")

    def test_registered_sink_still_called(self):
        got, old = [], dict(N.SINKS)
        self.addCleanup(lambda: (N.SINKS.clear(), N.SINKS.update(old)))
        N.register("mac", lambda rec: got.append(rec["msg"]) or True)            # 사용자가 고른 통로를 끼운 경우는 어디서나 부른다
        with tempfile.TemporaryDirectory() as t, mock.patch.object(N.sys, "platform", "linux"):
            r = N.send("warn", "t", "m", key="k2", now=1000.0, path=os.path.join(t, "n.jsonl"))
        self.assertEqual((got, r["sent"]), (["m"], ["mac"]))


class Kit(unittest.TestCase):
    def test_launcher_guards_mac_only_tools(self):
        for i, line in enumerate(read("live", "run_shadow.sh").splitlines(), 1):
            code = line.split("#")[0]
            if re.search(r"\bcaffeinate -|\bpmset -g|\bdate -j\b", code) and "$(pmset" not in code:
                self.assertIn("darwin", code, "live/run_shadow.sh %d줄: 맥 전용 명령이 갈림 밖에 있다" % i)
        s = read("live", "run_shadow.sh")
        a = s.index('if [[ "$OSTYPE" == darwin* ]] && ! pmset -g batt')
        self.assertLess(s.index("$(pmset -g batt", a) - a, 400)                   # 알림 글 안의 pmset은 그 갈림 안에 있다

    def test_scripts_parse(self):
        for f in ("setup_server.sh", "daily_server.sh", "push_data.sh", "pull_results.sh", "mock.sh"):
            p = os.path.join(ROOT, "cloud", f)
            self.assertTrue(os.access(p, os.X_OK), f)
            self.assertEqual(subprocess.run(["bash", "-n", p], capture_output=True).returncode, 0, f)
        for f in ("mock_env.sh", "run_mock.sh"):
            self.assertEqual(subprocess.run(["bash", "-n", os.path.join(ROOT, "live", f)], capture_output=True).returncode, 0, f)

    def test_units_render(self):
        units = ("hero-shadow.service", "hero-shadow.timer", "hero-daily.service", "hero-daily.timer")
        setup = read("cloud", "setup_server.sh")
        for u in units:
            self.assertIn(u, setup)
            s = read("cloud", "systemd", u).replace("@USER@", "u").replace("@ROOT@", "/r").replace("@HOME@", "/h")
            self.assertNotRegex(s, r"@[A-Z]+@", u)
            if u.endswith(".timer"):
                self.assertRegex(s, r"OnCalendar=Mon\.\.Fri \*-\*-\* \d\d:\d\d:00 Asia/Seoul")
                self.assertIn("WantedBy=timers.target", s)
            else:
                self.assertIn("Environment=TZ=Asia/Seoul", s)
                self.assertIn("EnvironmentFile=-/h/.config/hero_buysell/kiwoom.env", s)   # 저장소 폴더 밖, 없어도 뜬다
                target = re.search(r"ExecStart=/bin/bash /r/(\S+)", s).group(1)
                self.assertTrue(os.path.exists(os.path.join(ROOT, target)), target)
        self.assertIn("08:35:00", read("cloud", "systemd", "hero-shadow.timer"))
        self.assertNotIn("Restart=", read("cloud", "systemd", "hero-shadow.service").split("#")[0])   # 다시 띄우기는 스크립트의 일

    def test_mock_units_never_see_the_real_key_file(self):
        code = lambda t: "\n".join(line.split("#")[0] for line in t.splitlines())
        svc = read("cloud", "systemd", "hero-mock.service").replace("@USER@", "u").replace("@ROOT@", "/r").replace("@HOME@", "/h")
        tmr = read("cloud", "systemd", "hero-mock.timer")
        self.assertNotRegex(svc, r"@[A-Z]+@")
        self.assertNotIn("EnvironmentFile", code(svc))                            # 키는 스크립트가 모의 전용 파일에서 모의용 이름만 꺼낸다
        self.assertNotRegex(code(svc), r"kiwoom\.env\b")                          # 실전 키 파일은 이 서비스가 읽지 않는다
        self.assertIn("ConditionPathExists=/h/.config/hero_buysell/kiwoom_demo.env", svc)   # 모의 전용 키 파일이 없으면 뜨지 않는다
        self.assertIn("ExecStart=/bin/bash /r/live/run_mock.sh", svc)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "live", "run_mock.sh")))
        self.assertNotIn("Restart=", code(svc))
        self.assertIn("Environment=TZ=Asia/Seoul", svc)
        self.assertRegex(tmr, r"OnCalendar=Mon\.\.Fri \*-\*-\* 08:40:00 Asia/Seoul")     # 그림자 매매(08:35) 뒤
        self.assertIn("WantedBy=timers.target", tmr)

    def test_board_unit_is_read_only_and_private(self):
        code = lambda t: "\n".join(line.split("#")[0] for line in t.splitlines())
        raw = read("cloud", "systemd", "hero-board.service")
        svc = raw.replace("@USER@", "u").replace("@ROOT@", "/r").replace("@HOME@", "/h").replace("@BIND@", "127.0.0.1")
        self.assertNotRegex(svc, r"@[A-Z]+@")
        self.assertIn("ExecStart=/usr/bin/python3 -m web.board.server --bind 127.0.0.1 --port 8787", svc)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "web", "board", "server.py")))
        self.assertNotIn("EnvironmentFile", code(svc))                            # 키 파일을 읽어 들이지 않는다
        self.assertNotIn("0.0.0.0", code(svc))
        for f in ("kiwoom.env", "kiwoom_demo.env"):                               # 키움 키 파일은 이 서비스에 아예 보이지 않는다
            self.assertIn("InaccessiblePaths=-/h/.config/hero_buysell/%s\n" % f, svc)
        self.assertIn("ReadOnlyPaths=/r\n", svc)                                  # 저장소 · 기록 폴더에 쓰지 못한다
        self.assertIn("NoNewPrivileges=yes", svc)
        self.assertIn("User=u\n", svc)
        self.assertNotRegex(code(svc), r"kwcli|kiwoomcli|uvx|live\.mock|live\.shadow")     # 키움 도구도 주문기도 부르지 않는다

    def test_board_is_a_separate_opt_in_and_refuses_public_addresses(self):
        setup = read("cloud", "setup_server.sh")
        self.assertEqual(re.search(r'(?m)^BOARD_UNITS="([^"]*)"', setup).group(1), "hero-board.service")
        self.assertNotIn("hero-board", re.search(r'(?m)^UNITS="([^"]*)"', setup).group(1))
        a = setup.index('if [ "${1:-}" = "--install" ]; then')
        block = setup[a:setup.index("\nelse", a)]
        self.assertNotIn("systemctl enable --now hero-board", block)              # --install은 상황판을 등록하지 않는다
        self.assertNotIn("BOARD_UNITS", block)
        a = setup.index('if [ "${1:-}" = "--install-board" ]; then')
        block = setup[a:setup.index("\nfi\n", a)]
        self.assertIn('BIND="${2:-127.0.0.1}"', block)                            # 주소를 안 주면 이 서버 안에서만
        self.assertLess(block.index("S.check_bind(sys.argv[1])"), block.index("sudo cp"))   # 공개로 열리는 주소는 등록 파일을 쓰기 전에 거절한다
        self.assertNotIn("kiwoom", block)
        a = setup.index('if [ "${1:-}" = "--remove" ]; then')
        self.assertIn("$BOARD_UNITS", setup[a:setup.index("\nfi\n", a)])          # 모두 지울 때는 상황판도 같이
        # 등록 스크립트가 쓰는 한 줄짜리 검사가 실제로 거절하고 받아 주는지(이 맥에서 그대로 돌려 본다)
        snippet = re.search(r"python3 -c '(import sys; from web\.board import server as S.*?)' \"\$BIND\"", setup, re.S).group(1)
        for addr, want in (("0.0.0.0", 1), ("::", 1), ("8.8.8.8", 1), ("127.0.0.1", 0), ("100.101.102.103", 0), ("10.0.0.7", 0)):
            r = subprocess.run([sys.executable, "-c", snippet, addr], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, want, (addr, r.stderr))

    def test_mock_timer_is_a_separate_opt_in(self):
        setup = read("cloud", "setup_server.sh")
        units = re.search(r'(?m)^UNITS="([^"]*)"', setup).group(1)
        self.assertNotIn("hero-mock", units)                                      # --install은 모의 주문기를 등록하지 않는다
        self.assertEqual(re.search(r'(?m)^MOCK_UNITS="([^"]*)"', setup).group(1), "hero-mock.service hero-mock.timer")
        a = setup.index('if [ "${1:-}" = "--install" ]; then')
        block = setup[a:setup.index("\nelse", a)]
        self.assertNotIn("MOCK_UNITS", block)
        self.assertNotIn("hero-mock.timer", block)
        a = setup.index('if [ "${1:-}" = "--install-mock" ]; then')
        block = setup[a:setup.index("\nfi\n", a)]
        self.assertIn("kiwoom_demo.env", block)                                   # 모의 전용 키 파일이 있고 남이 못 읽을 때만 등록한다
        self.assertIn('cut -c5-10)" = "------"', block)
        self.assertIn("enable --now hero-mock.timer", block)
        self.assertNotIn("hero-shadow.timer hero-daily.timer", block)
        self.assertLess(a, setup.index('echo "== 1. 도구"'))                       # 도구 설치로 넘어가지 않고 끝난다
        self.assertIn("exit 0", block)
        rm = setup[setup.index('if [ "${1:-}" = "--remove" ]; then'):setup.index('if [ "${1:-}" = "--remove-mock" ]; then')]
        self.assertIn("hero-mock.timer", rm)                                      # 모두 지울 때는 모의 주문기 것도 같이

    def hand(self, text=None, mode=0o600, args=("check",)):
        """cloud/mock.sh를 가짜 uvx로 돌린다 → (끝난 값, 가짜 uvx가 본 것 또는 None, 출력). 키움에 붙지 않는다."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        os.makedirs(os.path.join(t.name, ".local", "bin"))
        seen = os.path.join(t.name, "seen.json")
        fake = os.path.join(t.name, ".local", "bin", "uvx")
        with open(fake, "w") as f:
            f.write("#!/bin/bash\n/usr/bin/python3 -c 'import json, os, sys; json.dump({\"args\": sys.argv[1:], \"env\": dict(os.environ)}, open(sys.argv[1], \"w\"))' %s \"$@\"\n" % seen)
        os.chmod(fake, 0o755)
        key = os.path.join(t.name, "kiwoom_demo.env")
        if text is not None:
            with open(key, "w") as f:
                f.write(text)
            os.chmod(key, mode)
        env = {"HOME": t.name, "PATH": "/usr/bin:/bin", "MOCK_ENV_FILE": key, "APP_KEY": "real-9999", "APP_SECRET": "real-8888", "KIWOOM_PROFILE": "r", "KIWOOM_MODE": "real"}
        r = subprocess.run(["bash", os.path.join(ROOT, "cloud", "mock.sh")] + list(args), env=env, capture_output=True, text=True)
        return r.returncode, (json.load(open(seen)) if os.path.exists(seen) else None), r.stdout + r.stderr

    def test_hand_commands_run_with_demo_keys_only(self):
        rc, seen, out = self.hand("KIWOOM_MODE=demo\nAPP_KEY_MOCK=km-1111\nAPP_SECRET_MOCK=sm-2222\n", args=("probe", "--fill"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen["args"][1:], ["--from", "kwcli", "python", "-m", "live.mock", "probe", "--fill"])
        e = seen["env"]
        self.assertEqual((e["MOCK_KEYS"], e["KIWOOM_MODE"], e["APP_KEY_MOCK"], e["APP_SECRET_MOCK"]), ("env", "demo", "km-1111", "sm-2222"))
        for k in ("APP_KEY", "APP_SECRET", "KIWOOM_PROFILE"):
            self.assertNotIn(k, e)                                                # 실전 키 이름은 주문기의 프로세스에 넘어가지 않는다
        self.assertNotIn("km-1111", out)
        self.assertNotIn("sm-2222", out)                                          # 값은 화면에 찍히지 않는다

    def test_hand_commands_refuse_without_a_good_key_file(self):
        for text, mode in ((None, 0o600), ("KIWOOM_MODE=demo\nAPP_KEY_MOCK=km-1111\nAPP_SECRET_MOCK=sm-2222\n", 0o644),
                           ("KIWOOM_MODE=demo\nAPP_KEY_MOCK=km-1111\nAPP_SECRET_MOCK=sm-2222\nAPP_KEY=real-9999\n", 0o600)):
            rc, seen, out = self.hand(text, mode)
            self.assertEqual(rc, 3, out)
            self.assertIsNone(seen, out)                                          # 주문기를 띄우지 않는다
            self.assertNotIn("real-9999", out)

    def test_demo_key_template_has_no_values_and_no_real_names(self):
        ex = read("cloud", "kiwoom_demo.env.example")
        self.assertRegex(ex, r"(?m)^KIWOOM_MODE=demo$")
        for k in ("APP_KEY_MOCK", "APP_SECRET_MOCK"):
            self.assertRegex(ex, r"(?m)^%s=$" % k)                                # 틀에는 값이 없다
        self.assertNotRegex(ex, r"(?m)^\s*(APP_KEY|APP_SECRET)\s*=")              # 실전 키 이름의 줄이 없다
        self.assertNotRegex(read("cloud", "kiwoom.env.example"), r"(?m)^APP_KEY_MOCK=")   # 실전 키 파일의 틀에는 모의 키 줄이 없다(둘을 따로 둔다)

    def test_no_key_values_and_keys_not_synced(self):
        ex = read("cloud", "kiwoom.env.example")
        for k in ("APP_KEY", "APP_SECRET"):
            self.assertRegex(ex, r"(?m)^%s=$" % k)                                # 틀에는 값이 없다
        for f in ("push_data.sh", "pull_results.sh"):
            s = read("cloud", f)
            for pat in ("*_keys.txt", "*token*.json", ".env*"):
                self.assertIn("--exclude '%s'" % pat, s, f)
            self.assertIn("--update", s, f)                                       # 더 새 파일을 덮지 않는다

    def test_server_daily_waits_and_skips_holidays(self):
        s = read("cloud", "daily_server.sh")
        self.assertIn("live.preflight --holiday", s)
        self.assertIn("./daily.sh --no-web", s)
        proc = re.search(r"^PROC='(.*)'$", read("live", "run_shadow.sh"), re.M).group(1)
        self.assertIn(proc, s)                                                    # 그림자 매매를 찾는 꼴이 실행 스크립트와 같다


if __name__ == "__main__":
    unittest.main()
