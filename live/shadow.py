#!/usr/bin/env python3
"""그림자 매매(주문 없음, §4-46): 날 골라 시가 → 종가 규칙(sim.rethink 새 기본 B)을 장중 실제 체결로 '샀다면'만 기록하고 시뮬레이션과 맞댄다.

이 프로그램은 주문 API(kt10000 ~ kt10003 등)를 부르지 않는다. 주문 자리에는 '가상 주문' 기록만 남긴다.
키 · 키 파일을 읽지 않는다(실시간 모드에서만 공식 SDK가 OS 자격 증명 저장소의 키를 스스로 쓴다). 계좌 정보는 쓰지도 기록하지도 않는다.

하루의 흐름(live)
  08:35  sim.fastpup --prepare(오를 가능성의 모델 다섯을 미리 배움, 약 10초). live/run_shadow.sh가 한다.
  08:50  키움 실시간에 붙는다: 0B 체결(판단 두 종목 + 가상으로 살 종목), 0J 업종지수(코스피 001 · 코스닥 101), 0s 장 운영, 1h VI. 끊기면 다시 붙는다.
  09:00  두 ETF의 첫 체결(시가 단일가)과 두 지수의 시가가 오면 1초 판정 서버(sim.fastpup --serve)에 넣어 오늘의 판정(go_b)을 낸다.
         지수 시가가 8초 안에 안 오면 네이버 공개 시세에서 한 번 받는다. 그래도 없으면 판정하지 않는다(그날은 쉰다).
         판정 시각 = 판정이 나온 실제 시각.
  가상 매수: 판정 뒤 첫 체결이 있는 1초 동안의 가장 높은 값(최우선 매도호가가 있으면 그 값). 넣는 돈 = 자금 × 계좌 비율 × 출렁임 비중.
         판정과 상관없이 9:01 · 9:05에 샀다면의 값(매도호가)도 남긴다(§4-46: 9시 5분에 사기는 아직 약함, 새 날로 지켜봄).
  장중: 값 이상 · 끊김 · 비상 한도를 기록만 한다(주문이 없으므로 막을 것도 없다).
  15:00  장 끝 20분 들기 후보(live/theme_eod.json, 37개)의 체결을 더 받는다. 15:10에 샀다면의 매도호가 · 호가 간격과 종가 단일가를 남긴다.
  15:30  종가 단일가 = 가상 매도. 15:40에 끝내고 요약을 쓴다. 시뮬레이션(시가 + 늦게 사는 비용 → 종가 − 수수료)과의 차이를 낸다.
  장 뒤  ./daily.sh가 reconcile로 받아 둔 원본을 다시 흘려 넣어, 일봉 · 저장된 판단 값(study_dayup)과 맞댄다.

명령
  uvx --from kwcli python -m live.shadow live                        실시간(장중). live/run_shadow.sh가 평일 08:35에 띄운다
  uvx --from kwcli python -m live.shadow live --until 091000         시험: 이 시각까지만
  python3 -m live.shadow reconcile --day 20261221                    장 뒤: 그날 원본을 다시 흘려 넣어 일봉 · 저장된 판단과 맞대기
  python3 -m live.shadow replay --day 20261215                       받아 둔 틱 파일로 하루(판정은 저장된 값, --latency 초 늦게)
  python3 -m live.shadow replay --day 20261215 --decider fast        같은 날을 1초 판정 서버로(지수 시가는 네이버 일봉)
  python3 -m live.shadow replay-all                                  틱 파일이 있는 모든 날 + 요약
  python3 -m live.shadow replay --day 20261215 --drop 103000-104000 --spike 113000:5   끊김 · 값 튐을 일부러 넣어 멈춤 장치 시험
기록(collect/data/shadow/, 저장소에 올리지 않음): live_record_<날>.jsonl(받은 원본 그대로), shadow_<날>_live.jsonl(모든 판단 · 가상 주문 · 경보,
  줄마다 앞 줄의 해시를 담아 고쳐 쓰면 드러난다), summary_<날>_live.json(요약).
"""
import argparse
import asyncio
import csv
import hashlib
import heapq
import json
import math
import os
import shutil
import statistics as stt
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sim import recal as RC          # noqa: E402  slip, FEE2
from sim import rethink as RT        # noqa: E402  go_b, load_plan, vol_weights

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "shadow")
UV = shutil.which("uv") or "/opt/homebrew/bin/uv"
FEE_SIDE = 0.015                     # % 매수 · 매도 각각. 왕복 0.03% = RC.FEE2
DECIDE = ("233740", "122630")        # 판정에 시가가 필요한 두 종목
INDEX = {"101": "kq", "001": "ks"}   # 0J 업종지수: 코스닥 101, 코스피 001
NAMES = {"233740": "KODEX 코스닥150레버리지", "122630": "KODEX 레버리지", "233160": "TIGER 코스닥150 레버리지",
         "229200": "KODEX 코스닥150", "091160": "KODEX 반도체", "069500": "KODEX 200"}
INVERSE = {"114800", "252670", "251340"}   # 날 골라 사기에서는 인버스를 다루지 않는다(절대 규칙)
TARGETS = "233740:1.0,229200:0.7"         # 가상으로 살 종목:계좌 비율(일반 계좌 코스닥150레버리지 100% / 퇴직연금 KODEX 코스닥150 70%)
THEME = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_eod.json"), encoding="utf-8"))

GUARD_DEFAULT = {
    "capital_krw": 10_000_000,       # 가상 자금(종목마다 따로 계좌로 본다)
    "daily_loss_limit_pct": 8.0,     # 하루 최대 손실(가상 계좌 대비, 평가손 포함). 닿으면 기록(주문이라면 전량 정리 + 그날 끝)
    "position_stop_pct": 12.0,       # 산 값보다 이만큼 빠지면 비상 정리 자리로 기록(규칙에는 없음)
    "consec_loss_stop": 5,           # 산 날이 연속 N번 손실이면 기록(주문이라면 멈추고 사용자 승인을 기다림)
    "max_orders_per_day": 6,         # 하루 가상 주문 건수 상한
    "buy_window_min": 10,            # 시가 뒤 이 분 안에서만 산다(놓치면 그날은 쉰다)
    "stale_sec": 10,                 # 주문 직전 마지막 체결이 이보다 오래되면 주문하지 않는다
    "gap_warn_sec": 60,              # 연속매매 중 체결이 이만큼 없으면 경고
    "gap_stop_sec": 180,             # 이만큼 없으면 새 주문 금지(멈춤)
    "jump_pct": 3.0,                 # 연속매매 중 직전 체결보다 이만큼 넘게 튀면 값 이상
    "kill_file": "STOP",             # collect/data/shadow/에 이 파일이 있으면 새 가상 매수 금지
    "idx_wait_sec": 8,               # 두 ETF 시가 뒤 지수 시가를 기다리는 초(넘으면 네이버에서 받는다)
}


