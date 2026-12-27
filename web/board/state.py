"""상황판의 자료(§4-68): 그림자 매매 · 가상 장부 · 모의 주문기가 남긴 기록 파일을 읽기만 해서 '지금 상황'을 한 덩어리로 만든다.

  · 아무것도 쓰지 않는다. 키움에 붙지 않는다. 키 파일을 열지 않는다. 주문을 내는 코드가 아니다.
  · 읽는 것(collect/data/shadow/): heartbeat.json · book_live.json · shadow_<날>_live*.jsonl · live_record_<날>.jsonl(지켜보는 종목의 값만) ·
    mock_state.json · mock_<날>.jsonl · notify.jsonl, 그리고 멈춤 파일(OFF · STOP · MOCK_OFF)이 있는지.
  · 파일이 없거나 쓰는 중이라 반만 읽혀도 오류를 내지 않는다(그 칸만 비운다).
  · 계좌번호는 기록에 없다. 그래도 밖으로 내는 칸은 정해 둔 것만 옮긴다(기록의 줄을 통째로 내지 않는다).
  · 계좌의 수는 정해 두지 않는다: 장부 파일에 있는 계좌를 있는 대로 보여 준다(종목을 늘려도 화면은 그대로 쓴다).
맥 기본 파이썬 3.9에서도 돈다.
"""
import collections
import datetime
import json
import os
import re
import subprocess
import time

from live import book as BOOK
from live import preflight as PF

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "collect", "data", "shadow")
KST = datetime.timezone(datetime.timedelta(hours=9))
FEE = BOOK.FEE
NAMES = {"233740": "KODEX 코스닥150레버리지", "229200": "KODEX 코스닥150", "122630": "KODEX 레버리지"}
INDEX = {"001": ("ks", "코스피"), "101": ("kq", "코스닥")}
# 모의 주문기의 상태 말(live/mock.py의 WORD와 같아야 한다 — 시험이 맞대 본다). 주문 모듈을 불러오지 않으려고 따로 둔다.
WORD = {"sending": "보내는 중", "sent": "나감", "part": "일부 체결", "filled": "체결", "cancel": "거둠", "reject": "거절됨", "unknown": "갔는지 모름",
        "miss": "안 들어감", "lost": "안 들어감", "lapsed": "체결 확인 못 함", "none": "팔 것 없음", "skip": "내지 않음"}
MAX_BUYS = 10                                   # live/mock.py LIMIT["max_orders"](시험이 맞대 본다)
HOW = {"now": "바로", "open": "시가 단일가", "close": "종가 단일가"}
LEG = {"day": "낮", "night": "밤", "carry": "어제 못 판 몫", "all": "전부(손실 한도)"}
ALIVE_SEC = 20                                  # 숨 파일이 이보다 오래됐으면 '받고 있지 않음'으로 본다(5초마다 쓴다)
PROC = {"shadow": re.compile(r"(?:^|/)[Pp]ython[\d.]* (?:\S+ )*?-m live\.shadow live(?= |$)(?!.* --test(?: |$))"),
        "mock": re.compile(r"(?:^|/)[Pp]ython[\d.]* (?:\S+ )*?-m live\.mock run(?= |$)")}


