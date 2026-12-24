#!/usr/bin/env python3
"""살아 있는지 보기(초안, 팀 8 ops): 그림자 매매가 '지금 시세를 받고 있는가'를 밖에서 본다. 읽기만 한다(주문 없음 · 키움에 붙지 않음).

밖에서 볼 수 있는 것(실시간 프로그램이 이미 남기는 것)
  1. 프로세스 목록: `python -m live.shadow live`가 떠 있는가, 오늘 뜬 것인가
  2. collect/data/shadow/live_record_<날>.jsonl 의 고친 시각: 받은 메시지마다 덧붙이고 바로 flush 하므로 '마지막으로 받은 때'다.
     장중에는 지수가 10초마다 오므로(2026-12-21 ~ 23 원본에서 가장 긴 간격 10초) 45초 넘게 그대로면 끊긴 것이다
  3. shadow_<날>_live*.jsonl: 마지막 연결 사건(connected / disconnected), 판정(decision)
  4. run_<날>.txt: '끝' 줄이 있으면 오늘 일은 끝났다
밖에서 볼 수 없는 것 → 실시간 프로그램이 heartbeat.json을 남기게 하는 초안이 patch/live_shadow.diff에 있다(있으면 여기서 같이 읽는다)
  · 지수는 오는데 우리 종목의 체결(0B)만 안 오는가, 종목마다 마지막 체결 시각
  · 판정 서버가 살아 있는가, 그날 멈춤(halt)이 걸렸는가

  python3 -m live.health              한 줄로
  python3 -m live.health --notify     나쁘면 알림(같은 일은 10분에 한 번), 나빴다가 풀리면 한 번
  python3 -m live.health --json

끝나는 값: 0 받는 중 · 기다림 · 끝남 / 2 떠 있는데 못 받음(quiet) / 3 떠 있지 않음(down) / 4 어제 뜬 것이 남아 있음(stale)
"""
import json
import os
import re
import subprocess
import sys
import time

from live.preflight import KRX_OFF, LATE_CLOSE, LATE_OPEN, LAUNCH_RE, TEST_RE, shadow_pid   # 휴장일 · 늦게 여는 날 · 프로세스 줄의 모양은 한 곳에만 둔다

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, OPEN, CLOSE, END = 8 * 3600 + 36 * 60, 9 * 3600 + 60, 15 * 3600 + 30 * 60, 15 * 3600 + 40 * 60   # 08:36(띄운 뒤) · 09:01 · 15:30 · 15:40