# ---------------------------------------------------------------- 공통
def sec(hhmmss):
    s = str(hhmmss).zfill(6)
    return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])


def hms(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def now_sec():
    t = time.localtime()
    return t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec + (time.time() % 1)


def tick_size(p):
    return 5 if p >= 2000 else 1     # ETF 호가 단위


def daily_of(code):
    """{날짜: (시, 고, 저, 종)} — collect/data/long/ 우선, 없으면 collect/data/etf/(네이버 일봉)."""
    for path in (os.path.join(DATA, "long", code + ".csv"), os.path.join(DATA, "etf", code + ".csv")):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}
    return {}


def vol5_before(D, day):
    ks = sorted(q for q in D if q < day)[-5:]
    return stt.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in ks) if len(ks) == 5 else None


def naver_index_open(day, name):
    """네이버 공개 시세의 그날 지수 시가(kq 코스닥 · ks 코스피). 없으면 None."""
    path = {"kq": "KOSDAQ", "ks": "KOSPI"}[name]
    url = "https://api.stock.naver.com/chart/domestic/index/%s/day?startDateTime=%s0000&endDateTime=%s2359" % (path, day, day)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=4) as r:
            rows = json.loads(r.read().decode())
        for x in rows:
            if x.get("localDate") == day and x.get("openPrice"):
                return float(x["openPrice"])
    except Exception:
        return None
    return None


class Tick:
    __slots__ = ("code", "t", "price", "qty", "ask", "bid", "sess", "op")

    def __init__(self, code, t, price, qty, ask=None, bid=None, sess=None, op=None):
        self.code, self.t, self.price, self.qty, self.ask, self.bid, self.sess, self.op = code, t, price, qty, ask, bid, sess, op


def _num(v):
    try:
        return abs(float(str(v).replace("+", "").replace(" ", "")))
    except ValueError:
        return None


# ---------------------------------------------------------------- 시세 흐름
def ticks_from_csv(day, codes):
    """받아 둔 틱 파일(kiwoom_ticks_<종목>_<날>.csv: time, price, qty)을 시각 순서로 합친다. 같은 초 안의 순서는 파일 순서."""
    def one(code, k):
        path = os.path.join(DATA, "kiwoom_ticks_%s_%s.csv" % (code, day))
        if not os.path.exists(path):
            return
        with open(path, encoding="utf-8") as f:
            for n, r in enumerate(csv.DictReader(f)):
                yield (sec(r["time"]), k, n, Tick(code, sec(r["time"]), float(r["price"]), int(r["qty"])))
    for _, _, _, tk in heapq.merge(*[one(c, k) for k, c in enumerate(codes)]):
        yield tk


def parse_real(msg, want):
    """SDK 원본 메시지 하나 → Tick(0B) · ("index", 이름, 초, 값, 시가)(0J) · ("event", 종류, 값)(0s · 1h)의 목록."""
    out = []
    if not isinstance(msg, dict) or str(msg.get("trnm", "")).upper() != "REAL":
        return out
    for e in msg.get("data") or []:
        v, ty, item = e.get("values") or {}, e.get("type"), e.get("item")
        t_ok = str(v.get("20") or "").isdigit()          # 장 끝에는 시각 자리에 "장마감"이 온다(2026-12-21 지수 0J)
        if ty == "0B" and t_ok and item in want and _num(v.get("10")) is not None:
            out.append(Tick(item, sec(v["20"]), _num(v.get("10")), int(_num(v.get("15")) or 0), _num(v.get("27")), _num(v.get("28")), v.get("290"), _num(v.get("16"))))
        elif ty == "0J" and item in INDEX and t_ok:
            out.append(("index", INDEX[item], sec(v["20"]), _num(v.get("10")), _num(v.get("16"))))
        elif ty == "0s" or (ty == "1h" and str(v.get("9001") or item or "").split("_")[0] in want):   # VI는 우리 종목만(서버가 다른 종목 것도 보낸다)
            out.append(("event", ty, v))
    return out


def ticks_from_live(path, codes):
    """실시간 기록(jsonl). CLI 형식({"data":[{"type":"0B","code","data":{체결시간, 현재가, …}}]})과 SDK 원본 형식을 모두 읽는다."""
    want = set(codes)
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if str(o.get("trnm", "")).upper() == "REAL":
                for x in parse_real(o, want):
                    yield x
                continue
            for e in o.get("data") or []:
                d = e.get("data")
                if e.get("type") != "0B" or not d or e.get("code") not in want:
                    continue
                t, p = d.get("체결시간"), d.get("현재가")
                if t and _num(p) is not None:
                    yield Tick(e["code"], sec(t), _num(p), int(_num(d.get("거래량")) or 0), _num(d.get("(최우선)매도호가")), _num(d.get("(최우선)매수호가")), d.get("장구분"))


async def live_source(codes, watch, mode, record_path, stop_s, notes):
    """실시간 시세만 받는다(주문 없음). 받은 원본은 record_path에 그대로 덧붙인다. 끊기면 다시 붙는다(간격을 늘려 가며).
    키 하나에 실시간 연결 하나다. 이 프로그램을 돌리는 동안 다른 `kiwoomcli … streams`를 띄우면 서버가 먼저 연결을 끊는다."""
    from kiwoom import get_ws_client                        # 공식 SDK(uvx --from kwcli). 키는 SDK가 OS 자격 증명 저장소에서 읽는다
    from kiwoom.realtime.packets import build_reg_packet
    want = set(codes) | set(watch)
    tries = 0
    with open(record_path, "a", encoding="utf-8") as rec:
        while now_sec() < stop_s:
            ws = None
            try:
                ws = get_ws_client(mode or None)                     # 비우면 kiwoomcli setup으로 등록한 기본 계좌(수집기와 같다)
                await ws.connect(api_url="/api/dostk/websocket")
                for pk in (build_reg_packet(list(codes), ["0B"], group_no="1", refresh="1"), build_reg_packet(list(INDEX), ["0J"], group_no="2", refresh="1"),
                           build_reg_packet([""], ["0s"], group_no="3", refresh="1"), build_reg_packet(list(DECIDE), ["1h"], group_no="4", refresh="1")):
                    await ws.send(pk)
                yield ("event", "connected", {"try": tries, "at": hms(now_sec())})
                watch_sent = False
                while now_sec() < stop_s:
                    if watch and not watch_sent and now_sec() >= sec("150000"):
                        await ws.send(build_reg_packet(list(watch), ["0B"], group_no="5", refresh="1"))
                        watch_sent = True
                        yield ("event", "watch_registered", {"n": len(watch), "at": hms(now_sec())})
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=5)
                    except asyncio.TimeoutError:
                        yield ("idle", now_sec())
                        continue
                    rec.write(json.dumps(msg, ensure_ascii=False) + "\n")
                    rec.flush()
                    if isinstance(msg, dict) and str(msg.get("trnm", "")).upper() == "REG" and str(msg.get("return_code", "0")) not in ("0", "None"):
                        yield ("event", "reg_error", {"code": msg.get("return_code"), "msg": msg.get("return_msg")})
                    for x in parse_real(msg, want):
                        yield x
                    yield ("idle", now_sec())
                tries = 0
            except asyncio.CancelledError:
                raise
            except Exception as e:                               # 끊김 · 로그인 실패 · IP 오류 등 → 기록하고 다시 붙는다
                tries += 1
                notes.append("%s 연결 문제 %d번째: %s: %s" % (hms(now_sec()), tries, type(e).__name__, str(e)[:160]))
                yield ("event", "disconnected", {"try": tries, "error": "%s: %s" % (type(e).__name__, str(e)[:160])})
                await asyncio.sleep(min(60, 5 * tries))
            finally:
                if ws is not None:
                    try:
                        await ws.close()
                    except Exception:
                        pass


