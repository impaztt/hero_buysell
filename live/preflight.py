#!/usr/bin/env python3
"""장 전 점검(초안, 팀 8 ops). 읽기만 한다: 주문 없음 · 키움에 붙지 않음 · 파일을 고치지 않음(--notify일 때 알림 기록 한 줄, late 단계에서 망 지문 하나만 남긴다).

그림자 매매 사흘(12-21 ~ 23)의 사고는 모두 장이 열리기 전에 알 수 있던 것이었다(배터리 · 덮개 · 잠듦 · 망). 이 프로그램은 그것을 한 줄씩 '됨 / 주의 / 안 됨'과 사용자가 할 일로 낸다.

  python3 -m live.preflight                    지금 시각에 맞는 단계(08:35 전 early, 그 뒤 15:40까지 late, 그 밖에는 eve)
  python3 -m live.preflight --stage eve        전날 저녁(./daily.sh 끝): 내일 아침에 필요한 것
  python3 -m live.preflight --stage early      08:20쯤: 띄우기 전에
  python3 -m live.preflight --stage late       08:50쯤: 뜬 뒤에(프로그램이 살아 있는가, 시세를 받고 있는가, 판정 준비가 됐는가)
  python3 -m live.preflight --notify           주의 · 안 됨이 있으면 알림(live/notify.py: 파일 + 맥 알림)
  python3 -m live.preflight --no-net           망을 쓰는 검사(이름 찾기 · 시계 맞춤)를 건너뛴다
  python3 -m live.preflight --json             화면이 읽을 수 있게

끝나는 값: 0 모두 됨 · 1 주의가 있음 · 2 안 됨이 있음.
알림(--notify)은 오늘 손쓸 수 있는 것만 울린다: 한 번만 하면 되는 설정(깨우기 예약 등) · 휴장일 안내 · 전날 저녁의 전원 상태는 화면에만 적는다('standing'). 주말 · 휴장일 아침에는 울리지 않는다.
휴장일 표(KRX_OFF)는 알리는 데만 쓴다. 표가 틀려도 프로그램을 띄우는 것을 막지 않는다(그림자 매매는 10:30까지 체결이 없으면 스스로 끝낸다).
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
WORD = {OK: "됨", WARN: "주의", FAIL: "안 됨", SKIP: "건너뜀"}
PINS = ("numpy==2.5.5", "scikit-learn==1.10.0")            # live/run_shadow.sh · live/shadow.py와 같아야 한다(run_shadow.sh에서 읽고, 못 읽으면 이 값)
LABEL = "com.hero-buysell.shadow"
WATCH = "com.hero-buysell.watch"
PROC = "live.shadow live"
PROC_RE = re.compile(r"^(\d+) (?:\S*/)?[Pp]ython[\d.]* (?:\S+ )*?-m live\.shadow live(?: |$)")      # pgrep -fl 의 한 줄: "<pid> python -m live.shadow live …"
TEST_RE = re.compile(r" --test(?: |$)")                     # 시험 실행(SHADOW_UNTIL=… ./live/run_shadow.sh)의 명령줄. 그날의 진짜 실행으로 세지 않는다(검토 4 b1)
LAUNCH_RE = re.compile(r"^\d+ (?:\S*/)?(?:ba)?sh (?:\S*/)?run_shadow\.sh(?: |$)")   # pgrep -fl 의 한 줄: "<pid> /bin/bash …/live/run_shadow.sh"


def pgrep_full(pattern, platform=None):
    """명령줄 전체를 'pid 명령줄' 한 줄씩 내는 pgrep 명령. 맥은 -fl, 리눅스(procps)는 -fl이 이름만 내므로 -fa(검토: 서버에서 '안 떠 있음'으로 읽히던 것)."""
    return ["pgrep", "-fl" if (platform or sys.platform) == "darwin" else "-fa", pattern]


def shadow_pid(line):
    """pgrep -fl 의 한 줄이 그림자 매매의 진짜 실행이면 그 pid, 아니면 None(uv 껍데기 · 편집기 · grep · 시험 실행)."""
    m = PROC_RE.match(line)
    return int(m.group(1)) if m and not TEST_RE.search(line) else None
HOSTS = ("api.kiwoom.com", "api.stock.naver.com")           # 이름 찾기(DNS)만 한다. 붙지 않는다

# 평일 가운데 장이 쉬는 날. 알림을 재우는 데 쓰므로 확실한 날만 적는다: 2026년 남은 날(성탄절, 연말 휴장은 handoff §4-58)과 2027년의 날짜가 정해진 공휴일 · 그 대체공휴일.
KRX_OFF = {
    "20261225": "성탄절", "20261231": "연말 휴장",
    "20270101": "신정", "20270301": "삼일절", "20270505": "어린이날", "20270816": "광복절 대체공휴일", "20271004": "개천절 대체공휴일", "20271011": "한글날 대체공휴일",
    "20271227": "성탄절 대체공휴일", "20271231": "연말 휴장",
}
# 음력으로 정해지는 날은 달력 셈으로 적은 추정이다(2027년 설은 2월 7일 일요일로 봤다). 화면에 '휴장일일 수 있음'으로만 보이고 알림을 재우지 않는다:
# 장이 열리는 날을 휴장일로 잘못 적으면 프로그램이 죽어도 울리지 않기 때문이다. KRX 공지로 확인한 뒤 위의 표로 옮긴다.
KRX_OFF_GUESS = {"20270208": "설 연휴(추정)", "20270209": "설 대체공휴일(추정)", "20270513": "부처님오신날(추정)",
                 "20270914": "추석 연휴(추정)", "20270915": "추석(추정)", "20270916": "추석 연휴(추정)"}
KRX_OFF_UNTIL = "20271231"                                  # 표가 덮는 마지막 날. 넘으면 '표가 끝남'을 알린다
LATE_OPEN = {"20270104": "새해 첫 거래일 10:00에 연다", "20271118": "수능일(예정) 10:00 ~ 16:30", "20280103": "새해 첫 거래일 10:00에 연다"}   # live/shadow.py의 LATE_DAYS · session_shift와 같아야 한다(시험이 두 쪽으로 맞대 본다).
# 해가 바뀐 첫 거래일은 session_shift가 스스로 10:00으로 본다 → 해마다 여기와 live/run_shadow.sh의 표에 더한다(빠뜨리면 실행 스크립트 · 생존 확인만 09:00으로 안다. 검토 7)
LATE_CLOSE = {"20271118": 3600}                             # 닫는 시각도 밀리는 날(초): 수능일. live/shadow.py의 LATE_DAYS와 같아야 한다(시험이 맞대 본다)


def hours(day):
    """그날 정규장이 (여는 시각, 닫는 시각) 초. 표에 없는 날은 09:00 ~ 15:30."""
    return 9 * 3600 + (3600 if day in LATE_OPEN else 0), 15 * 3600 + 1800 + LATE_CLOSE.get(day, 0)


# ---------------------------------------------------------------- 날짜
def _d(day):
    return datetime.date(int(day[:4]), int(day[4:6]), int(day[6:]))


def is_trading(day):
    return _d(day).weekday() < 5 and day not in KRX_OFF


def prev_trading(day):
    d = _d(day)
    while True:
        d -= datetime.timedelta(days=1)
        s = d.strftime("%Y%m%d")
        if is_trading(s):
            return s


def next_trading(day):
    d = _d(day)
    while True:
        d += datetime.timedelta(days=1)
        s = d.strftime("%Y%m%d")
        if is_trading(s):
            return s


def wake_minute(line):
    """pmset -g sched 의 되풀이 줄('wakepoweron at 8:35AM weekdays only')에서 깨우는 때를 자정부터의 분으로. 못 읽으면 None."""
    t = re.search(r"\bat\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp][Mm])?", line)
    if not t:
        return None
    h, ap = int(t.group(1)), (t.group(3) or "").lower()
    if ap:
        h = h % 12 + (12 if ap == "pm" else 0)
    return h * 60 + int(t.group(2)) if h < 24 else None


def hm(sec):
    return "%02d:%02d" % (sec // 3600, sec // 60 % 60)


SYSTEMD_TIMER = "/etc/systemd/system/hero-shadow.timer"          # 리눅스 서버의 자동 실행 등록 파일(cloud/setup_server.sh --install)


def chrony_skew(out):
    """chronyc tracking 의 'System time : 0.000012 seconds slow of NTP time' → 어긋난 초(+면 표준이 앞섬). 못 읽으면 None."""
    m = re.search(r"System time\s*:\s*([0-9.]+) seconds (slow|fast) of NTP time", out or "")
    return None if not m else float(m.group(1)) * (1 if m.group(2) == "slow" else -1)


# ---------------------------------------------------------------- 맥의 상태를 읽는 쪽(시험에서는 가짜로 바꾼다)
class Probe:
    def run(self, cmd, timeout=8, env=None):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except (OSError, subprocess.TimeoutExpired) as e:
            return 255, type(e).__name__

    def now(self):
        return time.time()

    def power(self):
        """{"ac": 충전기인가, "pct": 배터리 %}. 모르면 None."""
        rc, out = self.run(["pmset", "-g", "batt"])
        m = re.search(r"(\d+)%", out)
        return {"ac": ("AC Power" in out) if rc == 0 else None, "pct": int(m.group(1)) if m else None}

    def lid_closed(self):
        rc, out = self.run(["ioreg", "-r", "-k", "AppleClamshellState", "-d", "4"])
        m = re.search(r'"AppleClamshellState"\s*=\s*(Yes|No)', out)
        return (m.group(1) == "Yes") if m else None

    def pm(self):
        return self.run(["pmset", "-g"])[1]

    def sched(self):
        return self.run(["pmset", "-g", "sched"])[1]

    def assertions(self):
        return self.run(["pmset", "-g", "assertions"])[1]

    def route(self):
        """기본 길: {"gw": 공유기 주소, "if": 장치}. 없으면 None(망이 끊김)."""
        rc, out = self.run(["route", "-n", "get", "default"], timeout=5)
        g, i = re.search(r"gateway:\s*(\S+)", out), re.search(r"interface:\s*(\S+)", out)
        return {"gw": g.group(1), "if": i.group(1) if i else "?"} if rc == 0 and g else None

    def gw_mac(self, gw):
        out = self.run(["arp", "-n", gw], timeout=5)[1]
        m = re.search(r"at\s+([0-9a-fA-F:]{11,17})", out)
        return m.group(1).lower() if m else None

    def resolves(self, host):
        try:
            socket.setdefaulttimeout(4)
            socket.getaddrinfo(host, 443)
            return True
        except OSError:
            return False
        finally:
            socket.setdefaulttimeout(None)

    def skew(self):
        """맥의 시계가 표준 시각과 어긋난 초(+면 표준이 앞섬). 못 재면 None. 망을 쓴다(시각 서버에 시각만 묻는다)."""
        if not self.mac():                                      # 리눅스 서버: chrony가 재 둔 값을 읽는다(망을 쓰지 않는다)
            rc, out = self.run(["chronyc", "tracking"], timeout=6)
            return chrony_skew(out) if rc == 0 else None
        rc, out = self.run(["sntp", "-t", "3", "time.apple.com"], timeout=6)
        m = re.search(r"^([+-]\d+\.\d+)\s", out, re.M)
        return float(m.group(1)) if rc == 0 and m else None

    def tz_offset(self):
        return time.localtime().tm_gmtoff

    def mac(self):
        """맥에서 도는가. 리눅스 서버(cloud/README.md)에서는 전원 · 덮개 · 잠 · 깨우기 예약 · launchd를 보지 않는다."""
        return sys.platform == "darwin"

    def disk_free_gb(self, path):
        return shutil.disk_usage(path).free / 1e9

    def pids(self, pattern=None):
        """그림자 매매의 파이썬 프로세스들. uv 껍데기와, 같은 글자가 명령줄에 든 다른 프로세스(편집기 · grep · 다른 셸)는 세지 않는다. 못 읽으면 None."""
        rc, out = self.run(pgrep_full(PROC), timeout=5)
        if rc not in (0, 1):
            return None
        return [p for p in (shadow_pid(x) for x in out.splitlines()) if p is not None and p != os.getpid()]

    def launching(self):
        """띄우는 스크립트(live/run_shadow.sh)가 떠 있는가. 못 읽으면 None."""
        rc, out = self.run(pgrep_full("run_shadow.sh"), timeout=5)
        return None if rc not in (0, 1) else any(LAUNCH_RE.match(x) and not TEST_RE.search(x) for x in out.splitlines())   # 시험을 띄운 스크립트(… run_shadow.sh --test)는 세지 않는다(검토 5 c1)

    def born(self, pid):
        """그 프로세스가 뜬 날(YYYYMMDD). 모르면 None."""
        rc, out = self.run(["ps", "-o", "lstart=", "-p", str(pid)], timeout=5, env=dict(os.environ, LC_ALL="C"))
        try:
            return time.strftime("%Y%m%d", time.strptime(out.strip(), "%a %b %d %H:%M:%S %Y")) if rc == 0 and out.strip() else None
        except ValueError:
            return None

    def uv(self):
        return shutil.which("uv") or ("/opt/homebrew/bin/uv" if os.path.exists("/opt/homebrew/bin/uv") else None)

    def uv_offline(self, uv, pins, cwd):
        """패키지를 망 없이 쓸 수 있는가(캐시에 있는가). 약 1초."""
        cmd = [uv, "run", "--quiet"] + sum((["--with", p] for p in pins), []) + ["python", "-c", "import numpy, sklearn"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=90, cwd=cwd, env=dict(os.environ, UV_OFFLINE="1"))
            return r.returncode == 0, (r.stderr or "").strip().splitlines()[-1:] or [""]
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, [type(e).__name__]

    def home(self):
        return os.path.expanduser("~")


# ---------------------------------------------------------------- 점검
class Preflight:
    def __init__(self, root=ROOT, probe=None, day=None, now_s=None, stage="early", net=True):
        self.root, self.p, self.stage, self.net = root, probe or Probe(), stage, net
        t = time.localtime(self.p.now())
        self.day = day or time.strftime("%Y%m%d", t)                                # 오늘
        self.now_s = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec if now_s is None else now_s
        self.target = next_trading(self.day) if stage == "eve" else self.day        # 점검하는 장 날(eve는 다음 장 날)
        self.shadow = os.path.join(root, "collect", "data", "shadow")
        self.rows = []

    def add(self, name, st, msg, todo="", standing=False):
        """standing: 화면에는 적되 알림으로 울리지는 않는 줄(한 번만 하면 되는 설정, 안내, 전날 저녁의 전원 · 망)."""
        self.rows.append(dict({"name": name, "st": st, "msg": msg, "todo": todo}, **({"standing": True} if standing and st in (WARN, FAIL) else {})))

    def _launching(self):
        """띄우는 스크립트가 떠 있고, 실행 기록의 마지막 시각 줄(== · !!)이 5분 안인가. 스크립트는 뜨자마자 '띄움' 줄을 찍는다(live/run_shadow.sh).
        5분이 넘었으면 띄우는 중이 아니라 걸린 것이다(live/health.py의 '띄우는 중'과 같은 선)."""
        up = getattr(self.p, "launching", lambda: None)()
        if not up:
            return False
        run = self._read("collect", "data", "shadow", "run_%s.txt" % self.day) or ""
        at = [m.group(1) for m in (re.match(r"^(?:==|!!) (\d\d:\d\d:\d\d) ", x) for x in run.splitlines()[-12:]) if m]
        if not at:
            return True
        last = int(at[-1][:2]) * 3600 + int(at[-1][3:5]) * 60 + int(at[-1][6:])
        return 0 <= self.now_s - last <= 300

    def _read(self, *parts):
        try:
            with open(os.path.join(self.root, *parts), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return None

    # ---- 하나씩
    def c_day(self):
        d, t = self.day, self.target
        if t > KRX_OFF_UNTIL:
            self.add("장 날", WARN, "휴장일 표가 %s에서 끝남(%s은 표 밖)" % (KRX_OFF_UNTIL, t), "live/preflight.py의 KRX_OFF에 다음 해의 휴장일을 더한다")
        guess = lambda x: " · 휴장일일 수 있음: %s(KRX 공지로 확인)" % KRX_OFF_GUESS[x] if x in KRX_OFF_GUESS else ""   # noqa: E731  추정한 날은 적기만 한다(알림을 재우지 않는다)
        if self.stage == "eve":
            self.add("장 날", OK, "다음 장 날은 %s%s%s" % (t, " — " + LATE_OPEN[t] if t in LATE_OPEN else "", guess(t)))
            return True
        if _d(d).weekday() >= 5:
            self.add("장 날", SKIP, "오늘(%s)은 주말 — 띄우지 않는 날" % d)
            return False
        if d in KRX_OFF:
            self.add("장 날", WARN, "오늘(%s)은 휴장일로 적혀 있음: %s. 프로그램은 뜨지만 10:30까지 체결이 없으면 스스로 끝낸다" % (d, KRX_OFF[d]),
                     "장이 열리는 날인데 이렇게 나오면 live/preflight.py의 KRX_OFF를 고친다(띄우는 것은 막지 않는다)", standing=True)
            return False
        self.add("장 날", OK, "오늘(%s)은 장 날%s%s" % (d, " — " + LATE_OPEN[d] if d in LATE_OPEN else " 09:00 ~ 15:30", guess(d)))
        return True

    def c_power(self):
        w = self.p.power()
        ac, pct = w.get("ac"), w.get("pct")
        if ac is None:
            self.add("전원", WARN, "전원 상태를 읽지 못함", "pmset -g batt 로 직접 본다", standing=True)
        elif ac:
            self.add("전원", OK, "충전기 연결%s" % ("" if pct is None else " · 배터리 %d%%" % pct))
        else:
            eve = self.stage == "eve"
            self.add("전원", WARN if eve and (pct or 0) >= 50 else FAIL, "배터리로 도는 중%s" % ("" if pct is None else "(%d%%)" % pct),
                     "충전기를 꽂는다%s. 배터리로는 덮개를 닫는 순간 잠들고(12-21 · 12-23), 바닥나면 최대 절전에 들어간다(12-22 새벽)" % (" — 다음 장 날 15:40까지 꽂아 둔다" if eve else ""), standing=eve)
        return ac

    def c_lid(self, ac):
        lid = self.p.lid_closed()
        if lid is None:
            self.add("덮개", SKIP, "덮개 상태를 읽지 못함(바깥 화면만 쓰는 맥이면 정상)")
        elif not lid:
            self.add("덮개", OK, "열려 있음")
        elif re.search(r"SleepDisabled\s+1", self.p.pm()):
            self.add("덮개", OK, "닫혀 있지만 잠 막기(disablesleep)가 켜져 있음")
        elif ac:
            self.add("덮개", WARN, "닫혀 있음(충전기는 연결). 프로그램이 뜬 뒤라면 계속 받는다(12-23 11:43 ~ 13:48 확인). 뜨기 전이면 잠들어 늦게 뜬다",
                     "08:30 ~ 09:05에는 덮개를 열어 둔다", standing=self.stage == "eve")
        else:
            self.add("덮개", FAIL, "닫혀 있고 배터리로 도는 중 → 곧 잠든다", "덮개를 열고 충전기를 꽂는다", standing=self.stage == "eve")

    def c_sleep(self):
        pm, sch = self.p.pm(), self.p.sched()
        m = re.search(r"^\s*sleep\s+(\d+)(.*)$", pm, re.M)
        a = self.p.assertions()
        # 덮개를 닫아도 버티게 하는 것은 PreventSystemSleep 하나다(run_shadow.sh의 caffeinate -s. 충전기가 있을 때만 듣는다). 다른 프로그램이 건 '쉬는 잠 막기'와 가려 본다
        held = bool(re.search(r"^\s*PreventSystemSleep\s+1\s*$", a, re.M)) if "PreventSystemSleep" in a else "caffeinate" in (m.group(2) if m else "")
        dis = bool(re.search(r"SleepDisabled\s+1", pm))
        if dis:
            self.add("잠 막기", OK, "잠 막기(disablesleep)가 켜져 있음 — 덮개를 닫아도 잠들지 않는다(가방에 넣지 말 것)")
        elif held:
            self.add("잠 막기", OK, "잠을 막는 중(PreventSystemSleep) — 충전기가 있을 때만 덮개를 닫아도 버틴다")
        elif self.stage == "late":
            self.add("잠 막기", FAIL, "잠을 막는 것이 없음 — 그림자 매매가 떠 있지 않거나 caffeinate가 죽음", "./live/run_shadow.sh 를 다시 띄운다")
        else:
            self.add("잠 막기", OK, "아직 띄우기 전(08:35에 run_shadow.sh가 caffeinate를 건다)%s" % ("" if not m else " · 쉬면 %s분 뒤 잠드는 설정" % m.group(1)))
        blk = re.search(r"Repeating power events:\s*\n((?:[ \t]+\S.*\n?)+)", sch)
        rep = [x.strip() for x in (blk.group(1).splitlines() if blk else []) if "wake" in x.lower()]
        # 언제 깨워야 하는가. 깬 맥을 붙잡는 것은 그때 뜨는 프로그램의 caffeinate뿐이다(이 맥은 쉬면 1분 뒤 다시 잠드는 설정).
        #   지킴이가 없으면 08:35 '직후'(08:35:30): launchd는 자는 동안 지나간 예약을 깨는 순간에 띄운다 → run_shadow.sh가 바로 떠서 잠을 막는다.
        #   지킴이가 있으면 08:20:30: 지킴이(08:20 예약)가 바로 떠서 08:37쯤까지 잠을 막는다. 그보다 이르면 붙잡을 것이 없어 다시 잠든다.
        watched = os.path.exists(os.path.join(self.p.home(), "Library", "LaunchAgents", WATCH + ".plist"))
        hold, want = (8 * 60 + 19, "08:20:30") if watched else (8 * 60 + 35, "08:35:30")
        cmd = "한 번만(관리자 암호): sudo pmset repeat wakeorpoweron MTWRF %s  · 확인: pmset -g sched" % want
        if not rep:
            self.add("깨우기 예약", WARN, "되풀이 깨우기 예약이 없음 — 08:35에 잠들어 있으면 깰 때까지 뜨지 않는다(12-21 09:27, 12-23 08:57, 12-24 09:09)", cmd, standing=True)
            return
        at = wake_minute(rep[0])
        idle = int(m.group(1)) if m else 0                              # 쉬면 몇 분 뒤 잠드는가(0 = 잠들지 않음)
        if at is not None and at > 8 * 60 + 50:
            self.add("깨우기 예약", WARN, "깨우기 예약이 %02d:%02d — 09:00 준비에 늦다(토큰 · 판정 준비에 1 ~ 2분, 망이 느리면 더)" % divmod(at, 60), cmd, standing=True)
        elif at is not None and at < hold and idle and hold - at >= idle and not dis:
            self.add("깨우기 예약", WARN, "깨우기 예약이 %02d:%02d인데 쉬면 %d분 뒤 다시 잠드는 설정이고 그때 잠을 막는 것이 없음(%s) — 08:35 전에 다시 잠든다"
                     % (at // 60, at % 60, idle, "지킴이가 08:19부터 본다" if watched else "지킴이가 등록돼 있지 않다"),
                     cmd + ("" if watched else "  · 또는 지킴이를 등록(사용자가 직접: ./live/install_shadow.sh --watch)하고 08:20:30"), standing=True)
        else:
            self.add("깨우기 예약", OK, "되풀이 깨우기 예약이 있음: %s" % rep[0][:60])

    def c_net(self):
        r = self.p.route()
        if not r:
            self.add("망", FAIL, "기본 길이 없음 — 와이파이 · 랜이 끊겨 있다", "와이파이를 켠다. 08:35에 망이 없으면 토큰 · 판정 준비가 실패한다(12-23 08:46)", standing=self.stage == "eve")
            return
        fp = hashlib.sha256(("%s|%s" % (r["gw"], self.p.gw_mac(r["gw"]) or "")).encode()).hexdigest()[:12]      # 공유기 주소를 그대로 남기지 않고 지문만
        known = self._known_nets()
        if not self.net:
            self.add("망", SKIP, "기본 길은 있음(%s). 이름 찾기는 건너뜀(--no-net)" % r["if"])
        else:
            bad = [h for h in HOSTS if not self.p.resolves(h)]
            if bad:
                self.add("망", FAIL, "이름을 찾지 못함: %s — 망은 붙었는데 인터넷이 안 된다" % " · ".join(bad), "와이파이를 껐다 켠다. 막힌 망(로그인 화면이 뜨는 망)인지 본다", standing=self.stage == "eve")
            else:
                self.add("망", OK, "기본 길 %s · 이름 찾기 됨" % r["if"])
        if self.stage == "late" and self._last_conn() == "connected":
            self._learn_net(fp, known)                                               # 지금 망으로 키움에 붙었다 → 아는 망으로 적어 둔다
            self.add("키움에 등록된 망", OK, "지금 망으로 키움 실시간에 붙어 있음")
        elif not known:
            self.add("키움에 등록된 망", SKIP, "아는 망이 아직 없음(그림자 매매가 한 번 붙은 뒤부터 견준다)")
        elif fp in known:
            self.add("키움에 등록된 망", OK, "지난번에 키움에 붙었던 망과 같음(공유기 기준. 통신사가 주소를 바꾼 것까지는 모른다)")
        else:
            self.add("키움에 등록된 망", WARN, "지난번에 키움에 붙었던 망과 다름 → IP 미등록(8050)으로 거절될 수 있다",
                     "키움 사이트(openapi.kiwoom.com)에서 지금 망의 IP를 등록했는지 본다. 08:35 뒤 run_%s.txt 에 '8050'이 있으면 등록이 안 된 것이다" % self.day, standing=self.stage == "eve")

    def _known_nets(self):
        try:
            return list(json.loads(self._read("collect", "data", "shadow", "net_ok.json") or "[]"))[-8:]
        except ValueError:
            return []

    def _learn_net(self, fp, known):
        if fp in known:
            return
        try:
            os.makedirs(self.shadow, exist_ok=True)
            with open(os.path.join(self.shadow, "net_ok.json"), "w", encoding="utf-8") as f:
                json.dump((known + [fp])[-8:], f)
        except OSError:
            pass

    def c_clock(self):
        off = self.p.tz_offset()
        if off != 9 * 3600:
            self.add("시계", FAIL, "시간대가 서울이 아님(UTC%+.1f시간) — 띄우는 시각과 모든 장중 시각 판단이 어긋난다" % (off / 3600), "시스템 설정 → 일반 → 날짜와 시간 → 시간대를 서울로")
            return
        if not self.net:
            self.add("시계", SKIP, "시간대는 서울. 시각 맞춤은 건너뜀(--no-net)")
            return
        s = self.p.skew()
        if s is None:
            self.add("시계", SKIP, "시간대는 서울. 시각 서버에 묻지 못해 어긋남은 못 잼")
        elif abs(s) > 10:
            self.add("시계", FAIL, "맥의 시계가 %.1f초 어긋남 — 시계로 정하는 일(9:01 값, 15:19 밤 판정, 15:20 매도)이 어긋난다" % s, "시스템 설정 → 날짜와 시간 → '자동으로 설정'을 켠다")
        elif abs(s) > 2:
            self.add("시계", WARN, "맥의 시계가 %.1f초 어긋남" % s, "시스템 설정 → 날짜와 시간 → '자동으로 설정'을 켠다")
        else:
            self.add("시계", OK, "시간대 서울 · 어긋남 %.2f초" % s)

    def c_disk(self):
        g = self.p.disk_free_gb(self.root)
        if g < 1:
            self.add("디스크", FAIL, "남은 곳 %.1fGB — 하루 기록(약 0.13GB)이 끊길 수 있다" % g, "collect/data/shadow/의 옛 live_record_*.jsonl 을 다른 곳으로 옮긴다")
        elif g < 5:
            self.add("디스크", WARN, "남은 곳 %.1fGB" % g, "옛 원본 기록(live_record_*.jsonl, 하루 0.05 ~ 0.12GB)을 정리한다")
        else:
            self.add("디스크", OK, "남은 곳 %.0fGB" % g)

    def _last_date(self, *parts):
        s = self._read(*parts)
        if not s:
            return None
        ds = re.findall(r"^(\d{8}),", s[-4000:], re.M)
        return ds[-1] if ds else None

    def c_data(self):
        """어제(직전 장 날)까지의 자료가 있는가. eve 단계에서는 오늘이 장 날이고 15:40이 지났으면 오늘 줄까지."""
        t = self.target
        need = prev_trading(t)
        if self.stage == "eve" and is_trading(self.day) and self.now_s < 15 * 3600 + 40 * 60 and need == self.day:
            need = prev_trading(self.day)                                            # 아직 장이 끝나지 않았다
        old = []
        for c in ("233740", "122630"):
            last = self._last_date("collect", "data", "long", c + ".csv") or self._last_date("collect", "data", "etf", c + ".csv")
            if not last or last < need:
                old.append("%s 일봉 %s까지" % (c, last or "없음"))
        if old:
            self.add("어제 자료", WARN, "%s(있어야 할 날 %s) — %s ./daily.sh 를 돌리지 않았다. 판정은 아침 준비가 받은 값으로 하지만 장부 · 화면 · 맞대기 · 그해의 기준은 옛 자료다"
                     % (" · ".join(old), need, "오늘 아직" if self.stage == "eve" else "어제"), "./daily.sh 를 돌린다(약 10분, 15:40 뒤)")
        else:
            self.add("어제 자료", OK, "일봉이 %s까지 있음" % need)
        try:
            prm = (json.loads(self._read("collect", "data", "rethink.json") or "{}").get("params") or {}).get("B") or {}
        except ValueError:
            prm = {}
        y = t[:4]
        if y not in prm:
            self.add("그해의 기준", FAIL, "collect/data/rethink.json 에 %s년의 기준이 없음 → 그날은 판정하지 않고 쉰다" % y, "python3 -m sim.rethink 를 돌린다(./daily.sh 가 한다)")
        else:
            self.add("그해의 기준", OK, "%s년 기준 a %s · g %s" % (y, prm[y].get("a"), prm[y].get("g")))
        src = self._read("sim", "fastpup.py") or ""
        m = re.search(r"NYSE_OFF\s*=\s*set\((.*?)\.split\(\)\)", src, re.S)
        yrs = sorted(set(re.findall(r"\b(20\d\d)\d{4}\b", m.group(1)))) if m else []
        if not yrs:
            self.add("미국 휴장일 표", SKIP, "sim/fastpup.py 의 NYSE_OFF 를 읽지 못함")
        elif y > yrs[-1]:
            self.add("미국 휴장일 표", FAIL, "sim/fastpup.py 의 미국 휴장일 표가 %s년에서 끝남 → %s년에는 아침 준비가 '자료가 옛것'으로 날마다 실패한다" % (yrs[-1], y), "NYSE_OFF 에 %s년 휴장일을 더한다" % y)
        elif y == yrs[-1] and t[4:] >= "1201":
            self.add("미국 휴장일 표", WARN, "미국 휴장일 표가 %s년에서 끝남" % yrs[-1], "해가 바뀌기 전에 sim/fastpup.py 의 NYSE_OFF 에 다음 해를 더한다")
        else:
            self.add("미국 휴장일 표", OK, "%s년까지 있음" % yrs[-1])
        b = self._read("collect", "data", "shadow", "book_live.json")
        if b is not None:
            try:
                s = json.loads(b)
                assert isinstance(s.get("acc"), dict)
                if s.get("day") and s["day"] > t:
                    self.add("가상 장부", FAIL, "장부가 %s까지 갔는데 오늘은 %s — 장부가 열리지 않는다" % (s["day"], t), "맥의 날짜를 확인한다")
                else:
                    self.add("가상 장부", OK, "읽힘(마지막 날 %s)" % s.get("day"))
            except (ValueError, AssertionError, AttributeError):
                self.add("가상 장부", FAIL, "collect/data/shadow/book_live.json 이 깨짐 → 장부 없이 돈다(가진 것을 모른다)", "파일을 열어 확인한다. 덮어쓰지 않는다")

    def c_switch(self):
        off, stop = os.path.exists(os.path.join(self.shadow, "OFF")), os.path.exists(os.path.join(self.shadow, "STOP"))
        if off:
            self.add("OFF 파일", WARN, "OFF 파일이 있음 → 그림자 매매를 띄우지 않는다", "일부러 둔 것이 아니면 지운다: rm collect/data/shadow/OFF")
        if stop:                                                        # 두 줄의 이름을 따로 둔다: 같으면 뜬 뒤 점검의 알림에서 둘째가 첫째에 묻힌다(검토 7)
            self.add("STOP 파일", WARN, "STOP 파일이 있음 → 새 가상 매수를 하지 않는다(파는 것은 한다)", "일부러 둔 것이 아니면 지운다: rm collect/data/shadow/STOP")
        if not off and not stop:
            self.add("OFF · STOP", OK, "멈춤 파일 없음")

    def c_launch(self):
        if not getattr(self.p, "mac", lambda: True)():           # 리눅스 서버: systemd 타이머(cloud/setup_server.sh --install)
            unit = SYSTEMD_TIMER
            if os.path.exists(unit):
                self.add("자동 실행", OK, "평일 08:35 타이머 등록 파일이 있음(%s). 켜져 있는지는 systemctl list-timers 'hero-*' 로 본다" % unit)
            else:
                self.add("자동 실행", WARN, "평일 08:35 타이머가 등록돼 있지 않음(%s 없음)" % unit, "사용자가 직접(서버에서): cloud/setup_server.sh --install", standing=True)
            return
        path = os.path.join(self.p.home(), "Library", "LaunchAgents", LABEL + ".plist")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                s = f.read()
        except OSError:
            self.add("자동 실행", WARN, "평일 08:35 자동 실행이 등록돼 있지 않음(%s 없음)" % path, "사용자가 직접(장이 끝난 뒤): ./live/install_shadow.sh  (지금은 손으로 ./live/run_shadow.sh)")
            return
        here = os.path.join(self.root, "live", "run_shadow.sh")
        if here not in s:
            self.add("자동 실행", WARN, "등록된 길이 이 저장소가 아님", "사용자가 직접: ./live/install_shadow.sh")
        else:
            self.add("자동 실행", OK, "평일 08:35 등록 파일이 있음(로그인돼 있어야 돈다. 재시동 · 업데이트 뒤에는 한 번 로그인)%s" % (" · 장중에 죽으면 다시 띄운다(스크립트가. 연달아 죽으면 3분 남짓까지)" if "while :; do" in (self._read("live", "run_shadow.sh") or "") or "KeepAlive" in s else " · 장중에 죽으면 다시 띄우는 설정은 없음"))
        if not os.path.exists(os.path.join(self.p.home(), "Library", "LaunchAgents", WATCH + ".plist")):
            self.add("지킴이", SKIP, "1분마다 보는 지킴이(%s)가 등록돼 있지 않음 — 이 점검과 '받고 있는가'는 손으로 돌릴 때만 본다" % WATCH, "쓰려면 사용자가 직접: ./live/install_shadow.sh --watch")

    def c_tools(self):
        uv = self.p.uv()
        if not uv:
            self.add("uv", FAIL, "uv를 찾지 못함", "brew install uv")
            return
        sh = self._read("live", "run_shadow.sh") or ""
        m = re.search(r"--with (numpy==[\d.]+) --with (scikit-learn==[\d.]+)", sh)
        pins = m.groups() if m else PINS
        ok, why = self.p.uv_offline(uv, pins, self.root)
        if ok:
            self.add("판정 패키지", OK, "망 없이도 쓸 수 있음(%s · %s가 캐시에 있음)" % pins)
        else:
            self.add("판정 패키지", FAIL, "%s · %s가 캐시에 없음(%s) — 08:35에 pypi.org가 안 되면 판정 준비가 실패한다" % (pins[0], pins[1], (why or [""])[0][:80]),
                     "망이 될 때 한 번: uv run --with %s --with %s python -c pass" % pins)
        kw = os.path.join(self.p.home(), ".local", "share", "uv", "tools", "kwcli")
        if os.path.isdir(kw):
            self.add("키움 도구", OK, "kwcli가 깔려 있음(키 · 토큰은 보지 않는다)")
        else:
            self.add("키움 도구", FAIL, "kwcli를 찾지 못함(%s)" % kw, "uv tool install kwcli  · 키 등록은 사용자가 직접 kiwoomcli setup")

    # ---- 뜬 뒤(late)
    def _last_conn(self):
        """오늘 그림자 매매 기록의 마지막 연결 사건: connected / disconnected / None."""
        last = None
        try:
            names = sorted(x for x in os.listdir(self.shadow) if x.startswith("shadow_%s_live" % self.day) and x.endswith(".jsonl"))
        except OSError:
            return None
        for n in names[-1:]:
            for line in (self._read("collect", "data", "shadow", n) or "").splitlines():
                if '"connected"' in line or '"disconnected"' in line:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("type") in ("connected", "disconnected"):
                        last = r["type"]
                        self._conn_err = (r.get("values") or {}).get("error", "")
        return last

    def c_running(self):
        pids = self.p.pids()
        old = [p for p in (pids or []) if (self.p.born(p) or self.day) != self.day]
        if old:                                                                      # 배터리가 바닥나 잠들었다가 다음 날 깬 프로세스: 시각만 보고 '아직 장중'으로 안다(live/shadow.py 날 넘김 초안 참고)
            self.add("프로그램", FAIL, "다른 날에 뜬 그림자 매매가 남아 있음(pid %s) — 오늘 것이 뜨지 못하고, 오늘 시세가 그날 이름의 파일에 섞인다" % ", ".join(map(str, old)),
                     "끝내고 다시 띄운다: kill %s ; ./live/run_shadow.sh" % " ".join(map(str, old)))
        if self.stage != "late":
            if not old:
                self.add("프로그램", OK, "아직 띄우기 전" if not pids else "이미 떠 있음(%d개, 오늘 뜬 것)" % len(pids))
            return
        if old:
            pass
        elif pids is None:
            self.add("프로그램", SKIP, "프로세스 목록을 읽지 못함")
        elif not pids and self._launching():
            # 띄우는 스크립트는 떠 있고 프로그램은 아직 없다(망 기다림 · 토큰 · 판정 준비 20초 ~ 몇 분, 죽은 뒤 다시 띄우기 전): '떠 있지 않음 → 손으로 띄운다'가 아니다(검토 4 b6).
            # 울리지 않고(standing), 끝난 값 5로 알려 지킴이가 다음 1분에 다시 보게 한다
            self.launching_now = True
            self.add("프로그램", WARN, "띄우는 중(망 · 토큰 · 판정 준비) — 프로그램은 아직 뜨지 않았다", "1 ~ 2분 뒤 다시 본다(스크립트를 또 띄우지 않는다)", standing=True)
        elif not pids:
            self.add("프로그램", FAIL, "그림자 매매가 떠 있지 않음", "./live/run_shadow.sh 를 손으로 띄운다(09:00 전이면 판정에 맞출 수 있다). 까닭은 collect/data/shadow/run_%s.txt" % self.day)
        elif len(pids) > 1:
            self.add("프로그램", WARN, "그림자 매매가 %d개 떠 있음(연결은 키 하나에 하나라 서로 끊는다)" % len(pids), "ps -ef | grep 'live.shadow live' 로 보고 하나만 남긴다")
        else:
            self.add("프로그램", OK, "그림자 매매가 떠 있음(pid %d)" % pids[0])
        run = self._read("collect", "data", "shadow", "run_%s.txt" % self.day)
        if run is None:
            self.add("실행 기록", FAIL, "run_%s.txt 가 없음 — 08:35 자동 실행이 돌지 않았다" % self.day, "맥이 잠들어 있었는지 본다(pmset -g log). ./live/run_shadow.sh 를 손으로 띄운다")
        else:
            bad = [x.strip()[:160] for x in run.splitlines() if x.startswith("!!")]
            tok = [x for x in bad if "토큰" in x]
            if any("8050" in x for x in bad) or "8050" in getattr(self, "_conn_err", ""):
                self.add("키움 접속", FAIL, "키움이 이 망의 IP를 거절함(8050 IP 미등록)", "키움 사이트(openapi.kiwoom.com)에서 지금 망의 IP를 등록한다. 등록하면 프로그램이 스스로 다시 붙는다")
            elif tok:
                self.add("키움 접속", WARN, "접근 토큰을 새로 받지 못함 — 어제 받은 토큰이 장중에 끝나면 연결이 한 번 끊긴다(12-22 09:27:56 → 09:28:07, 11초 뒤 스스로 다시 붙음)",
                         "손쓸 것은 없다(붙어 있는 동안 토큰을 새로 받으면 연결이 어떻게 되는지 확인한 적이 없다). 09:00 무렵에 겹치면 시가를 놓칠 수 있다는 것만 안다", standing=True)
            else:
                self.add("키움 접속", OK, "실행 기록에 토큰 · 접속 경고 없음")
        pkl = os.path.join(self.shadow, "fastpup_%s.pkl" % self.day)
        t0 = time.mktime(_d(self.day).timetuple()) + 6 * 3600 + 30 * 60              # run_shadow.sh와 같은 선: 06:30 전에 만든 준비 파일은 쓰지 않는다
        if not os.path.exists(pkl) and getattr(self, "launching_now", False):
            self.add("판정 준비", WARN, "판정 준비 파일이 아직 없음(띄우는 중)", "1 ~ 2분 뒤 다시 본다", standing=True)
        elif not os.path.exists(pkl):
            self.add("판정 준비", FAIL, "판정 준비 파일이 없음(fastpup_%s.pkl) → 9:02까지 안 되면 오늘은 판정하지 않고 쉰다" % self.day,
                     "run_%s.txt 의 '준비' 줄에서 까닭을 본다(망 · 자료가 옛것). 프로그램이 20초마다 다시 해 본다" % self.day)
        elif os.path.getsize(pkl) < 1_000_000 or os.path.getmtime(pkl) < t0:
            self.add("판정 준비", FAIL, "판정 준비 파일이 옛것이거나 덜 만들어짐", "rm %s 뒤 프로그램이 다시 만든다" % os.path.relpath(pkl, self.root))
        else:
            self.add("판정 준비", OK, "판정 준비 파일이 있음(%s에 만듦)" % time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(pkl))))
        self.c_beat()

    def c_beat(self):
        """지금 시세를 받고 있는가: 원본 기록(live_record_<날>.jsonl)은 메시지마다 덧붙으므로 고친 시각이 곧 마지막으로 받은 때다."""
        rec = os.path.join(self.shadow, "live_record_%s.jsonl" % self.day)
        conn = self._last_conn()
        if not os.path.exists(rec):
            soon = getattr(self, "launching_now", False) and self.now_s < 8 * 3600 + 59 * 60       # 띄우는 중이면 아직 받을 수 없다(울리지 않는다)
            self.add("시세 받기", FAIL if self.now_s >= 8 * 3600 + 59 * 60 else WARN, "아직 한 줄도 받지 못함%s" % ("" if conn != "disconnected" else " · 마지막 연결 사건은 끊김(%s)" % getattr(self, "_conn_err", "")[:60]),
                     "run_%s.txt 의 끝을 본다. 8050이면 IP 등록, 이름 찾기 실패면 망" % self.day, standing=soon)
            return
        age = self.p.now() - os.path.getmtime(rec)
        lim = quiet_limit(self.now_s, self.day)
        if age > lim:
            self.add("시세 받기", FAIL, "%d초 동안 아무것도 받지 못함(이 시각의 한도 %d초)%s" % (age, lim, "" if conn != "disconnected" else " · 끊긴 상태"), "망을 본다. 프로그램은 스스로 다시 붙는다. 5분 넘게 이러면 ./live/run_shadow.sh 를 다시 띄운다")
        else:
            self.add("시세 받기", OK, "%d초 전에 받음" % age)

    def run(self):
        trading = self.c_day()
        if getattr(self.p, "mac", lambda: True)():
            ac = self.c_power()
            self.c_lid(ac)
            self.c_sleep()
        else:                                                    # 리눅스 서버: 전원 · 덮개 · 잠 · 깨우기 예약은 맥의 일이다
            self.add("전원 · 덮개 · 잠", SKIP, "맥이 아님(서버) — 잠들지 않는 기계로 보고 건너뜀")
        self.c_net()
        self.c_clock()
        self.c_disk()
        self.c_data()
        self.c_switch()
        self.c_launch()
        self.c_tools()
        if self.stage != "eve" and trading:
            self.c_running()
        return self.rows


def quiet_limit(now_s, day):
    """그 시각에 '아무것도 안 오면 이상한' 초. 장중에는 지수가 10초마다 온다(live/shadow.py의 quiet_limit는 25초) → 여유를 두어 45초. 장 전 · 장 뒤는 6분."""
    late = 3600 if day in LATE_OPEN else 0
    return 45 if 9 * 3600 + 60 + late <= now_s <= 15 * 3600 + 30 * 60 else 360


def summary(rows):
    n = {k: sum(1 for r in rows if r["st"] == k) for k in (OK, WARN, FAIL, SKIP)}
    return n, (2 if n[FAIL] else 1 if n[WARN] else 0)


def render(rows, head):
    out = [head]
    for r in rows:
        out.append("[%s] %s: %s%s" % (WORD[r["st"]], r["name"], r["msg"], "" if not r["todo"] or r["st"] in (OK, SKIP) else "\n        → 할 일: " + r["todo"]))
    n, _ = summary(rows)
    out.append("결과: 안 됨 %d · 주의 %d · 됨 %d · 건너뜀 %d" % (n[FAIL], n[WARN], n[OK], n[SKIP]))
    return "\n".join(out)


STAGE_KO = {"eve": "전날 저녁", "early": "띄우기 전", "late": "뜬 뒤"}


def alerts_for(stage, day, bad):
    """걸린 줄(bad: 안 됨 먼저)로 보낼 알림들 [(급함, 글, 이름)]. 전날 저녁 · 띄우기 전 점검은 한 건으로 묶는다(하루 한두 번 돈다).
    뜬 뒤 점검은 띄우는 중이면 1분마다 되풀이된다 → 걸린 줄마다 따로, 줄 이름으로 알린다. 한 이름으로 묶으면 새로 보인 급한 일이 10분 묻히고(검토 5),
    걸린 줄의 묶음으로 이름을 지으면 하나씩 풀릴 때마다 남은 것이 새 일처럼 다시 울린다(검토 6 · 검토 8). 줄마다면 새로 걸린 줄과 더 급해진 줄만 울린다(live/notify.py)."""
    if not bad:
        return []
    if stage != "late":
        nf = sum(1 for r in bad if r["st"] == FAIL)
        return [("crit" if nf else "warn",
                 "%s: %s" % (" · ".join(x for x in ("안 됨 %d" % nf if nf else "", "주의 %d" % (len(bad) - nf) if len(bad) > nf else "") if x),
                             " / ".join("%s — %s" % (r["name"], r["todo"] or r["msg"]) for r in bad[:3])),
                 "preflight-%s-%s" % (day, stage))]
    # 걸린 줄은 '안 됨'이든 '주의'든 모두 줄마다 따로 울린다(줄 이름이 곧 알림의 이름). 묶지 않는다.
    # 처음에는 걸린 줄 가운데 앞의 넷만 띄우고 '그 밖에 n건'을 넷째 알림의 글에 붙였다: 넷이 걸린 채 다섯째가 새로 '안 됨'이 되면 그 알림은 10분 안이라 묻혔고,
    # 줄 순서상 뒤에 오는 프로그램 · 판정 준비 · 시세 받기가 밀렸다(검토 7). 그다음에는 '주의'만 넷까지 따로, 나머지를 한 건으로 묶었다: 앞의 줄이 풀릴 때마다
    # 묶음의 줄이 앞으로 올라와 새 일처럼 울리고 묶음의 이름도 바뀌어 또 울렸다(주의 일곱이 3분에 걸쳐 풀리는 동안 새로 걸린 것 없이 다섯 번. 검토 8)
    cnt = {}
    for r in bad:
        cnt[r["name"]] = cnt.get(r["name"], 0) + 1
    out, used = [], {}
    for r in bad:
        name = r["name"]
        if cnt[name] > 1:
            # 이름이 같은 줄이 여럿이면 글로 가른다(숫자는 뺀다: 배터리 % · 시각이 바뀔 때마다 새 일로 울리지 않게). 순서로 가르면(둘째는 #2) 앞에 새 줄이 낄 때
            # 새 문제가 옛 이름을 물려받아 묻히고 옛 문제가 다시 울린다(검토 8). 지금의 점검에는 함께 걸리는 같은 이름의 줄이 없다(시험이 본다)
            name = "%s#%08x" % (name, zlib.crc32(re.sub(r"\d+", "", "%s|%s" % (r["msg"], r["todo"])).encode()))
            used[name] = used.get(name, 0) + 1
            if used[name] > 1:                                            # 이름도 글도 같은 줄: 그래도 둘째가 첫째에 묻히지 않게
                name = "%s#%d" % (name, used[name])
        out.append(("crit" if r["st"] == FAIL else "warn", "%s: %s — %s" % ("안 됨" if r["st"] == FAIL else "주의", r["name"], r["todo"] or r["msg"]),
                    "preflight-%s-late-%08x" % (day, zlib.crc32(name.encode()))))
    return out


def stage_for(now_s):
    return "early" if now_s < 8 * 3600 + 35 * 60 else "late" if now_s < 15 * 3600 + 40 * 60 else "eve"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="장 전 점검(읽기만 · 주문 없음 · 키움에 붙지 않음)")
    ap.add_argument("--stage", choices=["auto", "eve", "early", "late"], default="auto")
    ap.add_argument("--day")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--no-net", action="store_true")
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--holiday", metavar="YYYYMMDD", help="그날이 휴장일 표에 있으면 이름을 찍고 0, 어림한 휴장일이면 이름을 찍고 2, 없으면 1로 끝난다(점검은 하지 않는다. live/run_shadow.sh가 쓴다)")
    ap.add_argument("--hours", metavar="YYYYMMDD", help="그날의 '닫는 시각 · 여는 시각 10분 전 · 여는 시각 5분 뒤 · 닫는 시각 20분 전'을 HHMM 넷으로 찍는다(점검은 하지 않는다. live/run_shadow.sh의 표가 이것과 같아야 한다: tests/test_rev6.py)")
    a = ap.parse_args(argv)
    if a.hours is not None:
        o, c = hours(a.hours)
        print(" ".join("%02d%02d" % (x // 3600, x // 60 % 60) for x in (c, o - 600, o + 300, c - 1200)))
        return 0
    if a.holiday is not None:                                             # 빈 값을 줘도 온 점검을 돌리지 않는다(표에 없음으로 끝낸다)
        if a.holiday in KRX_OFF:
            print(KRX_OFF[a.holiday])
            return 0
        if a.holiday in KRX_OFF_GUESS:                                    # 음력 휴일은 어림한 날짜다: 조용히 넘기지 않고 약하게 알린다
            print(KRX_OFF_GUESS[a.holiday])
            return 2
        return 1
    t = time.localtime()
    now_s = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    stage = stage_for(now_s) if a.stage == "auto" else a.stage
    pf = Preflight(a.root, day=a.day, stage=stage, net=not a.no_net)
    rows = pf.run()
    n, code = summary(rows)
    head = "장 전 점검 %s %s · 단계 %s%s" % (pf.day, hm(now_s), STAGE_KO[stage], "" if stage != "eve" else " · 다음 장 날 %s" % pf.target)
    if a.json:
        print(json.dumps({"day": pf.day, "target": pf.target, "stage": stage, "at": hm(now_s), "rows": rows, "n": n, "code": code}, ensure_ascii=False, indent=1))
    else:
        print(render(rows, head))
    if a.notify and (stage == "eve" or is_trading(pf.day)):                         # 주말 · 휴장일 아침에는 울리지 않는다
        bad = sorted((r for r in rows if r["st"] in (FAIL, WARN) and not r.get("standing")), key=lambda r: r["st"] != FAIL)
        if bad:
            try:
                from live import notify
                for level, msg, key in alerts_for(stage, pf.day, bad):
                    notify.send(level, "장 전 점검(%s)" % STAGE_KO[stage], msg, key=key, source="preflight")
            except Exception as e:
                print("!! 알림을 보내지 못함(%s)" % type(e).__name__, file=sys.stderr)
    if stage == "late" and getattr(pf, "launching_now", False):
        return 5                                                          # 띄우는 중이라 아직 볼 수 없었다: live/watch.sh가 다음 1분에 다시 한다
    return code


if __name__ == "__main__":
    sys.exit(main())
