#!/usr/bin/env python3
"""알리는 길 하나(초안, 팀 8 ops). 주문 없음 · 키움에 붙지 않음 · 밖으로 아무것도 보내지 않는다.

지금은 알림이 네 군데에 흩어져 글로만 남는다(run_<날>.txt의 '!!' 줄, shadow_<날>_live.jsonl의 alert · book_alert 줄,
daily.sh 끝의 실패 목록, live/alerts.py의 출력). 사용자는 그 파일을 열어 봐야 안다. 이 모듈은 그것들을 한 함수로 모은다.

  from live import notify
  notify.send("crit", "그림자 매매", "충전기가 꽂혀 있지 않음", key="power")

  python3 -m live.notify crit "그림자 매매" "충전기가 꽂혀 있지 않음" --key power     # 셸 스크립트에서
  python3 -m live.notify --tail 20                                                   # 최근 알림 보기
  python3 -m live.notify --test                                                      # 맥 알림이 실제로 뜨는지 한 번 시험

보내는 곳(sink)
  file   collect/data/shadow/notify.jsonl 에 한 줄(늘 쓴다. 다른 길이 실패해도 이것은 남는다)
  mac    맥 알림 센터(osascript). 맥 앞에 있을 때만 보인다. 급함(crit)은 소리를 낸다
  phone  자리만 있다(아무것도 하지 않는다). 휴대전화로 보내려면 밖의 서비스가 필요하고, 어느 것을 쓸지는 사용자가 정한다.
         정한 뒤 register("phone", 함수)로 끼운다. 이 파일에는 밖으로 보내는 코드를 넣지 않았다.

같은 key의 알림은 quiet_sec(기본 10분) 안에 다시 띄우지 않는다(파일에는 muted로 남긴다. 더 급해졌으면 바로 띄운다).
'풀림(ok)'은 그 key로 주의 · 급함이 울린 적이 있을 때 한 번만 띄운다.
알리는 쪽이 죽어도 부른 쪽은 죽지 않는다: send()는 예외를 밖으로 내지 않는다.
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "collect", "data", "shadow", "notify.jsonl")
LEVELS = {"ok": "풀림", "info": "참고", "warn": "주의", "crit": "급함"}
QUIET_SEC = 600
MAX_LEN = 240                       # 맥 알림 한 건의 글자 수(넘으면 자른다. 파일에는 전부 남긴다)


def _clean(s):
    """알림 글에서 줄바꿈 · 제어 문자를 뺀다. 깨진 글자(바이트로 잘린 한글이 인자로 들어오면 생기는 짝 없는 대리 문자)는 ?로 바꾼다:
    그대로 두면 알림 센터(osascript)가 인자를 거절하고 파일에도 쓰지 못해 알림이 통째로 사라진다(팀 8 검토 F2)."""
    return " ".join(str(s).encode("utf-8", "replace").decode("utf-8", "replace").replace("\r", " ").replace("\n", " ").split())


def sink_mac(rec, run=subprocess.run):
    """맥 알림 센터. 글은 인자(argv)로 넘겨 따옴표 · 역슬래시가 스크립트로 읽히지 않게 한다. → 보냈으면 True"""
    script = ["-e", "on run argv",
              "-e", 'display notification (item 2 of argv) with title (item 1 of argv)' + (' sound name "Sosumi"' if rec["level"] == "crit" else ""),
              "-e", "end run"]
    title = ("[%s] %s" % (LEVELS.get(rec["level"], rec["level"]), _clean(rec["title"])))[:80]
    r = run(["/usr/bin/osascript"] + script + [title, _clean(rec["msg"])[:MAX_LEN]], capture_output=True, text=True, timeout=5)
    return getattr(r, "returncode", 1) == 0


def sink_phone(rec):
    """자리만 있다. 밖으로 보내는 길은 사용자가 정한 뒤 register("phone", 함수)로 끼운다."""
    return False


SINKS = {"mac": sink_mac, "phone": sink_phone}


def register(name, fn):
    """알리는 길을 끼운다. fn(rec) → 보냈으면 True. rec: {"at", "level", "title", "msg", "key", "source"}"""
    SINKS[name] = fn


def _last(path, key):
    """같은 key로 실제로 띄운(muted가 아닌) 마지막 알림. 없으면 None. 파일 끝 64KB만 본다."""
    if not key or not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 65536))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("key") == key and not r.get("muted") and r.get("level") != "info":
            return r
    return None


def send(level, title, msg, key=None, source="", now=None, path=None, sinks=("mac",), quiet_sec=QUIET_SEC):
    """알림 하나. → 파일에 남긴 기록(dict). 예외를 밖으로 내지 않는다(알리는 쪽이 죽어도 부른 쪽은 계속 돈다)."""
    now = time.time() if now is None else now
    path = path or PATH
    level = level if level in LEVELS else "warn"
    rec = {"ts": round(now, 1), "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "level": level, "title": _clean(title), "msg": _clean(msg),
           "key": key, "source": source, "sent": [], "failed": []}
    try:
        last = _last(path, key)
        fresh = last is not None and now - float(last.get("ts", 0)) < quiet_sec
        if level == "info":
            pass                                                # 참고는 파일에만
        elif level == "ok" and (last is None or last.get("level") == "ok"):
            rec["muted"] = True                                 # 울린 적이 없거나 이미 풀렸다고 알렸다
        elif level != "ok" and fresh and LEVEL_RANK[level] <= LEVEL_RANK.get(last.get("level"), 0):
            rec["muted"] = True                                 # 같은 일로 방금 울렸다(더 급해진 것이 아니면 다시 울리지 않는다)
        else:
            for name in sinks:
                fn = SINKS.get(name)
                if fn is None:
                    continue
                if fn is sink_mac and sys.platform != "darwin":   # 리눅스 서버에는 알림 센터가 없다. 파일(notify.jsonl)에는 그대로 남는다
                    continue
                try:
                    (rec["sent"] if fn(rec) else rec["failed"]).append(name)
                except Exception as e:                          # 알림 센터가 막혀 있거나 osascript가 멈춤
                    rec["failed"].append("%s(%s)" % (name, type(e).__name__))
    except Exception as e:
        rec["failed"].append("send(%s)" % type(e).__name__)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception as e:                                      # 디스크가 찼거나 폴더가 없음 · 쓸 수 없는 글자: 표준 오류에라도 남긴다. 밖으로 예외를 내지 않는다
        try:
            print("!! 알림을 파일에 남기지 못함(%s): [%s] %s — %s" % (e, level, rec["title"], rec["msg"]), file=sys.stderr)
        except Exception:
            pass
    return rec


LEVEL_RANK = {"ok": 0, "info": 1, "warn": 2, "crit": 3}


def tail(n=20, path=None):
    """최근 알림 n개(화면 · 장 전 점검이 읽는다)."""
    path = path or PATH
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out[-n:]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="알림 하나 보내기(파일 + 맥 알림). 밖으로는 보내지 않는다.")
    ap.add_argument("level", nargs="?", choices=list(LEVELS))
    ap.add_argument("title", nargs="?")
    ap.add_argument("msg", nargs="?")
    ap.add_argument("--key")
    ap.add_argument("--source", default="cli")
    ap.add_argument("--no-mac", action="store_true", help="파일에만 남긴다")
    ap.add_argument("--tail", type=int)
    ap.add_argument("--test", action="store_true", help="맥 알림이 뜨는지 한 번 시험(파일에도 남는다)")
    a = ap.parse_args(argv)
    if a.tail:
        for r in tail(a.tail):
            print("%s [%s]%s %s — %s%s" % (r.get("at"), LEVELS.get(r.get("level"), "?"), " (다시 울리지 않음)" if r.get("muted") else "", r.get("title"), r.get("msg"),
                                           "" if not r.get("failed") else "  · 못 보낸 길: " + ", ".join(r["failed"])))
        return 0
    if a.test:
        r = send("crit", "알림 시험", "이 글이 맥 오른쪽 위에 뜨고 소리가 나면 됩니다.", key="test-%d" % time.time(), source="test")
        print("보낸 길: %s · 못 보낸 길: %s" % (r["sent"] or "없음", r["failed"] or "없음"))
        print("안 뜨면: 시스템 설정 → 알림 → '스크립트 편집기'(Script Editor)의 알림을 허용하고, 집중 모드를 끕니다.")
        return 0 if r["sent"] else 1
    if not (a.level and a.title and a.msg):
        ap.print_help()
        return 2
    r = send(a.level, a.title, a.msg, key=a.key, source=a.source, sinks=() if a.no_mac else ("mac",))
    return 0 if not r["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