# ---------------------------------------------------------------- 기록(고쳐 쓰면 드러나는 jsonl)
class Log:
    def __init__(self, path, unique=False):
        if unique and os.path.exists(path):                       # 실시간: 같은 날 다시 켜면 덮어쓰지 않고 새 파일
            root, ext = os.path.splitext(path)
            path = "%s_%s%s" % (root, time.strftime("%H%M%S"), ext)
        self.path, self.seq, self.prev = path, 0, "0" * 16
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, "w", encoding="utf-8")
        self.rows = []
        self.echo = False

    def w(self, t, kind, **kw):
        self.seq += 1
        rec = {"seq": self.seq, "t": hms(t) if t is not None else None, "kind": kind, **kw, "prev": self.prev}
        line = json.dumps(rec, ensure_ascii=False)
        self.prev = hashlib.sha256(line.encode()).hexdigest()[:16]
        self.f.write(line + "\n")
        self.f.flush()
        self.rows.append(rec)
        if self.echo and kind not in ("gap",):
            print("[%s] %s %s" % (rec["t"] or "--:--:--", kind, json.dumps({k: v for k, v in kw.items() if k not in ("guard", "rows")}, ensure_ascii=False)[:300]), flush=True)
        return rec

    def close(self):
        self.f.close()


def verify_log(path):
    """줄마다 prev가 앞 줄의 해시와 맞는지. 맞으면 True."""
    prev = "0" * 16
    with open(path, encoding="utf-8") as f:
        for line in f:
            if json.loads(line)["prev"] != prev:
                return False
            prev = hashlib.sha256(line.rstrip("\n").encode()).hexdigest()[:16]
    return True