def procs(run=subprocess.run):
    """[(pid, 뜬 날 YYYYMMDD 또는 None)] — 그림자 매매의 파이썬 프로세스. 못 읽으면 None."""
    try:
        r = run(["pgrep", "-fl", "live.shadow live"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = []
    for line in (r.stdout or "").splitlines():
        pid, born = shadow_pid(line), None                         # 시험 실행(--test)은 세지 않는다: 그날의 진짜 실행이 아니다(검토 4 b1)
        if pid is None:
            continue
        try:
            s = run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5, env=dict(os.environ, LC_ALL="C")).stdout.strip()
            born = time.strftime("%Y%m%d", time.strptime(s, "%a %b %d %H:%M:%S %Y")) if s else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        out.append((pid, born))
    return out


def launcher(run=subprocess.run):
    """띄우는 스크립트(live/run_shadow.sh)가 떠 있는가. 못 읽으면 None. 스크립트는 떠 있는데 파이썬이 아직 없을 때가 있다:
    망 기다림 · 토큰 · 판정 준비(08:35부터 몇 분), 죽은 뒤 다시 띄우기 전의 10초, 키움 등록이 모의 서버라 1분마다 다시 보는 동안."""
    try:
        r = run(["pgrep", "-fl", "run_shadow.sh"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # 시험을 띄운 스크립트(명령줄 끝에 --test)는 세지 않는다: 세면 진짜 실행이 없는 날 시험만 떠 있어도 종일 '띄우는 중'으로 읽어 알리지 않는다(검토 5 c1)
    return any(LAUNCH_RE.match(x) and not TEST_RE.search(x) for x in (r.stdout or "").splitlines())


def _lines(path, tail=200000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - tail))
            return f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _latest(sh, day):
    """오늘의 그림자 매매 기록 가운데 가장 늦게 만든 것(같은 날 다시 켜면 shadow_<날>_live_<시각>.jsonl이 새로 생긴다)."""
    names = [x for x in (os.listdir(sh) if os.path.isdir(sh) else []) if x.startswith("shadow_%s_live" % day) and x.endswith(".jsonl")]
    return max(names, key=lambda x: os.path.getmtime(os.path.join(sh, x))) if names else None


def status(root, day, now_ts, now_s, ps, weekday, up=None):
    """→ {"state": wait | ok | quiet | down | stale | done, "msg", "todo", ...}. ps: procs()의 값. up: launcher()의 값(띄우는 스크립트가 떠 있는가)."""
    sh = os.path.join(root, "collect", "data", "shadow")
    out = {"day": day, "at": "%02d:%02d:%02d" % (now_s // 3600, now_s // 60 % 60, now_s % 60), "state": "wait", "msg": "", "todo": ""}
    if weekday >= 5:
        return dict(out, msg="주말")
    if os.path.exists(os.path.join(sh, "OFF")):
        return dict(out, msg="OFF 파일이 있어 띄우지 않는 날")
    old = [p for p, born in (ps or []) if born and born != day]
    if old:
        return dict(out, state="stale", msg="어제(또는 그 앞)에 뜬 그림자 매매가 남아 있음(pid %s) — 오늘 것이 뜨지 못한다" % ", ".join(map(str, old)),
                    todo="그 프로세스를 끝내고(kill %s) ./live/run_shadow.sh 를 다시 띄운다" % " ".join(map(str, old)))
    opened = OPEN + (3600 if day in LATE_OPEN else 0)
    close_s, end_s = CLOSE + LATE_CLOSE.get(day, 0), END + LATE_CLOSE.get(day, 0)   # 수능일은 한 시간 늦게 닫는다(검토 5 c7)
    hm = lambda s: "%02d:%02d" % (s // 3600, s // 60 % 60)
    tail3 = _lines(os.path.join(sh, "run_%s.txt" % day), 4000)[-3:]
    ended = [m.group(1) for m in (re.match(r"^== (\d\d:\d\d:\d\d) 끝", x) for x in tail3) if m]
    died = any(re.match(r"^== \d\d:\d\d:\d\d 끝\(장 끝 무렵에 죽음\)", x) for x in tail3)    # 15:30 ~ 15:40에 죽었다: 다시 띄우지 않지만 온전한 날로 보이지 않게(검토 4 b4)
    demo = any(re.match(r"^== \d\d:\d\d:\d\d 끝\(모의 등록이라 붙지 못함\)", x) for x in tail3)   # 모의 등록인 채 장이 끝났다: 죽은 날이 아니다(검토 5 c2. 그 앞에 돌았는지는 이 줄로는 모른다)
    if ended and not ps and not up:                               # 일찍 끝난 날에 손으로 다시 띄운 직후(망 · 토큰 · 준비 20 ~ 90초)에는 스크립트가 떠 있다 → 아래의 '띄우는 중'으로 본다. 또 띄우라고 하지 않는다(검토 3 D2)
        e = ended[-1]
        es = int(e[:2]) * 3600 + int(e[3:5]) * 60 + int(e[6:])
        closed = any("장이 열리지 않은 날" in x for x in _lines(os.path.join(sh, _latest(sh, day) or "-"), 20000)[-20:])
        if es >= close_s or closed or now_s >= end_s:
            return dict(out, state="done", msg="오늘 일은 끝남(%s%s%s)" % (e, "" if not closed else " · 장이 열리지 않은 날" if day in KRX_OFF else " · 장이 열리지 않은 날로 보고 끝냄(휴장일 표에는 없는 날)",
                                                                  " · 장 끝 무렵에 프로그램이 죽음: 종가 단일가 · 요약이 빠졌을 수 있다" if died else
                                                                  " · 키움 등록이 모의 서버인 채로 끝남(모의로 바뀐 뒤로는 붙지 못했다)" if demo else ""))
        return dict(out, state="down", msg="그림자 매매가 %s에 일찍 끝남(장은 %s까지)" % (e, hm(close_s)), todo="./live/run_shadow.sh 를 다시 띄운다. 까닭은 collect/data/shadow/run_%s.txt 의 끝" % day)
    if now_s < START:
        return dict(out, msg="아직 띄우기 전(08:35)")
    if now_s >= end_s:
        return dict(out, state="done", msg="%s이 지남" % hm(end_s))
    conn, err, dec = None, "", None
    name = _latest(sh, day)
    for line in (_lines(os.path.join(sh, name)) if name else []):
        if '"connected"' in line or '"disconnected"' in line or '"decision"' in line:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") in ("connected", "disconnected"):
                conn, err = r["type"], str((r.get("values") or {}).get("error", ""))[:80]
            elif r.get("kind") == "decision":
                dec = r
    out.update(conn=conn, decided=dec is not None, go=(dec or {}).get("go"))
    if ps is not None and not ps and day in KRX_OFF and now_s >= 10 * 3600 + 30 * 60:
        return dict(out, state="done", msg="휴장일로 적힌 날(%s)" % KRX_OFF[day])
    if ps is not None and not ps and up:                          # 프로그램은 없는데 띄우는 스크립트는 떠 있다: 스크립트를 또 띄우라고 하지 않는다(팀 8 검토 F4)
        tail = _lines(os.path.join(sh, "run_%s.txt" % day), 6000)[-12:]
        if any("실전 서버가 아님" in x for x in tail[-3:]):             # 모의 키를 등록하고 되돌리지 않았다: 스크립트가 1분마다 다시 본다. 할 일은 등록을 되돌리는 것이다
            return dict(out, state="down", msg="키움 등록이 모의 서버로 돼 있어 그림자 매매가 시작하지 못하는 중",
                        todo="터미널에서 kiwoomcli auth switch <실전 별칭> (확인: kiwoomcli doctor). 되돌리면 1분 안에 저절로 시작한다")
        at = [m.group(1) for m in (re.match(r"^(?:==|!!) (\d\d:\d\d:\d\d) ", x) for x in tail) if m]
        last = int(at[-1][:2]) * 3600 + int(at[-1][3:5]) * 60 + int(at[-1][6:]) if at else None
        if last is None or 0 <= now_s - last <= 300:                  # 망 기다림(90초) · 토큰 · 준비 세 번(약 2분) · 다시 띄우기 전의 10초
            return dict(out, msg="띄우는 중(망 · 토큰 · 판정 준비). 프로그램은 아직 뜨지 않았다")
        return dict(out, state="down", msg="띄우는 스크립트는 떠 있는데 프로그램이 %d분째 뜨지 않음" % ((now_s - last) // 60),
                    todo="collect/data/shadow/run_%s.txt 의 끝을 본다(스크립트를 또 띄우지 않는다)" % day)
    if ps is not None and not ps:
        return dict(out, state="down", msg="그림자 매매가 떠 있지 않음(장중)", todo="./live/run_shadow.sh 를 띄운다. 까닭은 collect/data/shadow/run_%s.txt 의 끝" % day)
    rec = os.path.join(sh, "live_record_%s.jsonl" % day)
    lim = 45 if opened <= now_s <= close_s else 360
    age = now_ts - os.path.getmtime(rec) if os.path.exists(rec) else None
    hb = None
    try:
        with open(os.path.join(sh, "heartbeat.json"), encoding="utf-8") as f:
            hb = json.load(f)
        if hb.get("day") != day or now_ts - float(hb.get("ts", 0)) > 30:
            hb = None                                             # 옛 심장 박동은 쓰지 않는다
    except (OSError, ValueError):
        pass
    if hb:
        out.update(decider_ok=hb.get("decider_ok"), halted=hb.get("halted"), ticks=hb.get("ticks"))
    if (age is None or age > lim) and day in KRX_OFF:             # 휴장일(표): 아무것도 안 오는 것이 정상이다. 프로그램은 10:30에 스스로 끝낸다. 표가 틀려 장이 열렸다면 시세가 와서 아래 '받는 중'이 된다
        return dict(out, msg="휴장일로 적힌 날(%s) — 받는 것이 없어도 정상" % KRX_OFF[day])
    if age is None or age > lim:
        why = "한 줄도 받지 못함" if age is None else "%d초 동안 아무것도 받지 못함(이 시각의 한도 %d초)" % (age, lim)
        hint = "키움이 이 망의 IP를 거절함(8050) → 키움 사이트에서 IP 등록" if "8050" in err else "이름 찾기가 안 됨 → 망(와이파이)" if "gaierror" in err or "nodename" in err else "망을 본다. 프로그램은 스스로 다시 붙는다"
        return dict(out, state="quiet", msg="떠 있지만 %s%s" % (why, "" if conn != "disconnected" else " · 마지막 연결 사건: 끊김(%s)" % err), todo=hint)
    if hb and opened <= now_s <= close_s - 600 and hb.get("decider_ok") is False and not hb.get("decided"):
        return dict(out, state="quiet", msg="시세는 받지만 판정 서버가 준비되지 않음 — 이대로면 오늘은 판정하지 않고 쉰다", todo="run_%s.txt 의 '준비' 줄에서 까닭을 본다" % day)
    return dict(out, state="ok", msg="받는 중(%d초 전)%s" % (age, "" if dec is None else " · 오늘 판정: %s" % ("산다" if dec.get("go") else "쉰다")))


CODE = {"wait": 0, "ok": 0, "done": 0, "quiet": 2, "down": 3, "stale": 4}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="그림자 매매가 지금 시세를 받고 있는가(읽기만)")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    t = time.localtime()
    s = status(a.root, time.strftime("%Y%m%d", t), time.time(), t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec, procs(), t.tm_wday, launcher())
    print(json.dumps(s, ensure_ascii=False) if a.json else "%s %s 그림자 매매: %s%s" % (s["day"], s["at"], s["msg"], "" if not s["todo"] else " → 할 일: " + s["todo"]))
    if a.notify:
        try:
            from live import notify
            if CODE[s["state"]]:
                notify.send("crit", "그림자 매매", s["msg"] + ("" if not s["todo"] else " → " + s["todo"]), key="health", source="health")
            elif s["state"] == "ok":
                notify.send("ok", "그림자 매매", "다시 받는 중", key="health", source="health")     # 나빴던 적이 있을 때만 한 번 뜬다
        except Exception as e:
            print("!! 알림을 보내지 못함(%s)" % type(e).__name__, file=sys.stderr)
    return CODE[s["state"]]


if __name__ == "__main__":
    sys.exit(main())