def hms(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def sec(t):
    """'09:00:36' · '090036' → 초. 못 읽으면 None."""
    try:
        d = re.sub(r"\D", "", str(t))
        return int(d[:2]) * 3600 + int(d[2:4]) * 60 + int(d[4:6] or 0) if len(d) >= 4 else None
    except ValueError:
        return None


def load(path):
    """JSON 파일 하나. 없거나 쓰는 중이라 깨져 있으면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def name_of(code, _cache={}):
    """종목 이름. 받아 둔 ETF 목록이 있으면 거기서, 없으면 아는 이름, 그것도 없으면 코드."""
    if not _cache:
        _cache.update(NAMES)
        for x in load(os.path.join(ROOT, "collect", "data", "etf", "list.json")) or []:
            if isinstance(x, dict) and x.get("code") and x.get("name"):
                _cache[str(x["code"])] = str(x["name"])
    return _cache.get(code, code)


def procs(run=subprocess.run):
    """{"shadow": 떠 있는가, "mock": 떠 있는가}. 못 읽으면 None. 맥과 리눅스에서 같은 꼴로 나오는 ps를 쓴다(명령줄을 읽기만 한다)."""
    try:
        r = run(["ps", "-A", "-o", "pid=,args="], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return {"shadow": None, "mock": None}
    if r.returncode != 0:
        return {"shadow": None, "mock": None}
    lines = [x.strip().split(" ", 1)[-1] for x in (r.stdout or "").splitlines()]
    return {k: any(rx.search(x) for x in lines) for k, rx in PROC.items()}


class Tail:
    """줄마다 JSON인 파일을 이어 읽는다: 지난번에 읽은 곳 뒤에 붙은, 끝까지 쓰인 줄만. 파일이 바뀌었거나 줄었으면 처음부터."""

    def __init__(self, path):
        self.path, self.pos, self.ino, self.more = path, 0, None, False

    def lines(self, limit=4_000_000):
        try:
            st = os.stat(self.path)
        except OSError:
            self.more = False
            return []
        if st.st_ino != self.ino or st.st_size < self.pos:
            self.pos, self.ino = 0, st.st_ino
        if st.st_size <= self.pos:
            self.more = False
            return []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                buf = f.read(limit)
        except OSError:
            self.more = False
            return []
        end = buf.rfind(b"\n")
        if end < 0:
            if len(buf) >= limit:                                     # 한 줄이 한도보다 길다: 건너뛴다
                self.pos += len(buf)
            self.more = False
            return []
        self.pos += end + 1
        self.more = self.pos < st.st_size
        return buf[:end].split(b"\n")

    def rows(self, limit=4_000_000):
        out = []
        for line in self.lines(limit):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict):
                out.append(r)
        return out


class Prices:
    """받은 원본 기록(live_record_<날>.jsonl)에서 지켜보는 종목의 체결가와 두 지수만 골라 1분 값으로 줄인다. 처음 한 번만 처음부터 읽고 그 뒤로는 이어 읽는다."""

    def __init__(self, path, codes):
        self.tail, self.codes = Tail(path), {c.encode("ascii"): c for c in codes}
        self.bars = {c: {} for c in codes}                            # 종목 → {분(자정부터): 그 분의 마지막 값}
        self.last, self.meta, self.idx, self.v, self.behind = {}, {}, {}, 0, False

    def step(self, limit=8_000_000):
        for line in self.tail.lines(limit):
            stock = b'"0B"' in line and any(c in line for c in self.codes)
            if not stock and b'"0J"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            for d in rec.get("data") or [] if isinstance(rec, dict) else []:
                try:
                    v, item, typ = d["values"], str(d.get("item")), d.get("type")
                    t = sec(v["20"])
                    if t is None:
                        continue
                    if typ == "0B" and item in self.bars:
                        p = abs(int(float(v["10"])))
                        if p <= 0:
                            continue
                        m = t // 60
                        if m not in self.bars[item]:
                            self.v += 1
                        self.bars[item][m] = p
                        self.last[item] = (t, p)
                        meta = self.meta.setdefault(item, {})
                        if v.get("11") not in (None, ""):
                            meta["prev"] = p - int(float(v["11"]))
                        for key, name in (("16", "open"), ("17", "hi"), ("18", "lo")):
                            if v.get(key) not in (None, ""):
                                meta[name] = abs(int(float(v[key])))
                    elif typ == "0J" and item in INDEX:
                        p = abs(float(v["10"]))
                        if p > 0:
                            self.idx[INDEX[item][0]] = {"name": INDEX[item][1], "p": p, "t": hms(t), "pct": float(v["12"]) if v.get("12") not in (None, "") else None}
                except (KeyError, TypeError, ValueError):
                    continue
        self.behind = self.tail.more

    def out(self):
        return {"v": self.v, "codes": {c: dict(self.meta.get(c, {}), name=name_of(c), bars=sorted(b.items())) for c, b in self.bars.items()}}


def what(oid):
    """장부의 주문 이름(20261228:day:buy) → '낮 매수'."""
    p = str(oid).split(":")
    leg, side = (p[1] if len(p) > 2 else "?"), p[-1]
    return "%s %s" % (LEG.get(leg, leg), "매수" if side == "buy" else "매도")


def won(n):
    return format(int(round(n)), ",")


class Board:
    """상황판 하나. tick()이 새로 붙은 기록을 읽어 들이고, state() · px()가 지금의 모습을 낸다. 읽기만 한다."""

    def __init__(self, out=None, clock=time.time, ps=procs):
        self.out, self.clock, self.ps = out or OUT, clock, ps
        self.day, self._ps_at, self._ps, self._last_day_at, self._last_day = None, -1e9, {"shadow": None, "mock": None}, -1e9, None
        self._reset(None)

    # ---- 어느 날을 볼까
    def _has(self, day):
        return any(os.path.exists(os.path.join(self.out, n % day)) for n in ("shadow_%s_live.jsonl", "live_record_%s.jsonl"))

    def _latest(self, today):
        """오늘 기록이 없을 때 볼 날: 실제 날의 판단 기록이 있는 가장 최근 날(없으면 오늘)."""
        if self.clock() - self._last_day_at > 30:
            self._last_day_at = self.clock()
            try:
                days = [m.group(1) for m in (re.match(r"shadow_(\d{8})_live\.jsonl$", n) for n in os.listdir(self.out)) if m and m.group(1) <= today]
            except OSError:
                days = []
            self._last_day = max(days) if days else None
        return self._last_day or today

    def _reset(self, day):
        self.day, self.logs, self.n = day, {}, 0
        self.feed = collections.deque(maxlen=400)
        self.dec = self.early = self.started = self.ended = None
        self.opens, self.idx_open = {}, {}
        self.mtail = Tail(os.path.join(self.out, "mock_%s.jsonl" % day))
        self.ntail = Tail(os.path.join(self.out, "notify.jsonl"))
        self.px_ = Prices(os.path.join(self.out, "live_record_%s.jsonl" % day), self._codes())

    def _codes(self):
        b = load(os.path.join(self.out, "book_live.json")) or {}
        codes = [BOOK.SETUPS[k]["code"] for k in (b.get("acc") or {}) if k in BOOK.SETUPS]
        return codes or [s["code"] for s in BOOK.SETUPS.values()]

    # ---- 읽어 들이기
    def tick(self, budget=0.6):
        now = datetime.datetime.fromtimestamp(self.clock(), KST)
        today = now.strftime("%Y%m%d")
        day = today if self._has(today) else self._latest(today)
        if day != self.day:
            self._reset(day)
        if set(self._codes()) - set(self.px_.bars):                   # 장부에 계좌가 늘었다: 값을 처음부터 다시 줄인다
            self.px_ = Prices(self.px_.tail.path, self._codes())
        try:
            names = sorted(n for n in os.listdir(self.out) if re.match(r"shadow_%s_live(_\d+)?\.jsonl$" % day, n))
        except OSError:
            names = []
        for n in names:
            for r in self.logs.setdefault(n, Tail(os.path.join(self.out, n))).rows():
                self._shadow(r)
        for r in self.mtail.rows():
            self._mock(r)
        date = "%s-%s-%s" % (day[:4], day[4:6], day[6:])
        for r in self.ntail.rows():
            if str(r.get("at", "")).startswith(date):
                self._add(str(r.get("at"))[11:19], "알림", {"crit": "crit", "warn": "warn"}.get(r.get("level"), "info"), "%s: %s" % (r.get("title") or "알림", r.get("msg") or ""))
        t0 = time.monotonic()
        self.px_.step()
        while self.px_.behind and time.monotonic() - t0 < budget:     # 처음 켰을 때 밀린 것을 따라잡는다(한 번에 너무 오래 잡지 않는다)
            self.px_.step()
        if self.clock() - self._ps_at > 5:
            self._ps_at, self._ps = self.clock(), self.ps()

    def _add(self, t, src, level, msg):
        self.n += 1
        self.feed.append({"t": t or "", "src": src, "level": level, "msg": str(msg)[:300], "n": self.n})

    def _shadow(self, r):
        k, t = r.get("kind"), r.get("t") or ""
        if k == "start":
            self.started = True
            self._add(t, "그림자", "info", "그림자 매매 시작")
        elif k == "decision":
            self.dec = {x: r.get(x) for x in ("go", "reason", "pup2", "gz", "a", "g", "latency_s", "failed")}
            self.dec["at"] = t
            word = "판정 못 함" if r.get("failed") else "산다" if r.get("go") else "쉰다"
            self._add(t, "판정", "warn" if r.get("failed") else "buy" if r.get("go") else "info", "오늘의 판정: %s — %s" % (word, r.get("reason") or ""))
        elif k == "early_decision":
            self.early = {"go": r.get("go"), "pup2": r.get("pup2"), "at": t}
        elif k == "open":
            try:
                self.opens[str(r.get("code"))] = float(r["price"])
            except (KeyError, TypeError, ValueError):
                pass
        elif k == "index_open":
            self.idx_open[r.get("name")] = r.get("open")
        elif k == "book_order":
            keep = " · %s주는 밤 몫으로 넘김" % won(r["keep"]) if r.get("keep") else ""
            self._add(t, "장부", "info", "주문할 일: [%s] %s %s주 · %s%s" % (r.get("acc"), r.get("side"), won(r.get("qty") or 0), r.get("how"), keep))
        elif k == "book_fill":
            self._add(t, "장부", "buy" if r.get("side") == "매수" else "sell", "체결(했다면): [%s] %s %s주 @ %s원" % (r.get("acc"), r.get("side"), won(r.get("qty") or 0), won(r.get("px") or 0)))
        elif k == "book_night":
            self._add(t, "판정", "buy" if r.get("go") else "info", "밤 판정: %s — %s" % ("밤에 든다" if r.get("go") else "밤에는 안 든다", r.get("reason") or ""))
        elif k in ("alert", "book_alert", "anomaly", "level_shift", "daily_loss_limit", "emergency_limit"):
            msg = r.get("msg") or r.get("reason") or r.get("why") or {"anomaly": "값 이상", "level_shift": "값이 한 번에 뜀", "daily_loss_limit": "하루 손실 한도에 닿음", "emergency_limit": "비상 한도에 닿음"}.get(k, k)
            self._add(t, "장부" if k == "book_alert" else "그림자", "crit" if k in ("daily_loss_limit", "emergency_limit") else "warn", msg)
        elif k == "market_event" and r.get("type") in ("connected", "disconnected"):
            n = (r.get("values") or {}).get("try")
            self._add(t, "연결", "info" if r["type"] == "connected" else "warn", "키움 실시간 %s%s" % ("연결됨" if r["type"] == "connected" else "끊김", " (%s번째)" % n if n and n != 1 else ""))
        elif k == "end":
            self.ended = True
            self._add(r.get("last") or t, "그림자", "info", "그림자 매매 끝 — 받은 체결 %s건" % won(r.get("ticks") or 0))

    def _mock(self, r):
        ev, t = r.get("ev"), str(r.get("t") or "")[11:19]
        key = str(r.get("id") or "")
        k, _, oid = key.partition("|")
        who = "[%s] %s" % (BOOK.SETUPS.get(k, {}).get("name", k), what(oid)) if oid else ""
        err = str(r.get("err") or r.get("why") or "")[:120]
        if ev == "send":
            self._add(t, "모의", "info", "주문 보냄: %s %s주 · %s%s" % (who, won(r.get("qty") or 0), "지정가 %s원" % won(r["limit"]) if r.get("limit") else "시장가", " (%d번째)" % r["tries"] if (r.get("tries") or 1) > 1 else ""))
        elif ev == "ack":
            self._add(t, "모의", "info", "모의 서버가 받음: %s" % who)
        elif ev == "fill":
            self._add(t, "모의", "buy" if oid.endswith(":buy") else "sell", "모의 체결: %s %s주 @ %s원" % (who, won(r.get("filled") or 0), won(r.get("px") or 0)))
        elif ev == "cancel":
            self._add(t, "모의", "info", "주문 거둠: %s — %s(체결 %s주)" % (who, err, won(r.get("filled") or 0)))
        elif ev in ("reject", "unknown", "miss", "lapsed"):
            self._add(t, "모의", "warn", "%s: %s%s" % ({"reject": "주문 거절됨", "unknown": "주문이 갔는지 모름", "miss": "주문이 안 들어감", "lapsed": "체결 확인 못 함"}[ev], who, " — " + err if err else ""))
        elif ev == "found":
            self._add(t, "모의", "info", "계좌에서 주문을 찾음: %s" % who)
        elif ev in ("skip", "none"):
            self._add(t, "모의", "info", "%s: %s%s" % ("내지 않음" if ev == "skip" else "팔 것 없음", who, " — " + err if err else ""))
        elif ev == "alert":
            self._add(t, "모의", {"crit": "crit", "warn": "warn"}.get(r.get("level"), "info"), r.get("msg") or "")
        elif ev == "error":
            self._add(t, "모의", "warn", "오류(%s): %s" % (r.get("what"), str(r.get("err") or "")[:120]))
        elif ev == "sync":
            self._add(t, "모의", "info", "모의 계좌와 맞댐 — 든 것 %s" % (", ".join("%s %s주" % (name_of(c), won(q)) for c, q in (r.get("pos") or {}).items() if q) or "없음"))
        elif ev == "end":
            self._add(t, "모의", "info", "모의 주문기 끝 — 주문 %s건" % (r.get("orders") or 0))

    # ---- 내보내기
    def px(self):
        return self.px_.out()

    def state(self):
        ts = self.clock()
        now = datetime.datetime.fromtimestamp(ts, KST)
        today, s = now.strftime("%Y%m%d"), now.hour * 3600 + now.minute * 60 + now.second
        day = self.day or today
        book, hb, ms = (load(os.path.join(self.out, n)) for n in ("book_live.json", "heartbeat.json", "mock_state.json"))
        o_t, c_t = PF.hours(today)
        trading = PF.is_trading(today)
        phase = ("off" if not trading else "pre" if s < o_t - 1800 else "auction" if s < o_t else "open" if s < c_t - 600 else "closing" if s < c_t else "after" if s < c_t + 600 else "done")
        flags = {n: os.path.exists(os.path.join(self.out, n)) for n in ("OFF", "STOP", "MOCK_OFF")}

        # 그림자 매매가 살아 있는가
        hb_today = bool(hb) and hb.get("day") == today
        age = round(ts - float(hb["ts"]), 1) if hb_today and isinstance(hb.get("ts"), (int, float)) else None
        alive = age is not None and age < ALIVE_SEC
        sh = {"alive": alive, "age": age, "conn": hb.get("conn") if hb_today else None, "ticks": hb.get("ticks") if hb_today else None, "running": self._ps.get("shadow"),
              "halted": bool(hb.get("halted")) if hb_today else False, "halt_reason": hb.get("halt_reason") if hb_today else None,
              "decider_ok": hb.get("decider_ok") if hb_today else None, "started": bool(self.started), "ended": bool(self.ended)}
        if not trading:
            sh["word"], sh["tone"] = "장이 쉬는 날", "idle"
        elif alive and sh["conn"] == "connected":
            sh["word"], sh["tone"] = "받는 중", "ok"
        elif alive:
            sh["word"], sh["tone"] = "떠 있지만 키움에 붙지 못함", "warn"
        elif self.ended or phase == "done":
            sh["word"], sh["tone"] = ("끝남" if self.started or hb_today else "오늘은 돌지 않았음"), "idle"
        elif phase == "pre" or (phase == "auction" and s < 8 * 3600 + 36 * 60):
            sh["word"], sh["tone"] = "아직 뜨기 전(08:35에 뜬다)", "idle"
        else:
            sh["word"], sh["tone"] = ("멈춤: 숨 파일이 %d초째 그대로" % age if age is not None else "떠 있지 않음"), "crit"

        # 판정
        bday = (book or {}).get("day")
        bdec = (book or {}).get("decision") if bday == day else None
        dec = dict(self.dec) if self.dec else ({"go": bdec.get("go"), "reason": bdec.get("reason"), "failed": bdec.get("failed"), "at": hms(bdec["at"]) if bdec.get("at") is not None else None} if bdec else None)
        night = (book or {}).get("night") if bday == day else None
        if night:
            night = {"go": night.get("go"), "why": night.get("why") or night.get("reason"), "at": hms(night["at"]) if isinstance(night.get("at"), (int, float)) else None}

        # 계좌
        accs, held_any, sold_today, warn = [], False, False, []
        mday = (ms or {}).get("day")
        m_on = bool(ms) and mday == bday
        for k, a in ((book or {}).get("acc") or {}).items():
            try:
                accs.append(self._acc(k, a, book, ms if m_on else None, day))
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:   # 꼴이 다른 계좌 하나 때문에 화면 전체가 죽지 않게
                accs.append({"k": k, "name": BOOK.SETUPS.get(k, {}).get("name", k), "error": type(e).__name__})
        for a in accs:
            held_any = held_any or bool(a.get("legs"))
            sold_today = sold_today or bool(a.get("trades"))
            if a.get("mock") and a["mock"]["diff"] > 0:
                warn.append("%s: 모의 계좌에 장부보다 %s주 더 있음" % (a["name"], won(a["mock"]["diff"])))
            if a.get("halted"):
                warn.append("%s: 하루 손실 한도에 닿아 오늘은 새로 사지 않음" % a["name"])
        if flags["STOP"]:
            warn.append("STOP 파일이 있음 — 새로 사지 않는다(파는 일은 그대로)")
        if flags["MOCK_OFF"]:
            warn.append("MOCK_OFF 파일이 있음 — 모의 주문기가 매수도 매도도 새로 내지 않는다")
        if flags["OFF"]:
            warn.append("OFF 파일이 있음 — 그림자 매매를 띄우지 않는 날")
        if sh["halted"]:
            warn.append("그림자 매매의 멈춤이 걸림: %s" % (sh["halt_reason"] or ""))
        if sh["tone"] == "crit":
            warn.append("그림자 매매: %s" % sh["word"])

        # 한 줄 답
        day_won = sum(a.get("day_won") or 0 for a in accs)
        both = " (장부의 계좌 %d개 합)" % len(accs) if len(accs) > 1 else ""
        if not trading and day == today:
            head = {"word": "쉬는 날", "tone": "idle", "sub": "오늘은 장이 열리지 않는다"}
        elif day != today:
            head = {"word": "지난 기록", "tone": "idle", "sub": "오늘 기록이 아직 없어 %s월 %s일의 마지막 모습을 보여 준다" % (int(day[4:6]), int(day[6:]))}
        elif dec is None:
            late = trading and s > o_t + 120 and phase in ("open", "closing")
            head = {"word": "판정 기다리는 중" if not late else "판정이 아직 없음", "tone": "warn" if late else "wait",
                    "sub": "장이 열리고 네 시가가 찍히면 1초 안에 판정한다" if not late else "9시 2분이 지났는데 판정이 없다 — 그림자 매매의 상태를 본다"}
        elif dec.get("failed"):
            head = {"word": "판정 못 함", "tone": "warn", "sub": "오늘은 쉰다 — %s" % (dec.get("reason") or "")}
        elif held_any:
            head = {"word": "들고 있음", "tone": "buy", "sub": "지금까지 %s%s원%s" % ("+" if day_won >= 0 else "−", won(abs(day_won)), both)}
        elif dec.get("go") and sold_today:
            head = {"word": "팔았음", "tone": "done", "sub": "오늘 %s%s원으로 끝남%s" % ("+" if day_won >= 0 else "−", won(abs(day_won)), both)}
        elif dec.get("go"):
            head = {"word": "산다", "tone": "buy", "sub": dec.get("reason") or ""}
        else:
            head = {"word": "쉰다", "tone": "rest", "sub": dec.get("reason") or ""}
        if night and night.get("go") and not held_any and head["tone"] in ("rest", "done"):
            head["sub"] += " · 밤에는 든다"

        last = {}
        for c, (t, p) in self.px_.last.items():
            m = self.px_.meta.get(c, {})
            last[c] = {"p": p, "t": hms(t), "prev": m.get("prev"), "open": m.get("open") or self.opens.get(c)}
        feed = sorted(self.feed, key=lambda e: (e["t"], e["n"]), reverse=True)[:80]
        return {"now": now.strftime("%Y-%m-%d %H:%M:%S"), "today": today, "day": day, "book_day": bday, "trading": trading, "phase": phase,
                "hours": [o_t // 60, c_t // 60], "head": head, "warn": warn, "shadow": sh, "decision": dec, "early": self.early, "night": night,
                "acc": accs, "mock": {"has": bool(ms), "day": mday, "on": m_on, "running": self._ps.get("mock"), "max_buys": MAX_BUYS,
                                      "stray": bool((ms or {}).get("stray")) if m_on else False},
                "flags": flags, "index": dict(self.px_.idx), "last": last, "pxv": self.px_.v, "feed": feed, "limit_pct": BOOK.LIMIT["day_loss_pct"]}

    def _acc(self, k, a, book, ms, day):
        setup = BOOK.SETUPS.get(k, {})
        code = setup.get("code")
        tick = self.px_.last.get(code)
        px = tick[1] if tick and book.get("day") == self.day else None
        legs, value = [], 0.0
        for n, g in (a.get("legs") or {}).items():
            p = px or g.get("mark") or g["buy"]
            value += g["qty"] * p
            cost = g["qty"] * g["buy"] * (1 + FEE)
            gain = g["qty"] * p * (1 - FEE) - cost
            legs.append({"leg": LEG.get(n, n), "qty": g["qty"], "buy": round(g["buy"], 2), "px": p, "won": round(gain), "pct": round(gain / cost * 100, 2) if cost else 0.0, "since": g.get("day")})
        eq = a["cash"] + a.get("keep", 0) + value
        eq0, cap = a.get("eq0") or book.get("cap") or eq, book.get("cap") or a.get("eq0") or eq
        mo = {key.split("|", 1)[1]: r for key, r in ((ms or {}).get("orders") or {}).items() if key.startswith(k + "|")}
        orders = []
        for oid, o in sorted((a.get("orders") or {}).items(), key=lambda x: x[1].get("at", 0)):
            row = {"id": oid, "what": what(oid), "side": o.get("side"), "qty": o.get("qty"), "how": HOW.get(o.get("how"), o.get("how")), "st": o.get("st"),
                   "px": o.get("px"), "filled": o.get("filled"), "at": hms(o["at"]) if o.get("at") is not None else None, "t": hms(o["t"]) if o.get("t") is not None else None,
                   "why": o.get("why"), "keep": o.get("keep")}
            r = mo.pop(oid, None)
            if r:
                row["mock"] = self._mrow(r, o)
            orders.append(row)
        for oid, r in mo.items():                                     # 장부의 오늘 주문에 없는 모의 주문(장부에 없는 든 것을 판 것 등)
            orders.append({"id": oid, "what": what(oid) if ":" in oid else oid, "side": r.get("side"), "only_mock": True, "mock": self._mrow(r, {})})
        trades = [{"leg": LEG.get(t.get("leg"), t.get("leg")), "qty": t.get("qty"), "buy": t.get("buy"), "sell": t.get("sell"), "won": t.get("won"), "pct": t.get("pct"), "in": t.get("in")}
                  for t in a.get("trades") or [] if t.get("out") == book.get("day")]
        out = {"k": k, "name": setup.get("name", k), "code": code, "cname": name_of(code) if code else "", "eq": round(eq), "eq0": round(eq0), "cap": round(cap),
               "day_won": round(eq - eq0), "day_pct": round((eq / eq0 - 1) * 100, 3) if eq0 else 0.0, "total_pct": round((eq / cap - 1) * 100, 3) if cap else 0.0,
               "cash": round(a["cash"]), "keep": round(a.get("keep", 0)), "low": a.get("low"), "halted": a.get("halted"), "legs": legs, "orders": orders, "trades": trades,
               "days": [[d, e, p] for d, e, p in (a.get("eq") or [])[-30:]], "n_trades": len(a.get("trades") or []),
               "won_trades": sum(1 for t in a.get("trades") or [] if (t.get("won") or 0) > 0)}
        if ms is not None:
            held = sum(g["qty"] for g in (a.get("legs") or {}).values())
            pos = int((ms.get("pos") or {}).get(code, 0) or 0)
            out["mock"] = {"pos": pos, "book": held, "diff": pos - held, "buys": int((ms.get("n") or {}).get(k, 0) or 0), "flow": round((ms.get("flow") or {}).get(k, 0) or 0),
                           "synced": bool(ms.get("synced"))}
        return out

    @staticmethod
    def _mrow(r, o):
        row = {"st": r.get("st"), "word": WORD.get(r.get("st"), r.get("st")), "qty": r.get("qty"), "filled": r.get("filled", 0), "px": r.get("px"), "limit": r.get("limit"),
               "tries": r.get("tries", 1), "why": str(r.get("why") or "")[:160] or None}
        if r.get("px") and o.get("px"):
            row["gap"] = round((r["px"] / o["px"] - 1) * 100 * (1 if r.get("side") == "buy" else -1), 3) + 0.0   # + 는 장부보다 불리
        return row