# ---------------------------------------------------------------- 판정
class Decider:
    """stored: collect/data/pup_233740.json의 그날 값(study_dayup.py가 그날 시가로 계산해 둔 값). fast: 1초 판정 서버(sim.fastpup --serve)."""

    def __init__(self, mode="stored", latency=0, day=None):
        self.mode, self.latency = mode, latency
        self.P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
        self.plan = RT.load_plan(DATA)
        self.D = {c: daily_of(c) for c in DECIDE}
        self.proc, self.ready = None, None
        if mode == "fast":
            self._start(day)

    def _start(self, day):
        pkl = os.path.join(OUT, "fastpup_%s.pkl" % day)
        env = dict(os.environ, PYTHONPATH=ROOT)
        base = [UV, "run", "--quiet", "--with", "numpy", "--with", "scikit-learn", "python", "-m", "sim.fastpup"]
        if not os.path.exists(pkl):
            subprocess.run(base + ["--prepare", "--day", day], cwd=ROOT, env=env, timeout=600, capture_output=True, text=True)
        self.proc = subprocess.Popen(base + ["--serve", pkl], cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        line = self.proc.stdout.readline()
        try:
            self.ready = json.loads(line)
        except ValueError:
            self.ready = {"ready": False, "error": (line or "판정 서버가 응답하지 않음")[:200]}

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()

    def _fast(self, day, opens4):
        if not self.proc or not (self.ready or {}).get("ready"):
            return None, (self.ready or {}).get("error", "판정 서버 없음")
        self.proc.stdin.write(json.dumps({"day": day, "opens": opens4}) + "\n")
        self.proc.stdin.flush()
        p = json.loads(self.proc.stdout.readline())
        return (p, None) if p.get("pup2") is not None else (None, p.get("why"))

    def decide(self, day, opens, idx=None):
        """opens: {종목: (시각 초, 시가)}, idx: {"kq", "ks"} 지수 시가(fast). → 판정 사전."""
        prm = self.plan.get(day[:4])
        res = {"day": day, "go": False, "pup2": None, "gz": None, "a": prm and prm["a"], "g": prm and prm["g"], "source": self.mode, "checks": []}
        if self.mode == "fast":
            t0 = time.perf_counter()
            p, why = self._fast(day, {DECIDE[0]: opens[DECIDE[0]][1], DECIDE[1]: opens[DECIDE[1]][1], "kq": (idx or {}).get("kq"), "ks": (idx or {}).get("ks")})
            res["took_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            res["idx_open"] = idx
            if p is None:
                res["reason"] = "판정 서버가 값을 못 냄(%s) → 쉰다" % why
                return res
            res["fast"] = p
        else:
            p = self.P.get(day)
            if p is None or p.get("pup2") is None:
                res["reason"] = "판단 값이 없음(오를 가능성을 계산하지 못함) → 쉰다"
                return res
            for c in DECIDE:                                # 시세 흐름의 시가로 간격을 다시 계산해 판단 파일과 맞대기
                prev = sorted(q for q in self.D[c] if q < day)
                if c not in opens or not prev:
                    continue
                g_stream = math.log(opens[c][1] / self.D[c][prev[-1]][3]) * 100
                g_file = p["gap"] if c == "233740" else p.get("gap_other")
                ok = g_file is not None and abs(g_stream - g_file) <= 0.05
                res["checks"].append({"code": c, "gap_stream": round(g_stream, 3), "gap_file": g_file, "ok": ok})
            if not all(x["ok"] for x in res["checks"]):
                res["reason"] = "시세 흐름의 시가와 판단 파일의 간격이 다름 → 판정 보류(쉰다)"
                return res
        if prm is None:
            res["reason"] = "그해의 기준(rethink.json)이 없음 → 쉰다"
            return res
        gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
        res.update(pup2=p["pup2"], gz=round(gz, 3), gap=p.get("gap"), vol5=p.get("vol5"))
        res["go"] = RT.go_b(p, prm)
        res["reason"] = ("오를 가능성 %.3f ≥ %.2f" % (p["pup2"], prm["a"]) if p["pup2"] >= prm["a"] else
                         "간격 %.2f × 하루 폭 ≥ %.2f" % (gz, prm["g"]) if gz >= prm["g"] else
                         "오를 가능성 %.3f < %.2f, 간격 %.2f < %.2f" % (p["pup2"], prm["a"], gz, prm["g"]))
        return res


# ---------------------------------------------------------------- 위험 관리(주문 대신 '허용 / 막음'만 기록)
class Guard:
    def __init__(self, cfg):
        self.c = dict(GUARD_DEFAULT, **(cfg or {}))
        self.consec_loss = 0
        self.paused = False

    def new_day(self):
        self.orders, self.halted, self.halt_reason = 0, False, None

    def kill_switch(self):
        return os.path.exists(os.path.join(OUT, self.c["kill_file"]))

    def halt(self, why):
        if not self.halted:
            self.halted, self.halt_reason = True, why

    def check_order(self, side, code, qty, now, last_tick_t):
        """가상 주문을 낼 수 있는지. → (허용, [막은 까닭])"""
        why = []
        if self.kill_switch():
            why.append("멈춤 파일(STOP)이 있음")
        if side == "buy":
            if self.paused:
                why.append("연속 손실 %d번 → 사용자 승인 전까지 멈춤" % self.c["consec_loss_stop"])
            if self.halted:
                why.append("그날 멈춤: " + str(self.halt_reason))
            if code in INVERSE:
                why.append("인버스는 다루지 않음")
            if qty <= 0:
                why.append("수량 0")
        if self.orders >= self.c["max_orders_per_day"]:
            why.append("하루 주문 건수 %d 초과" % self.c["max_orders_per_day"])
        if last_tick_t is None or now - last_tick_t > self.c["stale_sec"]:
            why.append("마지막 체결이 %s초 전(%d초 넘음)" % ("?" if last_tick_t is None else round(now - last_tick_t), self.c["stale_sec"]))
        ok = not why or (side == "sell" and all("멈춤" in w or "주문 건수" in w for w in why))   # 파는 주문(정리)은 멈춤 중에도 허용
        if ok:
            self.orders += 1
        return ok, why

    def end_day(self, bought, pnl_krw):
        if not bought:
            return
        self.consec_loss = self.consec_loss + 1 if pnl_krw < 0 else 0
        if self.consec_loss >= self.c["consec_loss_stop"]:
            self.paused = True


# ---------------------------------------------------------------- 하루 그림자 매매
class ShadowDay:
    def __init__(self, day, targets, watch, decider, guard, log, inject=None, live=False):
        self.day, self.targets, self.watch, self.dec, self.g, self.log, self.live = day, list(targets), list(watch), decider, guard, log, live
        self.frac = dict(targets)
        self.tcodes = [c for c, _ in targets]
        self.inject = inject or {}
        self.codes = list(dict.fromkeys(list(DECIDE) + self.tcodes))
        self.D = {c: daily_of(c) for c in self.codes}
        self.opens, self.open_wall, self.last, self.lastp = {}, {}, {}, {}
        self.idx = {}
        self.first_t, self.off = None, 0
        self.decision, self.t_dec = None, None
        self.pos, self.window, self.closing = {}, {}, {}
        self.alt = {"0901": {}, "0905": {}}
        self.theme_buy = {}
        self.anom, self.gaps, self.sess_seen = [], [], set()
        self.stop_hit = {}
        self.vwap = {}
        self.n = 0
        self.naver_tried = False
        self.g.new_day()
        log.w(None, "start", day=day, targets=self.targets, watch_n=len(self.watch), guard=self.g.c, latency_s=decider.latency, mode=decider.mode,
              decider_ready=decider.ready, note="주문 API를 부르지 않는다. 가상 주문만 기록한다.")

    def cont_end(self):
        return sec("152000") + self.off

    def close_start(self):
        return sec("152000") + self.off

    def feed(self, tk):
        if isinstance(tk, tuple):
            if tk[0] == "event":
                self.log.w(now_sec() if self.live else None, "market_event", type=tk[1], values=tk[2])
            elif tk[0] == "index":
                _, name, t, price, op = tk
                if name not in self.idx and op and t >= sec("090000"):
                    self.idx[name] = op
                    self.log.w(t, "index_open", name=name, open=op, now=price, source="0J")
            elif tk[0] == "idle":
                self._try_decide(tk[1])
            return
        c, t = tk.code, tk.t
        if tk.sess is not None:
            self.sess_seen.add(str(tk.sess))
        if t < sec("090000"):                                     # 장 전 체결(시간외 등)은 시가로 쓰지 않는다
            return
        for a, b in self.inject.get("drop", []):
            if a <= t <= b:
                return
        if self.inject.get("spike") and t >= self.inject["spike"][0] and not self.inject.get("_spiked") and c == self.codes[0] and self.opens.get(c):
            tk = Tick(c, t, tk.price * (1 + self.inject["spike"][1] / 100), tk.qty, tk.ask, tk.bid)
            self.inject["_spiked"] = True
        self.n += 1
        if c in self.watch and c not in self.codes:
            self._watch(tk)
            return
        if self.first_t is None:
            self.first_t = t
            self.off = 3600 if t >= sec("095500") else 0
            if t > sec("090500") + self.off:
                self.log.w(t, "late_start", msg="첫 체결이 %s — 장 시작 단일가를 받지 못했다. 체결 기록의 시가 칸(16)으로 판정만 하고, 시가 뒤 %d분이 지났으면 사지 않는다." % (hms(t), self.g.c["buy_window_min"]))
        if tk.price is None or tk.price <= 0 or tk.qty < 0:
            self.anom.append((t, c, "값 0 이하"))
            self.log.w(t, "anomaly", code=c, msg="값 0 이하", price=tk.price)
            return
        if c in self.last and t < self.last[c]:
            self.anom.append((t, c, "시각 거꾸로"))
            self.log.w(t, "anomaly", code=c, msg="시각이 거꾸로 감", prev=hms(self.last[c]))
        if c in self.lastp and self.opens.get(c) and t < self.cont_end():
            j = abs(tk.price / self.lastp[c] - 1) * 100
            if j > self.g.c["jump_pct"]:
                self.anom.append((t, c, "값 튐 %.1f%%" % j))
                if sum(1 for x in self.anom if x[1] == c) <= 5:
                    self.log.w(t, "anomaly", code=c, msg="직전 체결보다 %.1f%% 튐 → 새 주문 금지" % j, price=tk.price, prev=self.lastp[c])
                self.g.halt("값 튐 %s %s" % (c, hms(t)))
                return
        if c in self.last and self.opens.get(c) and t < self.cont_end() and c in DECIDE:   # 15:20 ~ 15:30 마감 단일가의 빈 시간은 끊김이 아니다
            gap = t - self.last[c]
            if gap >= self.g.c["gap_warn_sec"]:
                self.gaps.append((self.last[c], t, c))
                stop = gap >= self.g.c["gap_stop_sec"]
                self.log.w(t, "gap", code=c, frm=hms(self.last[c]), sec=gap, stop=stop,
                           msg=("체결이 %d초 끊김 → 새 주문 금지" % gap) if stop else ("체결이 %d초 끊김(경고)" % gap))
                if stop:
                    self.g.halt("체결 %d초 끊김 %s" % (gap, c))
        self.last[c], self.lastp[c] = t, tk.price
        if c not in self.opens and self.first_t is not None and self.first_t <= sec("090500") + self.off:
            self.opens[c] = (t, tk.price)
            self.open_wall[c] = now_sec() if self.live else t
            self.log.w(t, "open", code=c, price=tk.price, qty=tk.qty)
        elif c not in self.opens and tk.op:                        # 늦게 붙은 날: 체결 기록의 시가 칸으로(판정 시각은 붙은 뒤라 사지는 못한다)
            self.opens[c] = (sec("090000") + self.off, tk.op)
            self.open_wall[c] = now_sec() if self.live else t
            self.log.w(t, "open", code=c, price=tk.op, source="0B 시가 칸(늦게 붙음)")
        for k, at in (("0901", sec("090100")), ("0905", sec("090500"))):   # 판정과 상관없이 9:01 · 9:05에 샀다면의 값
            if c in self.tcodes and c not in self.alt[k] and at + self.off <= t <= at + self.off + 60:   # 1분 넘게 늦은 첫 체결은 그 시각의 값이 아니다(늦게 붙은 날)
                self.alt[k][c] = (t, tk.ask or tk.price, tk.price)
        self._try_decide(now_sec() if self.live else t)
        if self.decision and self.decision["go"] and c in self.tcodes and self.t_dec is not None and t >= self.t_dec:
            if t <= self.t_dec + 5:
                v = self.vwap.setdefault(c, [0.0, 0])
                v[0] += tk.price * tk.qty
                v[1] += tk.qty
            if c not in self.pos:
                w = self.window.setdefault(c, {"sec": t, "px": []})
                if t == w["sec"]:
                    w["px"].append(tk.ask if tk.ask else tk.price)
                else:
                    self._buy(c, w["sec"])
        p = self.pos.get(c)
        if p and p.get("qty") and t < self.close_start():
            p["low"] = min(p["low"], tk.price)
            dd = (tk.price / p["buy"] - 1) * 100
            if dd <= -self.g.c["position_stop_pct"] and c not in self.stop_hit:
                self.stop_hit[c] = (t, tk.price)
                self.log.w(t, "emergency_limit", code=c, msg="산 값보다 %.1f%% 빠짐 — 비상 한도(규칙에는 없음). 주문이라면 정리했을 자리." % dd, price=tk.price)
            if dd <= -self.g.c["daily_loss_limit_pct"] / max(1e-9, self.frac.get(c, 1.0) * p["w"]) and ("daily", c) not in self.stop_hit:
                self.stop_hit[("daily", c)] = (t, tk.price)
                self.log.w(t, "daily_loss_limit", code=c, msg="가상 계좌 평가손이 하루 최대 손실 %.0f%%에 닿음. 주문이라면 전량 정리 + 그날 끝." % self.g.c["daily_loss_limit_pct"])
        if p and p.get("qty") and t >= self.close_start() and not p.get("sell_logged"):
            p["sell_logged"] = True
            ok, why = self.g.check_order("sell", c, p["qty"], t, self.last.get(c))
            self.log.w(t, "virtual_order", code=c, side="매도", qty=p["qty"], type="시장가(장 마감 단일가 참여, 가정)", allowed=ok, blocked_by=why, sent=False)
        if t >= self.close_start() + 300 and t < self.close_start() + 1200:   # 15:25 ~ 15:40의 첫 체결 = 마감 단일가
            self.closing.setdefault(c, (t, tk.price))

    def _watch(self, tk):
        """장 끝 20분 들기 후보: 15:10 뒤 첫 체결의 매도 · 매수 호가와 마감 단일가."""
        c, t = tk.code, tk.t
        if c not in self.theme_buy and sec("151000") + self.off <= t < self.close_start():
            self.theme_buy[c] = (t, tk.ask, tk.bid, tk.price)
        if self.close_start() + 300 <= t < self.close_start() + 1200:
            self.closing.setdefault(c, (t, tk.price))

    def _try_decide(self, now):
        if self.decision is not None or not all(k in self.opens for k in DECIDE):
            return
        t_open = max(self.opens[k][0] for k in DECIDE)
        if self.dec.mode == "stored":
            self.t_dec = t_open + self.dec.latency
            self.decision = self.dec.decide(self.day, self.opens)
            self.log.w(self.t_dec, "decision", **self.decision)
            return
        waited = now - max(self.open_wall[k] for k in DECIDE)
        if len(self.idx) < 2 and waited < self.g.c["idx_wait_sec"]:
            return
        if len(self.idx) < 2 and not self.naver_tried:            # 지수 시가가 실시간으로 안 오면 네이버에서 한 번
            self.naver_tried = True
            for name in ("kq", "ks"):
                if name not in self.idx:
                    v = naver_index_open(self.day, name)
                    if v:
                        self.idx[name] = v
                        self.log.w(t_open, "index_open", name=name, open=v, source="naver")
        if len(self.idx) < 2:
            self.decision = {"day": self.day, "go": False, "reason": "지수 시가를 받지 못함 → 판정하지 않음(쉰다)", "source": "fast", "idx_open": dict(self.idx)}
        else:
            self.decision = self.dec.decide(self.day, self.opens, self.idx)
        self.t_dec = max(t_open, int(now_sec())) if self.live else t_open + self.dec.latency
        self.decision["latency_s"] = round((now_sec() if self.live else self.t_dec) - t_open, 1)
        self.log.w(self.t_dec, "decision", **self.decision)

    def _buy(self, c, t):
        px = max(self.window[c]["px"] or [self.lastp[c]])
        w = (RT.vol_weights([self.day], self.D[c], live_open=self.opens.get(c, (0, px))[1]) or [None])[0] or 1.0
        alloc = self.g.c["capital_krw"] * self.frac[c] * w
        qty = int(alloc // px)
        ok, why = self.g.check_order("buy", c, qty, t, self.last.get(c))
        late = t - self.opens[c][0] if c in self.opens else None
        if c in self.opens and late is not None and late > self.g.c["buy_window_min"] * 60:
            ok, why = False, why + ["시가 뒤 %d분이 지남" % self.g.c["buy_window_min"]]
        self.log.w(t, "virtual_order", code=c, side="매수", qty=qty, price_assumed=px, type="시장가(가정)", allowed=ok, blocked_by=why,
                   weight=round(w, 3), alloc_krw=round(alloc), sent=False)
        self.pos[c] = {"qty": qty if ok else 0, "buy": px, "buy_t": t, "alloc": alloc, "w": w, "low": px, "blocked": None if ok else why}

    def finish(self):
        rows = []
        for c in self.tcodes:
            r = {"day": self.day, "code": c, "name": NAMES.get(c, c), "go": bool(self.decision and self.decision["go"]), "frac": self.frac[c]}
            D = self.D[c]
            o_d = D.get(self.day)
            v5 = vol5_before(D, self.day)
            if c in self.opens and o_d:
                r["open_tick"], r["open_daily"] = self.opens[c][1], o_d[0]
                r["open_same"] = abs(self.opens[c][1] - o_d[0]) < 0.5
            elif c in self.opens:
                r["open_tick"] = self.opens[c][1]
            if c in self.closing and o_d:
                r["close_tick"], r["close_daily"] = self.closing[c][1], o_d[3]
                r["close_same"] = abs(self.closing[c][1] - o_d[3]) < 0.5
            elif c in self.closing:
                r["close_tick"] = self.closing[c][1]
            o_ref = o_d[0] if o_d else (self.opens[c][1] if c in self.opens else None)       # 일봉이 아직 없으면(장 직후) 체결 기록의 시가 · 종가로
            c_ref = o_d[3] if o_d else (self.closing[c][1] if c in self.closing else None)
            r["sim_from"] = "일봉" if o_d else "체결 기록"
            if o_ref and c_ref:
                r["day_ret"] = round((c_ref / o_ref - 1) * 100 - RC.FEE2, 3)                 # 시가 동시호가에 샀다면
                for k in ("0901", "0905"):
                    if c in self.alt[k]:
                        r["ret_" + k] = round((c_ref / self.alt[k][c][1] - 1) * 100 - RC.FEE2, 3)
                        r["slip_" + k] = round((self.alt[k][c][1] / o_ref - 1) * 100, 3)
            p = self.pos.get(c)
            if r["go"] and p:
                r.update(buy=p["buy"], buy_t=hms(p["buy_t"]), qty=p["qty"], w=round(p["w"], 3), blocked=p["blocked"])
                vw = self.vwap.get(c)
                r["vwap5"] = round(vw[0] / vw[1], 2) if vw and vw[1] else None
                if o_ref and v5:
                    if r["vwap5"]:
                        r["real_slip_vwap_pct"] = round((r["vwap5"] / o_ref - 1) * 100, 3)
                    sl = RC.slip(o_ref, v5)
                    r["sim_slip_pct"] = round(sl, 3)
                    r["sim_buy"] = round(o_ref * (1 + sl / 100), 2)
                    if c_ref:
                        r["sim_ret"] = round((c_ref / o_ref - 1) * 100 - RC.FEE2 - sl, 3)
                    r["real_slip_pct"] = round((p["buy"] / o_ref - 1) * 100, 3)
                if c in self.closing:
                    sell = self.closing[c][1]
                    r.update(sell=sell, sell_t=hms(self.closing[c][0]))
                    r["shadow_ret"] = round((sell / p["buy"] - 1) * 100 - 2 * FEE_SIDE, 3)
                    r["pnl_krw"] = round(p["qty"] * (sell * (1 - FEE_SIDE / 100) - p["buy"] * (1 + FEE_SIDE / 100)))
                    if "sim_ret" in r:
                        r["diff_ret_pp"] = round(r["shadow_ret"] - r["sim_ret"], 3)
                        r["diff_buy_pct"] = round((p["buy"] / r["sim_buy"] - 1) * 100, 3)
                    r["max_drawdown_pct"] = round((p["low"] / p["buy"] - 1) * 100, 2)
                    if c in self.stop_hit:
                        r["emergency_at"] = hms(self.stop_hit[c][0])
                else:
                    r["sell"] = None
                    r["problem"] = "장 끝 기록 없음(마지막 체결 %s) — 주문이었다면 장 마감 정리를 확인하지 못한 날" % (hms(self.last[c]) if c in self.last else "-")
                    self.log.w(self.last.get(c), "alert", code=c, msg=r["problem"])
            rows.append(r)
        theme = []
        for c in self.watch:
            b, cl = self.theme_buy.get(c), self.closing.get(c)
            if not b or not cl:
                continue
            t, ask, bid, px = b
            buy = ask if ask else px + tick_size(px)
            x = {"code": c, "buy_t": hms(t), "ask": ask, "bid": bid, "price": px, "close": cl[1], "ret": round((cl[1] / buy - 1) * 100 - RC.FEE2, 3)}
            if ask and bid and ask > bid:
                x["spread_pct"] = round((ask - bid) / ((ask + bid) / 2) * 100, 3)
            theme.append(x)
        th = None
        if theme:
            sp = [x["spread_pct"] for x in theme if "spread_pct" in x]
            th = {"n": len(theme), "of": len(self.watch), "mean_ret": round(stt.mean(x["ret"] for x in theme), 3),
                  "spread_mean": round(stt.mean(sp), 3) if sp else None, "spread_median": round(stt.median(sp), 3) if sp else None, "rows": theme}
        if self.last and max(self.last.values()) < self.close_start() + 300:
            self.log.w(max(self.last.values()), "alert", msg="기록이 %s에 끝남 — 장 마감 단일가를 받지 못했다(연결 끊김으로 본다)." % hms(max(self.last.values())))
            self.no_close = True
        bought = any(r.get("qty") for r in rows)
        pnl = sum(r.get("pnl_krw") or 0 for r in rows)
        self.g.end_day(bought, pnl)
        dec = self.decision or {"go": False, "reason": "시가를 받지 못해 판정 못 함 → 쉰다" if self.n else "체결이 하나도 없음(장이 열리지 않은 날로 보임)"}
        if self.decision is None:
            self.log.w(max(self.last.values()) if self.last else None, "decision", go=False, reason=dec["reason"])
        summary = {"day": self.day, "ticks": self.n, "first": hms(self.first_t) if self.first_t else None,
                   "last": hms(max(self.last.values())) if self.last else None, "session_offset_h": self.off // 3600,
                   "decision": {k: dec.get(k) for k in ("go", "reason", "pup2", "gz", "a", "g", "source", "latency_s", "took_ms", "idx_open", "checks")},
                   "t_decision": hms(self.t_dec) if self.t_dec else None, "rows": rows, "theme_eod": th, "anomalies": len(self.anom), "gaps": len(self.gaps),
                   "halted": self.g.halt_reason, "consec_loss": self.g.consec_loss, "no_close": getattr(self, "no_close", False), "sess_seen": sorted(self.sess_seen)}
        self.log.w(None, "end", **{k: v for k, v in summary.items() if k not in ("rows", "theme_eod")}, rows=rows, theme_eod=th)
        return summary


# ---------------------------------------------------------------- 실행
def tick_days(code="233740"):
    return sorted(f.split("_")[-1][:8] for f in os.listdir(DATA) if f.startswith("kiwoom_ticks_%s_" % code) and f.endswith(".csv"))


def parse_targets(s):
    out = []
    for x in s.split(","):
        if not x:
            continue
        c, _, f = x.partition(":")
        out.append((c, float(f or 1.0)))
    bad = [c for c, _ in out if c in INVERSE]
    if bad:
        sys.exit("날 골라 사기에서는 인버스를 다루지 않습니다: %s" % bad)
    return out


def parse_inject(a):
    inj = {}
    if a.drop:
        inj["drop"] = [tuple(sec(x) for x in w.split("-")) for w in a.drop.split(",")]
    if a.spike:
        t, pct = a.spike.split(":")
        inj["spike"] = (sec(t), float(pct))
    return inj


def run_day(day, targets, watch, source, decider, guard, inject=None, tag=""):
    os.makedirs(OUT, exist_ok=True)
    log = Log(os.path.join(OUT, "shadow_%s%s.jsonl" % (day, tag)))
    sd = ShadowDay(day, targets, watch, decider, guard, log, inject)
    codes = sd.codes + [c for c in watch if c not in sd.codes]
    it = ticks_from_live(source[5:], codes) if source.startswith("live:") else ticks_from_csv(day, codes)
    if decider.mode == "fast":                                    # 다시 흘려 넣을 때 지수 시가는 네이버 일봉
        for name in ("kq", "ks"):
            v = naver_index_open(day, name)
            if v:
                sd.idx[name] = v
    for tk in it:
        sd.feed(tk)
    s = sd.finish()
    log.close()
    s["log"], s["log_ok"] = log.path, verify_log(log.path)
    return s


def show(s):
    d = s["decision"]
    print("%s  체결 %d건 %s ~ %s%s | 판정 %s %s  (%s)%s" % (s["day"], s["ticks"], s["first"], s["last"], " (한 시간 늦은 장)" if s["session_offset_h"] else "",
                                                       s["t_decision"] or "-", "산다" if d.get("go") else "쉰다", d.get("reason"),
                                                       " · 시가 뒤 %.1f초 · 계산 %sms" % (d["latency_s"], d.get("took_ms")) if d.get("latency_s") is not None else ""))
    if s.get("no_close"):
        print("   경보: 기록이 %s에 끝남 — 장 마감 단일가 없음(연결 끊김으로 본다)" % s["last"])
    for r in s["rows"]:
        if r.get("open_tick") is None and r.get("close_tick") is None:
            print("   %-22s 체결 기록 없음" % r["name"])
            continue
        print("   %-22s 시가 %s%s | 종가 %s%s | 시가에 샀다면 %s · 9:01 %s · 9:05 %s (손익 계산: %s)" % (
            r["name"], r.get("open_tick"), "" if "open_daily" not in r else (" = 일봉" if r.get("open_same") else " ≠ 일봉 %s" % r["open_daily"]),
            r.get("close_tick"), "" if "close_daily" not in r else (" = 일봉" if r.get("close_same") else " ≠ 일봉 %s" % r["close_daily"]),
            "%+.2f%%" % r["day_ret"] if "day_ret" in r else "-", "%+.2f%%" % r["ret_0901"] if "ret_0901" in r else "-", "%+.2f%%" % r["ret_0905"] if "ret_0905" in r else "-", r["sim_from"]))
        if r.get("go") and r.get("buy") and not r.get("qty"):
            print("      가상 매수 막힘(%s): %s" % (r["buy_t"], "; ".join(r.get("blocked") or ["수량 0"])))
        elif r.get("go") and r.get("buy"):
            print("      가상 매수 %s %s원 × %s주(비중 %.2f) | 시뮬 가정 시가 대비 %+.3f%% · 그림자 %+.3f%% | 가상 매도 %s %s원" % (
                r["buy_t"], r["buy"], r["qty"], r["w"], r.get("sim_slip_pct", 0), r.get("real_slip_pct", 0), r.get("sell_t"), r.get("sell")))
            if r.get("shadow_ret") is not None:
                print("      그림자 %+.3f%% 대 시뮬 %+.3f%% → 차이 %+.3f%%p, %s원, 장중 최저 %+.2f%%" % (
                    r["shadow_ret"], r.get("sim_ret", float("nan")), r.get("diff_ret_pp", float("nan")), format(r["pnl_krw"], ","), r["max_drawdown_pct"]))
            if r.get("problem"):
                print("      문제: " + r["problem"])
    th = s.get("theme_eod")
    if th:
        print("   장 끝 20분 들기(15:10 매도호가 → 종가 단일가): %d/%d종목 평균 %+.3f%% · 호가 간격 평균 %s%% · 가운데 %s%%" % (th["n"], th["of"], th["mean_ret"], th["spread_mean"], th["spread_median"]))
    if s["anomalies"] or s["gaps"] or s["halted"]:
        print("   값 이상 %d · 끊김 %d · 그날 멈춤: %s" % (s["anomalies"], s["gaps"], s["halted"]))
    print("   기록: %s (해시 사슬 %s)" % (s["log"], "온전" if s["log_ok"] else "깨짐"))


def live(a, targets, watch):
    day = time.strftime("%Y%m%d")
    if time.localtime().tm_wday >= 5 and not a.test:
        print("%s 주말이라 돌리지 않습니다(시험은 --test)." % day)
        return
    os.makedirs(OUT, exist_ok=True)
    stop_s = sec(a.until)
    rec = os.path.join(OUT, "live_record_%s.jsonl" % day)
    log = Log(os.path.join(OUT, "shadow_%s_live.jsonl" % day), unique=True)
    log.echo = True
    dec = Decider("fast", 0, day)
    print("판정 서버: %s" % json.dumps(dec.ready, ensure_ascii=False), flush=True)
    try:
        from kiwoom import describe_selection
        sel = describe_selection(a.mode or None)
        print("키움 연결: %s 서버(등록 별칭 %s) · 시세만 받는다" % ("실전" if sel.mode == "real" else "모의", sel.profile or "-"), flush=True)
    except Exception as e:
        print("키움 등록 확인 실패: %s" % e, flush=True)
    guard = Guard({"capital_krw": a.capital})
    sd = ShadowDay(day, targets, watch, dec, guard, log, live=True)
    notes = []
    codes = sd.codes

    async def go():
        async for x in live_source(codes, watch if not a.no_watch else [], a.mode, rec, stop_s, notes):
            sd.feed(x)
            if not sd.n and not a.test and now_sec() > sec("103000"):   # 10:30까지 체결이 하나도 없으면 쉬는 날(수능일은 10:00에 연다)
                log.w(now_sec(), "alert", msg="10:30까지 체결이 없음 — 장이 열리지 않은 날로 보고 끝낸다.")
                return
    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        log.w(now_sec(), "alert", msg="사용자가 멈춤(Ctrl-C)")
    finally:
        dec.close()
    s = sd.finish()
    s["connection_notes"] = notes
    log.close()
    s["log"], s["log_ok"] = log.path, verify_log(log.path)
    json.dump(s, open(os.path.join(OUT, "summary_%s_live.json" % day), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    show(s)


def reconcile(day, targets, watch):
    """장 뒤: 그날 받은 원본을 저장된 판단 값(study_dayup)으로 다시 흘려 넣고, 실시간 판정(1초 판정)과 맞댄다."""
    rec = os.path.join(OUT, "live_record_%s.jsonl" % day)
    if not os.path.exists(rec):
        print("%s 그림자 매매 기록이 없습니다(%s)." % (day, rec))
        return
    s = run_day(day, targets, watch, "live:" + rec, Decider("stored", 0), Guard({}), tag="_reconcile")
    show(s)
    lv = os.path.join(OUT, "summary_%s_live.json" % day)
    if os.path.exists(lv):
        L = json.load(open(lv, encoding="utf-8"))
        a, b = L["decision"], s["decision"]
        same = a.get("go") == b.get("go") and (a.get("pup2") is None or b.get("pup2") is None or abs(a["pup2"] - b["pup2"]) < 1e-4)
        print("   실시간 판정 %s(오를 가능성 %s, 시가 뒤 %s초) 대 장 뒤 계산 %s(%s) → %s" % (
            "산다" if a.get("go") else "쉰다", a.get("pup2"), a.get("latency_s"), "산다" if b.get("go") else "쉰다", b.get("pup2"), "같음" if same else "다름!"))
        for ra in L["rows"]:
            rb = next((x for x in s["rows"] if x["code"] == ra["code"]), {})
            if ra.get("shadow_ret") is not None and rb.get("sim_ret") is not None:
                print("   %-22s 실시간 그림자 %+.3f%% 대 시뮬(일봉) %+.3f%% → %+.3f%%p · 산 값 시가 대비 %+.3f%%(가정 %+.3f%%)" % (
                    ra["name"], ra["shadow_ret"], rb["sim_ret"], ra["shadow_ret"] - rb["sim_ret"], ra.get("real_slip_pct", 0), rb.get("sim_slip_pct", 0)))
        if L.get("connection_notes"):
            print("   연결 문제: " + " / ".join(L["connection_notes"][:5]))


def main():
    ap = argparse.ArgumentParser(description="그림자 매매(주문 없음)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("replay", "replay-all", "live", "reconcile"):
        p = sub.add_parser(name)
        p.add_argument("--day", default=time.strftime("%Y%m%d"))
        p.add_argument("--targets", default=TARGETS, help="가상으로 살 종목:계좌 비율(판정은 늘 233740 · 122630 시가로)")
        p.add_argument("--source", default="ticks", help="ticks 또는 live:<jsonl 경로>")
        p.add_argument("--decider", default="stored", choices=["stored", "fast"])
        p.add_argument("--latency", type=int, default=0, help="stored 판정: 시가 뒤 판정까지 걸린다고 볼 초")
        p.add_argument("--capital", type=int, default=GUARD_DEFAULT["capital_krw"])
        p.add_argument("--drop", help="이 시간대의 체결을 버린다(끊김 시험). 예 103000-104000")
        p.add_argument("--spike", help="이 시각 뒤 첫 체결 값을 pct만큼 튀게(값 이상 시험). 예 113000:5")
        p.add_argument("--mode", default="", help="live: 비우면 등록한 기본 계좌, real 또는 demo(시세만 받는다)")
        p.add_argument("--until", default="154000", help="live: 이 시각(HHMMSS)에 끝낸다")
        p.add_argument("--no-watch", action="store_true", help="live: 장 끝 20분 들기 후보를 받지 않는다")
        p.add_argument("--test", action="store_true", help="live: 주말에도 돈다(연결 시험)")
    a = ap.parse_args()
    targets = parse_targets(a.targets)
    watch = THEME["codes"]
    if a.cmd == "live":
        live(a, targets, watch)
    elif a.cmd == "reconcile":
        reconcile(a.day, targets, watch)
    elif a.cmd == "replay":
        dec = Decider(a.decider, a.latency, a.day)
        try:
            show(run_day(a.day, targets, watch, a.source, dec, Guard({"capital_krw": a.capital}), parse_inject(a),
                         tag="_replay" + ("_fast" if a.decider == "fast" else "") + ("_inject" if (a.drop or a.spike) else "")))
        finally:
            dec.close()
    elif a.cmd == "replay-all":
        days = [d for d in tick_days() if all(os.path.exists(os.path.join(DATA, "kiwoom_ticks_%s_%s.csv" % (c, d))) for c in DECIDE)]
        guard, allrows = Guard({"capital_krw": a.capital}), []
        for d in days:
            s = run_day(d, targets, [], "ticks", Decider("stored", a.latency), guard, tag="_replay")
            show(s)
            allrows += s["rows"]
        go = [r for r in allrows if r.get("go") and r.get("shadow_ret") is not None and r.get("sim_ret") is not None and r.get("qty")]
        print("\n== 요약: %d일(%s ~ %s), 판정 %d초 늦게, 산 날 %d일" % (len(days), days[0], days[-1], a.latency, len({r["day"] for r in go})))
        for c, _ in targets:
            g = [r for r in go if r["code"] == c]
            if g:
                print("   %-22s 산 날 %d | 그림자 합 %+.2f%% 대 시뮬 합 %+.2f%% | 하루 차이 평균 %+.3f%%p | 산 값 시가 대비 실제 %+.3f%% 대 가정 %+.3f%%" % (
                    NAMES.get(c, c), len(g), sum(r["shadow_ret"] for r in g), sum(r["sim_ret"] for r in g), stt.mean(r["diff_ret_pp"] for r in g),
                    stt.mean(r["real_slip_pct"] for r in g), stt.mean(r["sim_slip_pct"] for r in g)))


if __name__ == "__main__":
    main()
