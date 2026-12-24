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
  11:55  2차전지 네 종목(EXTRA_REC)의 체결 · 호가를 원본에만 남긴다(§4-54 새 자리 지켜보기, sim/newseat.py가 장 뒤에 읽음).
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
  시험 실행(--test)은 이름을 따로 쓴다: test_record_<날>.jsonl · shadow_<날>_test.jsonl · summary_<날>_test.json · book_test.json · heartbeat_test.json
  (그날의 실제 기록을 덮지 않고, 읽는 쪽 — 화면 · 장 뒤 맞대기 · 오차 재기 — 이 시험 실행을 실제 날로 읽지 않게).
  자물쇠(live.lock)만은 시험과 진짜가 같이 쓴다: 실시간 연결은 키 하나에 하나라 둘이 같이 붙으면 서로 끊는다. 진짜가 도는 동안 띄운 시험은 끝난 값 4로 끝난다.
끝난 값(live): 0 끝까지 돎 · 스스로 끝냄, 3 키움 등록이 실전 서버가 아님, 4 이미 도는 것이 있어 그만둠(자물쇠). 그 밖은 죽음(run_shadow.sh가 다시 띄운다).
"""
import argparse
import asyncio
import csv
import errno
import hashlib
import heapq
import json
import math
import os
import shutil
import statistics as stt
import select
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
UV_WITH = ["--with", "numpy==2.5.5", "--with", "scikit-learn==1.10.0"]


def uv_env():
    """판정 서버를 띄울 때의 환경. `uv run --with …`는 패키지가 캐시에 있어도 pypi.org에 물어본다: 망이 막 올라오는 중이면 6초 뒤 실패한다
    (2026-12-23 08:46 · 08:57의 '준비 파일을 만들지 못함: cause: dns error'가 이것이다). 캐시만으로 돌 수 있으면 UV_OFFLINE=1로 망을 보지 않게 한다(약 1초)."""
    env = dict(os.environ, PYTHONPATH=ROOT)
    off = dict(env, UV_OFFLINE="1")
    try:
        if subprocess.run([UV, "run", "--quiet"] + UV_WITH + ["python", "-c", "pass"], cwd=ROOT, env=off, timeout=30, capture_output=True).returncode == 0:
            return off
    except (OSError, subprocess.TimeoutExpired):
        pass
    return env                                                    # 캐시에 없다(처음이거나 캐시를 지움) → 망으로 받는다
FEE_SIDE = 0.015                     # % 매수 · 매도 각각. 왕복 0.03% = RC.FEE2
DECIDE = ("233740", "122630")        # 판정에 시가가 필요한 두 종목
INDEX = {"101": "kq", "001": "ks"}   # 0J 업종지수: 코스닥 101, 코스피 001
NAMES = {"233740": "KODEX 코스닥150레버리지", "122630": "KODEX 레버리지", "233160": "TIGER 코스닥150 레버리지",
         "229200": "KODEX 코스닥150", "091160": "KODEX 반도체", "069500": "KODEX 200"}
INVERSE = {"114800", "252670", "251340"}   # 날 골라 사기에서는 인버스를 다루지 않는다(절대 규칙)
TARGETS = "233740:1.0,229200:0.7"         # 가상으로 살 종목:계좌 비율(일반 계좌 코스닥150레버리지 100% / 퇴직연금 KODEX 코스닥150 70%)
THEME = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_eod.json"), encoding="utf-8"))

EST = {"kq": ("229200", 0.746), "ks": ("122630", 0.463)}           # 지수 시가의 간격 ≈ 배수 × ETF 시가의 간격(2022 ~ 2026년 회귀, 오차 0.29 · 0.20%p). 기록용(_early)

# 새 자리 지켜보기(§4-54, sim/newseat.py가 장 뒤에 읽는다): 2차전지 오후 신호의 1배 셋과 살 종목. 11:55부터 체결 · 호가를 받아 원본에만 남긴다(판단 · 가상 주문에는 쓰지 않음).
EXTRA_REC = ["462330", "305720", "305540", "364980"]
# 예상체결가(0H)를 원본 기록에 받아 둘 종목(§4-58: 9시 전에 판정해 시가 단일가에 살 수 있는지 재려면 과거 자료가 없어 날마다 쌓아야 한다).
# 판정에는 쓰지 않는다. 판정에 쓰는 둘 + 지수 시가 대신 볼 1배 ETF 둘. 서버는 이 등록을 받는다(2026-12-23 새벽 확인. 값은 08:50부터 온다고 알려져 있고 아직 못 봄).
OH_CODES = ["233740", "122630", "229200", "069500"]

GUARD_DEFAULT = {
    "capital_krw": 10_000_000,       # 가상 자금(종목마다 따로 계좌로 본다)
    "daily_loss_limit_pct": 20.0,    # 하루 최대 손실(가상 계좌 대비, 평가손 포함). 사용자가 2026-12-22에 −20%로 정함. 닿으면 기록(주문이라면 전량 정리 + 그날 끝)
    "position_stop_pct": 12.0,       # 산 값보다 이만큼 빠지면 비상 정리 자리로 기록(규칙에는 없음)
    "consec_loss_stop": 5,           # 산 날이 연속 N번 손실이면 기록(주문이라면 멈추고 사용자 승인을 기다림)
    "max_orders_per_day": 6,         # 하루 가상 주문 건수 상한
    "buy_window_min": 10,            # 시가 뒤 이 분 안에서만 산다(놓치면 그날은 쉰다)
    "stale_sec": 10,                 # 주문 직전 마지막 체결이 이보다 오래되면 주문하지 않는다
    "gap_warn_sec": 60,              # 연속매매 중 체결이 이만큼 없으면 경고
    "gap_stop_sec": 180,             # 이만큼 없으면 새 주문 금지(멈춤)
    "data_cool_sec": 600,            # 끊김 · 값 튐 뒤 이만큼은 가상 장부도 새로 사지 않는다. 그 뒤의 15:19 밤 매수는 막지 않는다(백테스트는 서킷브레이커 날의 밤 B를 산다, 팀 8 C1 · B1)
    "jump_pct": 3.0,                 # 연속매매 중 직전 체결보다 이만큼 넘게 튀면 값 이상
    "jump_accept_n": 5,              # 튄 값 근처의 체결이 이만큼 이어지고
    "jump_accept_sec": 2,            # 이만큼(초) 지속되면 실제로 옮겨 간 값으로 받아들인다
    "kill_file": "STOP",             # collect/data/shadow/에 이 파일이 있으면 새 가상 매수 금지
    "idx_wait_sec": 8,               # 두 ETF 시가 뒤 지수 시가를 적어도 이만큼(초) 기다린다. 지수는 9:00:30에 처음 오므로 9:00:40까지는 늘 기다린다
    "idx_give_up_sec": 120,          # 시가 뒤 이만큼 지나도 지수 시가나 판정 서버가 없으면 '판정 못 함'
}


# 한 시간 늦게 여는 날 {날: (여는 쪽 초, 닫는 쪽 초)}. 수능일은 10:00 ~ 16:30, 새해 첫 거래일은 10:00 ~ 15:30(2026-01-02 1분봉으로 확인).
LATE_DAYS = {"20261119": (3600, 3600), "20271118": (3600, 3600)}      # 2027년 수능일은 예정일이다. 바뀌면 고친다


def session_shift(day, last_day):
    """그날의 (여는 시각, 닫는 시각)이 얼마나 밀리나(초). last_day: 그 앞의 마지막 거래일."""
    if day in LATE_DAYS:
        return LATE_DAYS[day]
    return (3600, 0) if last_day and last_day[:4] < day[:4] else (0, 0)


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
    __slots__ = ("code", "t", "price", "qty", "ask", "bid", "sess", "op", "pc")

    def __init__(self, code, t, price, qty, ask=None, bid=None, sess=None, op=None, pc=None):      # op 그날 시가 · pc 전날 종가
        self.code, self.t, self.price, self.qty, self.ask, self.bid, self.sess, self.op, self.pc = code, t, price, qty, ask, bid, sess, op, pc


def _num(v):
    try:
        return abs(float(str(v).replace("+", "").replace(" ", "")))
    except ValueError:
        return None


def _prev_close(v):
    """0B · 0J의 전날 종가 = 지금 값(칸 10) − 전일대비(칸 11, 부호 있음). 2026-12-22 원본에서 두 지수 · 세 ETF 모두 일봉의 전날 종가와 같았다."""
    try:
        return round(_num(v.get("10")) - float(str(v["11"]).replace(" ", "")), 2)
    except (KeyError, TypeError, ValueError):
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
    data = msg.get("data")
    for e in data if isinstance(data, list) else []:
        if not isinstance(e, dict):                        # 모양이 다른 원소는 건너뛴다(예외를 내면 실시간에서는 연결을 끊고 다시 붙는다)
            continue
        v, ty, item = e.get("values"), e.get("type"), e.get("item")
        if not isinstance(v, dict):
            v = {}
        if not isinstance(item, str):
            item = str(item) if isinstance(item, int) else ""
        ts = v.get("20")
        t_ok = isinstance(ts, str) and len(ts) == 6 and ts.isascii() and ts.isdigit() and ts < "240000"   # 장 끝에는 시각 자리에 "장마감"이 온다(2026-12-21 지수 0J)
        px, q = _num(v.get("10")), _num(v.get("15"))
        fin = px is not None and 0 <= px < 1e9             # nan · inf는 값이 아니다(값 0은 ShadowDay가 '값 0 이하'로 적고 버린다)
        if ty == "0B" and t_ok and item in want and fin:
            out.append(Tick(item, sec(ts), px, int(q) if q is not None and 0 <= q < 1e12 else 0, _num(v.get("27")), _num(v.get("28")), v.get("290"), _num(v.get("16")), _prev_close(v)))
        elif ty == "0J" and item in INDEX and t_ok and (px is None or fin):
            out.append(("index", INDEX[item], sec(ts), px, _num(v.get("16")), _prev_close(v)))
        elif ty == "0s" or (ty == "1h" and str(v.get("9001") or item or "").split("_")[0] in want):   # VI는 우리 종목만(서버가 다른 종목 것도 보낸다)
            out.append(("event", ty, v))
    return out


def ticks_from_live(path, codes):
    """실시간 기록(jsonl). CLI 형식({"data":[{"type":"0B","code","data":{체결시간, 현재가, …}}]})과 SDK 원본 형식을 모두 읽는다."""
    want = set(codes)
    with open(path, encoding="utf-8", errors="replace") as f:     # 반만 적힌 줄이 한글 글자 가운데서 끊겨 있어도 줄을 꺼내다 죽지 않게(그 줄만 아래에서 건너뛴다. 검토 8)
        for line in f:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if not isinstance(o, dict):                    # 사전이 아닌 줄(목록 · 숫자 · 글자)은 건너뛴다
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


LATE_GAP = 3                         # 뒤늦은 등록(예상체결가 · 추가 종목 · 장 끝 후보)은 앞 등록에서 이만큼 띄운다. 다시 붙은 직후에 일곱 건이 몰리지 않게
REG_GAP = 0.4                        # 등록 요청 사이의 초. 여섯 건을 한꺼번에 보내면 키움이 여섯 번째를 거절한다(2026-12-22 저녁 실제 서버로 확인)


def quiet_limit(now, seen_real, shift=(0, 0), lazy=False):
    """아무 메시지도 안 올 때 죽은 연결로 보는 초. 장중에는 지수가 10초마다 온다(2026-12-21 · 22 원본: 가장 긴 간격 10초) → 25초.
    장 전 · 장 뒤, 그리고 오늘 시세를 한 번도 못 받은 때(쉬는 날)는 5분. lazy(휴장일 표에 있는 날이고 아직 우리 종목의 체결을 못 봄)면 늘 5분."""
    return 25 if seen_real and not lazy and sec("090030") + shift[0] <= now <= sec("153030") + shift[1] else 300


def tick_limit(now, seen_tick, shift=(0, 0), lazy=False):
    """지수는 오는데 종목 체결(0B)만 안 올 때 다시 붙기까지의 초. 장중이 아니면 None. 122630은 장중에 몇 초마다 체결된다(시장 전체가 멈춘 때는 다시 붙어도 해가 없다).
    lazy(휴장일 표에 있는 날이고 아직 우리 종목의 체결을 못 봄)면 None: 쉬는 날에 100초마다 다시 붙지 않는다(고치기 전에는 10:30까지 58번. 팀 8 검토).
    표가 틀려 장이 열린 날이면 체결이 와서 lazy가 풀리고, 첫 연결이 죽어 있어도 5분 한도(quiet_limit)가 다시 붙인다."""
    if lazy or not sec("090030") + shift[0] <= now <= sec("151930") + shift[1]:
        return None
    return 60 if seen_tick else 40


def busy_times(shift=(0, 0)):
    """빨리 다시 붙어야 하는 때: 시가 무렵(08:58 ~ 09:05) · 장 끝 판정과 종가 단일가 무렵(15:08 ~ 15:31). 늦게 여는 날 · 수능일은 그만큼 옮긴다."""
    return ((sec("085800") + shift[0], sec("090500") + shift[0]), (sec("150800") + shift[1], sec("153100") + shift[1]))


def retry_wait(now, tries, shift=(0, 0)):
    """다시 붙기 전에 기다리는 초. 시가 · 장 끝 판정과 종가 단일가 무렵에는 2초(여섯 번째부터는 5초), 그 밖에는 5초씩 늘려 1분까지."""
    busy = any(a <= now <= b for a, b in busy_times(shift))
    return (2 if tries <= 5 else 5) if busy else min(60, 5 * tries)


def holiday_wait(wait, now, shorts, shift=(0, 0)):
    """휴장일 표에 있는 날이고 우리 종목의 체결을 한 번도 못 봤을 때: 붙자마자 끊기기(붙지 못했거나 붙은 지 1분 안에 끊김)가 연달아 네 번째부터는 5분에 한 번만 다시 붙는다.
    shorts는 REAL 한 줄에 0으로 돌아가는 tries와 따로 센다: 서버가 붙자마자 장 상태(0s) 한 줄을 주고 끊으면 tries가 늘 0이라 이 막음이 듣지 않았다(검토 4 b3: 10:30까지 608번).
    시가 · 장 끝 무렵에는 30초에 한 번으로만 늘리고, 5분 기다림이 그때로 넘어가지도 않는다: 표를 잘못 적은 날에도 9시 · 종가를 5분씩 놓치지 않게."""
    if shorts <= 3:
        return wait
    if any(a <= now <= b for a, b in busy_times(shift)):
        return max(wait, 30)
    return max(wait, min([300] + [a - now for a, b in busy_times(shift) if a > now]))


def today():
    return time.strftime("%Y%m%d")


def never_wait(wait, ever, now, shift=(0, 0), tries=99):
    """오늘 한 번도 붙지 못한 채 10:30이 지났으면(IP 미등록 8050 · 망) 5분에 한 번만 붙어 본다. 고치기 전에는 10:30에 '쉬는 날'로 알고 끝냈다(live()의 closed_day).
    끝내지 않고 계속 붙어 보되, 거절되는 요청으로 키움을 두드리지 않게 간격을 벌린다(하루 약 60번 더).
    ever는 이 프로세스의 것이다: 10:30 뒤에 뜬 프로세스(장중에 죽어 다시 뜬 것)의 첫 연결이 실패했을 때는 처음 열두 번(약 7분)은 평소 간격으로 다시 붙는다(팀 8 검토)."""
    return max(wait, 300) if not ever and tries > 12 and now > sec("103000") + shift[0] else wait


async def live_source(codes, watch, mode, record_path, stop_s, notes, shift=(0, 0), day=None, holiday=False):
    """실시간 시세만 받는다(주문 없음). 받은 원본은 record_path에 그대로 덧붙인다. 끊기면 다시 붙는다(간격을 늘려 가며).
    키 하나에 실시간 연결 하나다. 이 프로그램을 돌리는 동안 다른 `kiwoomcli … streams`를 띄우면 서버가 먼저 연결을 끊는다.
    day: 시작한 날. 맥이 잠들었다가 다른 날 깨면(배터리가 바닥나 최대 절전 → 다음 날 아침) 시각만으로는 아직 장중으로 보여 어제의 프로그램이
    오늘 시세를 어제 날짜로 받게 된다 → 날이 바뀌었으면 끝낸다(새 날의 프로그램은 run_shadow.sh가 띄운다).
    holiday: 휴장일 표에 있는 날. 우리 종목의 체결을 보기 전까지는 조용해도 5분에 한 번만 다시 붙는다(끝내지는 않는다. 표가 틀려도 놓치지 않게)."""
    from kiwoom import get_ws_client                        # 공식 SDK(uvx --from kwcli). 키는 SDK가 OS 자격 증명 저장소에서 읽는다
    from kiwoom.realtime.packets import build_reg_packet
    want = set(codes) | set(watch)
    tries, seen_real, seen_tick, ever, shorts = 0, False, False, False, 0
    last = {"reg": 0.0}                                           # 마지막 등록 요청의 시각: 뒤늦은 등록(예상체결가 · 추가 종목)은 3초 넘게 띄운다(짧은 시간에 여섯 건이면 거절된다)
    oh = {"tried": 0, "got": False}                               # 예상체결가 등록: 값이 한 번도 안 온 채로는 하루 한 번만 해 본다(이 등록 때문에 끊기는 일이 되풀이되지 않게)
    def moved():                                                  # 잠들었다 다른 날 깼다. now_sec()은 시각뿐이라 그대로 넘기면 어제의 프로그램이 새 날의 시각을 어제의 시계로 읽는다(검토 3 A1)
        return day is not None and today() != day

    def over():
        return now_sec() >= stop_s or moved()
    with open(record_path, "a", encoding="utf-8") as rec:
        while not over():
            ws, born = None, None
            try:
                ws = get_ws_client(mode or None)                     # 비우면 kiwoomcli setup으로 등록한 기본 계좌(수집기와 같다)
                await asyncio.wait_for(ws.connect(api_url="/api/dostk/websocket"), timeout=15)
                born = time.monotonic()                              # 이 연결이 붙은 때(얼마나 살았는지: 붙자마자 끊기는 것과 조용해서 우리가 끊은 것을 가른다)
                sent, again = [], 0                                   # 이 연결에서 보낸 등록들. 거절되면(105110: 짧은 시간에 여섯 건) 쉬었다가 모두 다시 보낸다

                async def reg(items, types, group):
                    sent.append((items, types, group))
                    await ws.send(build_reg_packet(items, types, group_no=group, refresh="1"))
                    await asyncio.sleep(REG_GAP)
                    last["reg"] = time.monotonic()
                await reg(list(codes), ["0B"], "1")
                await reg(list(INDEX), ["0J"], "2")
                await reg([""], ["0s"], "3")
                await reg(list(DECIDE), ["1h"], "4")
                ever = True
                yield ("event", "connected", {"try": tries, "at": hms(now_sec())})
                watch_sent = extra_sent = oh_sent = False
                heard = heard_tick = time.monotonic()
                while not over():
                    lim = tick_limit(now_sec(), seen_tick, shift, holiday and not seen_tick)
                    if lim is None:
                        heard_tick = time.monotonic()
                    elif time.monotonic() - heard_tick > lim:            # 지수만 오고 우리 종목의 체결이 끊김(등록이 빠졌거나 거절됨) → 끊고 처음부터 다시 등록
                        raise ConnectionError("종목 체결이 %d초 동안 오지 않음(다른 시세는 옴)" % lim)
                    spaced = time.monotonic() - last["reg"] >= LATE_GAP
                    if spaced and not oh_sent and oh["tried"] < (5 if oh["got"] else 1) and sec("084900") + shift[0] <= now_sec() < sec("152900") + shift[1]:
                        oh_sent, oh["tried"] = True, oh["tried"] + 1
                        await reg(OH_CODES, ["0H"], "7")
                        yield ("event", "expected_registered", {"n": len(OH_CODES), "try": oh["tried"], "at": hms(now_sec())})
                    elif spaced and watch and not extra_sent and now_sec() >= sec("115500") + shift[1]:
                        await reg(list(EXTRA_REC), ["0B"], "6")
                        extra_sent = True
                        yield ("event", "extra_registered", {"n": len(EXTRA_REC), "at": hms(now_sec())})
                    elif spaced and watch and not watch_sent and now_sec() >= sec("150000") + shift[1]:
                        await reg([x for x in watch if x not in EXTRA_REC], ["0B"], "5")
                        watch_sent = True
                        yield ("event", "watch_registered", {"n": len(watch), "at": hms(now_sec())})
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=5)
                    except asyncio.TimeoutError:
                        if moved():                               # 새 날의 시각으로 어제의 판정 · 장부(15:20의 종가 주문)를 건드리지 않고 끝낸다
                            break
                        yield ("idle", now_sec())
                        quiet = time.monotonic() - heard
                        if quiet > quiet_limit(now_sec(), seen_real, shift, holiday and not seen_tick):   # 연결은 살아 있는 척하지만 아무것도 오지 않는다(2026-12-22 13:50 ~ 15:02) → 끊고 다시 붙는다
                            raise ConnectionError("%d초 동안 아무것도 오지 않음(죽은 연결)" % quiet)
                        continue
                    if moved():                                   # 날이 바뀐 뒤에 받은 것은 어제의 기록에 넣지 않는다
                        break
                    heard = time.monotonic()
                    # 원본 그대로 + 이 기기가 받은 때(rx, 초). 판정이 늦은 까닭이 시세 쪽인지 이 기기 쪽인지 나중에 가르는 재료다(팀 8 launch F8). 읽는 쪽은 rx를 보지 않는다
                    rec.write(json.dumps(dict(msg, rx=round(time.time(), 3)) if isinstance(msg, dict) else msg, ensure_ascii=False) + "\n")
                    rec.flush()
                    if isinstance(msg, dict) and str(msg.get("trnm", "")).upper() == "SYSTEM":      # 토큰 만료(R10007) · 중복 접속 등 서버의 알림
                        yield ("event", "system", {"code": msg.get("code"), "msg": msg.get("message"), "at": hms(now_sec())})
                    if isinstance(msg, dict) and str(msg.get("trnm", "")).upper() == "REG" and str(msg.get("return_code", "0")) not in ("0", "None"):
                        yield ("event", "reg_error", {"code": msg.get("return_code"), "msg": msg.get("return_msg")})
                        if str(msg.get("return_code")) == "105110" and again < 3:
                            again += 1
                            await asyncio.sleep(2)
                            for x in list(sent):
                                await ws.send(build_reg_packet(x[0], x[1], group_no=x[2], refresh="1"))
                                await asyncio.sleep(2 * REG_GAP)
                            yield ("event", "reg_again", {"n": len(sent), "at": hms(now_sec())})
                    if isinstance(msg, dict) and str(msg.get("trnm", "")).upper() == "REAL":
                        tries, seen_real = 0, True                # 시세가 다시 오면 기다리는 시간을 처음으로 되돌린다
                        if not oh["got"] and any(isinstance(e, dict) and e.get("type") == "0H" for e in (msg.get("data") if isinstance(msg.get("data"), list) else [])):
                            oh["got"] = True
                    for x in parse_real(msg, want):
                        if isinstance(x, Tick) and x.code in codes:
                            heard_tick, seen_tick = time.monotonic(), True
                        yield x
                    yield ("idle", now_sec())
                tries = 0
                if day is not None and today() != day:
                    yield ("event", "day_changed", {"started": day, "now": today(), "at": hms(now_sec())})
            except asyncio.CancelledError:
                raise
            except Exception as e:                               # 끊김 · 로그인 실패 · IP 오류 등 → 기록하고 다시 붙는다
                tries += 1
                notes.append("%s 연결 문제 %d번째: %s: %s" % (hms(now_sec()), tries, type(e).__name__, str(e)[:160]))
                yield ("event", "disconnected", {"try": tries, "error": "%s: %s" % (type(e).__name__, str(e)[:160])})
                left = never_wait(retry_wait(now_sec(), tries, shift), ever, now_sec(), shift, tries)
                short = born is None or time.monotonic() - born < 60      # 붙지 못했거나 붙은 지 1분 안에 끊겼다
                shorts = shorts + 1 if short else 0                       # 연달아 몇 번째인가. 1분 넘게 산 연결(조용해서 5분 듣고 우리가 끊은 것)이 끼면 처음부터 다시 센다
                if holiday and not seen_tick:                             # 휴장일 표에 있는 날이고 우리 종목의 체결을 한 번도 못 봤다: 붙자마자 끊기는 것이 되풀이돼도 5분에 한 번만 다시 붙는다
                    left = holiday_wait(left, now_sec(), shorts, shift)   # (서버가 붙였다가 바로 끊으면 15:40까지 수백 번 붙게 된다. 검토 3 D4 · 검토 4 b3. 조용해서 우리가 끊은 연결은 전처럼 곧 다시 붙는다: 표가 틀린 날 9시를 놓치지 않게)
                while left > 0 and not over():                    # 끊긴 동안에도 시계는 간다(1초마다): 장부의 15:19 밤 판정 · 15:20 종가 주문 · 15:39 알림이 시세에 매이지 않게(팀 8 chaos C3 · M6)
                    step = min(1.0, left)
                    await asyncio.sleep(step)
                    left -= step
                    if moved():                                   # 기다리는 사이에 잠들었다 다른 날 깼다
                        break
                    yield ("clock", now_sec())
            finally:
                if ws is not None:
                    try:
                        await asyncio.wait_for(ws.close(), timeout=3)     # 죽은 연결은 닫는 인사를 기다리다 멈출 수 있다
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
        self.f = open(path, "wb", buffering=0)                     # 버퍼 없이: 한 줄은 다 적히거나 하나도 안 적힌다(아래 _put)
        self.rows = []
        self.echo = False
        self.late, self.lost, self.torn = [], 0, None             # 적지 못해 들고 있는 줄 [(시각 글, 종류, 값)] · 넘쳐서 버린 줄 수 · 지우지 못한 반쪽 줄이 시작하는 자리
        self.unfit = 0                                            # 글로 바꿀 수 없어 들지 않은 줄 수

    OWN_RETRY = ("book_alert",)                                   # 적는 쪽이 스스로 다시 적는 줄(가상 장부의 알림 = 빚): 여기서도 들고 있으면 두 번 적힌다
    KEEP = 300                                                    # 들고 있는 줄의 한도(이 기록은 하루 수십 ~ 수백 줄이다. 체결 원본은 다른 파일)

    def w(self, t, kind, **kw):
        """한 줄을 적는다. 적지 못하면 OSError를 낸다. 그 줄은 들고 있다가 다음에 적을 때 먼저 적는다(차례는 그대로, 번호 · 해시는 적히는 때에 매긴다).
        '검토 6'에서 한 줄을 '다 적히거나 하나도 안 적히게' 고치면서 적지 못한 줄을 그냥 버렸다: 가상 주문 · 체결 줄은 장부가 다시 적지 않아(장부 파일에는 이미 있다)
        기록에서 영영 빠졌다(검토 7. 그 전에는 버퍼에 남아 다음 쓰기 때 나왔다). 장부의 알림(book_alert)은 장부가 빚으로 두고 스스로 다시 적으므로 들고 있지 않는다."""
        try:
            self._flush()
            return self._put(t, kind, **kw)
        except OSError:
            if kind not in self.OWN_RETRY:
                # 들기 전에 글로 바꿔 본다: 앞의 밀린 줄에서 실패하면 지금 줄은 한 번도 글로 바뀌지 않은 채 들어왔다. 바꿀 수 없는 줄을 들고 있으면
                # 그 줄이 맨 앞에 올 때마다 TypeError가 나 그 뒤로 한 줄도 적지 못한다(검토 8). 바꾼 것을 도로 읽어 들면 값도 그때의 것으로 굳는다
                try:
                    s = json.dumps(kw, ensure_ascii=False)
                    s.encode("utf-8")
                    self.late.append((hms(t) if t is not None else None, kind, json.loads(s)))
                except (TypeError, ValueError):
                    self.unfit += 1
                if len(self.late) > self.KEEP:
                    self.late.pop(0)
                    self.lost += 1
            raise

    def _flush(self):
        """들고 있던 줄을 차례로 적고, 버린 줄이 있으면 그 수도 적는다. 적지 못하면 OSError(적힌 데까지만 빠진다)."""
        while self.late:
            self._put(*self.late[0][:2], **self.late[0][2])
            self.late.pop(0)
        if self.lost:
            self._put(None, "alert", msg="기록을 쓰지 못한 동안 밀린 줄이 %d줄을 넘어 오래된 %d줄을 버림" % (self.KEEP, self.lost))
            self.lost = 0
        if self.unfit:
            self._put(None, "alert", msg="기록을 쓰지 못한 동안 글로 바꿀 수 없는 줄 %d줄을 버림" % self.unfit)
            self.unfit = 0

    def _put(self, t, kind, **kw):
        """한 줄을 다 적거나 하나도 안 적는다(적지 못하면 OSError. 번호 · 해시 이음 · 파일 모두 그대로).
        고치기 전에는 번호와 해시를 먼저 올리고 버퍼에 쓴 뒤 flush가 실패하면 그 줄이 버퍼에 남았다: 같은 일을 다시 적을 때마다 한 줄씩 더 생겨
        디스크가 풀리는 순간 한꺼번에 나왔고(같은 알림 23줄), 버퍼가 넘치면 줄이 빠져 해시 이음이 깨졌다(검토 6)."""
        if self.torn is not None:                                 # 앞에서 반쪽 줄을 지우지 못했다: 지금 지운다. 그래도 못 지우면 줄을 바꿔 다음 줄이 그 뒤에 붙지 않게 한다(검토 7)
            try:
                self.f.truncate(self.torn)
                self.f.seek(self.torn)
            except OSError:
                self.f.seek(0, 2)
                if not self.f.write(b"\n"):
                    raise OSError(errno.EIO, "기록 파일에 쓰지 못함")
            self.torn = None
        rec = {"seq": self.seq + 1, "t": t if t is None or isinstance(t, str) else hms(t), "kind": kind, **kw, "prev": self.prev}   # 들고 있던 줄의 시각은 이미 글이다
        line = json.dumps(rec, ensure_ascii=False)
        data, pos = (line + "\n").encode("utf-8"), self.f.tell()
        try:
            n = 0
            while n < len(data):
                k = self.f.write(data[n:])
                if not k:
                    raise OSError(errno.EIO, "기록 파일에 쓰지 못함")
                n += k
        except OSError:
            try:                                                  # 반만 적힌 줄을 지운다(다음 줄이 그 뒤에 붙으면 읽을 수 없는 줄이 된다)
                self.f.truncate(pos)
                self.f.seek(pos)
            except OSError:
                self.torn = pos                                   # 지우지도 못했다: 다음에 적을 때 다시 해 본다
            raise
        self.seq, self.prev = rec["seq"], hashlib.sha256(line.encode()).hexdigest()[:16]
        self.rows.append(rec)
        if self.echo and kind not in ("gap",):
            print("[%s] %s %s" % (rec["t"] or "--:--:--", kind, json.dumps({k: v for k, v in kw.items() if k not in ("guard", "rows")}, ensure_ascii=False)[:300]), flush=True)
        return rec

    def close(self):
        try:                                                      # 들고 있던 줄을 마지막으로 한 번 더 적어 본다(못 적으면 그대로 닫는다). 버린 줄 수도 여기서 적는다(검토 8)
            self._flush()
            if self.torn is not None:                             # 들고 있는 줄이 없어도 지우지 못한 반쪽 줄은 지워 본다: 남으면 온전한 기록도 '깨짐'으로 읽힌다(검토 8)
                self.f.truncate(self.torn)
                self.torn = None
        except (OSError, ValueError):                             # ValueError: 이미 닫힌 파일
            pass
        self.f.close()


def verify_log(path):
    """줄마다 prev가 앞 줄의 해시와 맞는지. 맞으면 True."""
    prev = "0" * 16
    with open(path, "rb") as f:                                   # 바이트로 읽어 줄마다 푼다: 글로 열면 반쪽 줄이 한글 글자 가운데서 끊긴 파일은 줄을 꺼내는 데서(try 밖) 오류가 났다(검토 8)
        for raw in f:
            try:
                line = raw.decode("utf-8")
                if json.loads(line)["prev"] != prev:
                    return False
            except (ValueError, KeyError, TypeError):             # 읽을 수 없는 줄(지우지 못한 반쪽 줄. UnicodeDecodeError도 ValueError다): 온전하지 않다고만 답한다. 고치기 전에는 오류를 내 그날의 요약을 쓰지 못했다(검토 7)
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
        self.proc, self.ready, self.behind, self.fresh = None, None, None, {}
        if mode == "fast":
            self.env = uv_env()                                   # 하루에 한 번 정한다(다시 띄울 때마다 묻지 않는다)
            self._start(day)

    def ok(self):
        return self.mode != "fast" or bool((self.ready or {}).get("ready") and self.proc and self.proc.poll() is None)

    def _line(self, wait):
        """판정 서버의 한 줄. wait초 안에 없으면 None(멈춘 서버를 끝없이 기다리지 않는다)."""
        return self.proc.stdout.readline() if select.select([self.proc.stdout], [], [], wait)[0] else None

    def _merge(self):
        """아침 준비가 방금 받은 최근 일봉으로 로컬 일봉을 덮는다. 어제 daily.sh를 안 돌렸으면 로컬에는 어제 줄이 없어
        간격을 그제 종가로 재게 된다(2026-12-22 점검: 239일 가운데 39일이 '쉰다'에서 '산다'로 바뀐다)."""
        tail = (self.ready or {}).get("tail") or {}
        self.fresh = {c: {d: tuple(v) for d, v in rows.items()} for c, rows in tail.items()}   # 넣는 돈의 비율도 같은 줄로 잰다(ShadowDay._daily)
        for c, rows in tail.items():
            if c not in DECIDE:                                   # 판정에 안 쓰는 종목(229200)의 줄은 넣는 돈의 비율에만 쓴다
                continue
            D = self.D.setdefault(c, {})
            if max(rows) > max(D, default=""):
                self.behind = "로컬 일봉이 %s까지(방금 받은 것은 %s) — 어제 ./daily.sh를 돌리지 않음. 받은 값으로 채워서 판정한다." % (max(D, default="없음"), max(rows))
            D.update({d: tuple(v) for d, v in rows.items()})

    def prev_wrong(self, day, prev):
        """prev: {이름: 키움이 보낸 전날 종가}. 판정에 쓰는 전날 종가와 다르면 그 목록(자료가 옛것이거나 틀림 → 그날은 쉰다)."""
        base = {k: v[1] for k, v in ((self.ready or {}).get("base") or {}).items()}
        for c in DECIDE:
            ks = [q for q in self.D.get(c, {}) if q < day]
            if ks:
                base[c] = self.D[c][max(ks)][3]
        return ["%s 전날 종가: 자료 %s · 키움 %s" % (k, base[k], p) for k, p in prev.items() if p and base.get(k) and abs(base[k] / p - 1) * 100 > (0.3 if k in DECIDE else 0.1)]

    def gap_z(self, day, opens):
        """233740의 밤사이 간격 ÷ 직전 5일 하루 폭(sim.pupcore와 같은 식)과 그해 기준. 지수 시가 없이도 알 수 있다."""
        D, prm = self.D[DECIDE[0]], self.plan.get(day[:4])
        ks = sorted(q for q in D if q < day)[-5:]
        v5 = vol5_before(D, day)
        if not prm or not v5 or DECIDE[0] not in opens:
            return None, prm
        g = math.log(opens[DECIDE[0]][1] / D[ks[-1]][3]) * 100
        return (g / v5 if abs(g) <= 25 else None), prm

    def _start(self, day):
        self.ready = None                                         # 다시 띄우는 동안 ok()가 참이 되지 않게(옛 ready가 남으면 새 서버의 준비 줄을 판정 답으로 읽는다)
        self.close()
        self.proc = None
        pkl = os.path.join(OUT, "fastpup_%s.pkl" % day)
        env = getattr(self, "env", None) or dict(os.environ, PYTHONPATH=ROOT)
        base = [UV, "run", "--quiet"] + UV_WITH + ["python", "-m", "sim.fastpup"]
        out = None
        if not os.path.exists(pkl):
            try:
                out = subprocess.run(base + ["--prepare", "--day", day], cwd=ROOT, env=env, timeout=180, capture_output=True, text=True)
            except subprocess.TimeoutExpired:
                self.ready = {"ready": False, "error": "준비가 3분을 넘김"}
                return
        if not os.path.exists(pkl):
            self.ready = {"ready": False, "error": "준비 파일을 만들지 못함: %s" % (((out.stdout or "") + (out.stderr or "")).strip().splitlines() or ["시세 조회 실패로 본다"])[-1][:200]}
            return
        self.proc = subprocess.Popen(base + ["--serve", pkl], cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        line = self._line(90)
        try:
            self.ready = json.loads(line or "")
            self._merge()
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
        try:
            self.proc.stdin.write(json.dumps({"day": day, "opens": opens4}) + "\n")
            self.proc.stdin.flush()
            p = json.loads(self._line(10) or "")
        except (OSError, ValueError) as e:                       # 서버가 죽었거나 멈춤 → 그림자 매매까지 같이 죽지 않게
            self.ready = {"ready": False, "error": "판정 서버가 답하지 않음(%s)" % type(e).__name__}
            return None, self.ready["error"]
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
                res["failed"] = True                             # 보통의 쉬는 날과 구별한다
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
            res["failed"] = True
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
        for c, rows in (getattr(decider, "D", None) or {}).items():   # 판정 쪽이 아침 준비에서 방금 받은 일봉으로 채운 것(Decider._merge)을 같이 쓴다:
            if c in self.D and rows:                                  # 전날 daily.sh를 안 돌린 날에도 '늦게 여는 날' 판단(해가 바뀐 첫 거래일)이 옛 일봉으로 가지 않게(팀 8 rollover)
                self.D[c] = rows
        self.opens, self.open_wall, self.last, self.lastp = {}, {}, {}, {}
        self.idx, self.prev, self.no_tick_told = {}, {}, False    # prev: 키움이 보낸 전날 종가
        self.shift = session_shift(day, max((q for q in self.D[DECIDE[0]] if q < day), default=None))
        self.first_t, self.off, self.off_c = None, self.shift[0], self.shift[1]
        self.opened_ev = None                                     # 장 시작 알림(0s의 215 = 3)이 온 시각
        self.decision, self.t_dec = None, None
        self.pos, self.window, self.closing = {}, {}, {}
        self.alt = {"0901": {}, "0905": {}, "dec": {}}            # dec: 판정 직후 첫 체결의 매도호가(산 날이 아니어도 남긴다)
        self.quote = {}
        self.theme_buy = {}
        self.anom, self.gaps, self.sess_seen = [], [], set()
        self.jump = {}                                            # 튄 값이 이어지는지 보는 중인 종목
        self.stop_hit = {}
        self.vwap = {}
        self.n = 0
        self.naver_at, self.early = -1e9, None
        self.book, self._bk_at = None, -1e9                       # 가상 계좌 장부(live/book.py). live()가 붙인다. 없으면 아무 일도 하지 않는다
        self.moved = False                                        # 잠들었다 다른 날 깬 프로세스(live()가 적는다): 끝낼 때 새 날의 시각으로 어제의 장부를 건드리지 않는다
        self.bk_wait = 0.0                                        # 장부를 다시 읽기 전에 쉬는 초(live()가 0.2로 둔다. 받아 둔 틱을 다시 흘릴 때는 쉬지 않는다)
        self.g.new_day()
        log.w(None, "start", day=day, targets=self.targets, watch_n=len(self.watch), guard=self.g.c, latency_s=decider.latency, mode=decider.mode,
              decider_ready=decider.ready, note="주문 API를 부르지 않는다. 가상 주문만 기록한다.")

    def _bk(self, name, *a, **kw):
        """가상 계좌 장부를 부른다. 장부가 죽어도 그림자 매매는 죽지 않는다(장부만 끄고 알린다. 장부 파일은 그대로 둔다)."""
        held = set()                                                                   # 실패한 시도가 이 체결을 보고 만든 주문들(아래)
        while self.book is not None:
            try:
                return getattr(self.book, name)(*a, **kw, **({"redo": held} if held else {}))
            except Exception as e:
                msg = "장부 오류(%s — %s: %s)" % (name, type(e).__name__, str(e)[:160])
                old, self.book, self.bk_errs = self.book, None, getattr(self, "bk_errs", 0) + 1
                make = getattr(self, "book_make", None)
                if isinstance(e, OSError) and make is not None and self.bk_errs <= 3:   # 기록 쓰기 실패 같은 한때의 오류: 파일에 적힌 데서 다시 읽어 이어 간다(두 번 사지 않고, 든 것은 판다. 팀 8 chaos M8)
                    try:                                                               # 셈이 틀렸다는 오류(AssertionError 등)는 이어 가지 않는다: 틀린 장부를 계속 굴리지 않는다
                        if self.bk_wait:
                            time.sleep(self.bk_wait * self.bk_errs)                    # 한때의 쓰기 오류가 가실 틈(0.2 · 0.4 · 0.6초): 쉬지 않으면 세 번이 한순간에 다 쓰인다(검토 3)
                        new = make()
                        new.adopt(old)                                                 # 파일에 없는 것(본 값 · 평가 값 · 걸린 멈춤 · 이미 한 알림)은 이어받는다
                        self.book = new
                    except Exception as e2:
                        msg += " · 다시 읽기도 실패(%s: %s)" % (type(e2).__name__, str(e2)[:80])
                    else:                                                              # 이 알림을 못 적어도 아래의 '다시 한다'는 한다: 그냥 두면 오류가 밖으로 나가 실패한 일이 빠졌다
                        self._note(None, "alert", msg=msg + " → 장부를 파일에서 다시 읽어 이어 간다(%d번째, 세 번까지)" % self.bk_errs)   # (판정 줄부터 쓰기가 세 번 이어 실패하면 일반만 사고 퇴직연금은 말없이 안 샀다. 검토 8)
                        if name == "on_tick":                                          # 같은 체결을 다시 넣는다: 앞의 시도가 이 체결을 보고 만든 주문(파일에 남아 있다)을 이 체결의 값에 셈하지 않게 그 이름을 넘긴다(Book.on_tick의 redo)
                            held |= set(getattr(old, "_made", ()))
                        continue                                                       # 실패한 그 일을 다시 한다: 다시 켠 것과 달리 이 프로세스는 시가 · 판정을 다시 부르지 않는다(검토 2). 주문 이름 · 표시가 두 번 하는 것을 막는다
                self.log.w(None, "alert", msg=msg + " → 오늘은 장부를 끈다. 그림자 매매는 계속한다.")   # 이 줄은 못 적으면 오류를 낸다: 쓰기가 계속 막힌 것이면 프로세스가 죽고 다시 떠서(run_shadow.sh) 장부를 새로 연다
        return None

    def _note(self, t, kind, **kw):
        """알리기만 하는 줄. 적지 못해도 하던 일을 끊지 않는다: 그 줄은 Log가 들고 있다가 다음 줄보다 먼저 적는다(검토 8).
        판정 · 시가 · 가상 주문처럼 장부로 넘길 일이 붙은 줄은 이것을 쓰지 않고 그 자리에서 try/finally로 넘긴다."""
        try:
            self.log.w(t, kind, **kw)
        except OSError:
            pass

    def cont_end(self):
        return sec("152000") + self.off_c

    def close_start(self):
        return sec("152000") + self.off_c

    def feed(self, tk):
        """체결 · 지수 · 사건 하나. 받아들인 체결이 마감 단일가(15:25 ~ 15:40의 첫 체결)면, 그 체결을 다루다 어느 줄에서 오류가 나도 장부에는 넘긴다.
        15:20 뒤의 첫 체결이 곧 마감 단일가라 가상 매도 줄과 같은 체결에서 일어나고, 그 체결은 다시 오지 않는다: 고치기 전에는 매도 줄을 한 번 못 적으면
        장부가 종가를 받지 못해 낮 몫을 든 채 하루를 끝내고 그날의 끝 돈을 틀리게 적었다(검토 8. 다음 날 아침 일봉이 있으면 맞춰지기는 했다)."""
        self._cl = None
        try:
            self._feed(tk)
        finally:
            cl, self._cl = self._cl, None
            if cl is not None:
                if cl[0] not in self.closing:
                    self._bk("on_close", *cl)
                self.closing.setdefault(cl[0], cl[1:])

    def _feed(self, tk):
        if isinstance(tk, tuple):
            if tk[0] == "event":
                if tk[1] == "0s" and str(tk[2].get("215")) == "3" and str(tk[2].get("20", "")).isdigit():
                    self.opened_ev = sec(tk[2]["20"])
                self.log.w(now_sec() if self.live else None, "market_event", type=tk[1], values=tk[2])
            elif tk[0] == "index":
                _, name, t, price, op = tk[:5]
                if len(tk) > 5 and tk[5] and t >= sec("090000") + self.off:   # 장 전에 오는 지수는 어제 값일 수 있다(늦게 여는 날은 여는 시각까지)
                    self.prev.setdefault(name, tk[5])
                if name not in self.idx and op and t >= sec("090000") + self.off:
                    self.idx[name] = op
                    self.log.w(t, "index_open", name=name, open=op, now=price, source="0J")
                if t >= sec("090000") + self.off:
                    self._bk("on_index", name, t, price)
            elif tk[0] in ("idle", "clock"):                       # idle: 붙어 있는데 5초 동안 조용함 · clock: 끊겨서 다시 붙기를 기다리는 동안의 1초 시계(장부의 시계만 돌린다. 판정은 시세가 다시 온 뒤에)
                if tk[0] == "idle":
                    self._try_decide(tk[1])
                if self.book is not None and tk[1] - self._bk_at >= 1:   # 시계로 하는 일은 1초에 한 번
                    self._bk_at = tk[1]
                    if self.g.kill_switch():
                        self._bk("stop_buys", "멈춤 파일(STOP)")
                    self._bk("on_clock", tk[1])
                if tk[0] == "idle" and self.live and self.idx and not self.no_tick_told and tk[1] >= sec("090130") + self.off and not all(k in self.opens for k in DECIDE):
                    self.no_tick_told = True
                    self.log.w(tk[1], "alert", msg="지수는 오는데 %s의 체결이 오지 않음 — 판정하지 못한다(다시 등록을 시도하는 중)" % " · ".join(k for k in DECIDE if k not in self.opens))
            return
        c, t = tk.code, tk.t
        if tk.sess is not None:
            self.sess_seen.add(str(tk.sess))
        if t < sec("090000") or str(tk.sess) in ("1", "3"):       # 장 전 체결(시간외 등)은 시가로 쓰지 않는다. 장구분(290) 1 · 3 = 장 전 · 장 뒤 시간외: 늦게 여는 날에는 9:30대에 온다
            return
        if self.live and t > now_sec() + 120:                     # 벽시계보다 2분 넘게 앞선 시각이 찍힌 체결(시각 칸이 틀림)은 쓰지 않는다. 종가 단일가로 잘못 볼 수 있다
            if sum(1 for x in self.anom if x[2] == "시각이 앞섬") < 5:
                self.log.w(t, "anomaly", code=c, msg="체결 시각이 지금(%s)보다 앞섬 → 버림" % hms(now_sec()), price=tk.price)
            self.anom.append((t, c, "시각이 앞섬"))
            return
        good = tk.price is not None and 0 < tk.price < 1e9 and tk.qty is not None and tk.qty >= 0     # nan은 이 비교를 지나지 못한다
        if tk.pc and c not in self.prev and good:
            self.prev[c] = tk.pc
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
            if t < sec("095500"):
                self.off = self.off_c = 0
            elif not self.off and (self.opened_ev or 0) >= sec("095500") or (tk.op is None and not self.live and not self.off):
                self.off = self.off_c = 3600                      # 표에 없는 늦은 장: 장 시작 알림으로만 안다(받아 둔 틱은 첫 체결 시각으로). 그냥 늦게 붙은 날은 늦은 장이 아니다
            if t > sec("090500") + self.off:
                self._note(t, "late_start", msg="첫 체결이 %s — 장 시작 단일가를 받지 못했다. 체결 기록의 시가 칸(16)으로 판정만 하고, 시가 뒤 %d분이 지났으면 사지 않는다." % (hms(t), self.g.c["buy_window_min"]))
        if not good:
            self.anom.append((t, c, "값 0 이하"))
            self.log.w(t, "anomaly", code=c, msg="값 0 이하", price=tk.price)
            return
        if c in self.last and t < self.last[c]:
            self.anom.append((t, c, "시각 거꾸로"))
            self._note(t, "anomaly", code=c, msg="시각이 거꾸로 감", prev=hms(self.last[c]))
        if c in self.lastp and self.opens.get(c) and t < self.cont_end():
            j = abs(tk.price / self.lastp[c] - 1) * 100
            if j > self.g.c["jump_pct"]:
                self.anom.append((t, c, "값 튐 %.1f%%" % j))
                if sum(1 for x in self.anom if x[1] == c) <= 5:
                    self.log.w(t, "anomaly", code=c, msg="직전 체결보다 %.1f%% 튐 → 새 주문 금지" % j, price=tk.price, prev=self.lastp[c])
                self.g.halt("값 튐 %s %s" % (c, hms(t)))
                self._bk("stop_buys", "값 튐 %s %s" % (c, hms(t)), t + self.g.c["data_cool_sec"])
                # 한두 건만 튄 것은 버리되, 새 값이 이어지면 받아들인다. 그러지 않으면 값이 내려앉은 뒤의 체결을 끝까지 버려 손실 한도 검사가 멈춘다(2026-12-22 고침).
                q = self.jump.get(c)
                if q is None or abs(tk.price / q["px"] - 1) * 100 > self.g.c["jump_pct"]:
                    q = self.jump[c] = {"t": t, "px": tk.price, "n": 0}
                q["n"] += 1
                if q["n"] < self.g.c["jump_accept_n"] or t - q["t"] < self.g.c["jump_accept_sec"]:
                    return
                self.log.w(t, "level_shift", code=c, msg="튄 값이 %d건 · %d초 이어짐 → 새 값으로 받아들인다(새 주문 금지는 그대로)" % (q["n"], t - q["t"]), price=tk.price, prev=self.lastp[c])
            self.jump.pop(c, None)
        if c in self.last and self.opens.get(c) and t < self.cont_end() and c in DECIDE:   # 15:20 ~ 15:30 마감 단일가의 빈 시간은 끊김이 아니다
            gap = t - self.last[c]
            if gap >= self.g.c["gap_warn_sec"]:
                self.gaps.append((self.last[c], t, c))
                stop = gap >= self.g.c["gap_stop_sec"]
                self._note(t, "gap", code=c, frm=hms(self.last[c]), sec=gap, stop=stop,   # 못 적어도 아래의 멈춤은 건다: 그냥 두면 마지막 체결 시각을 고치지 못해 다음 체결이 같은 끊김을 또 적었다(검토 8)
                           msg=("체결이 %d초 끊김 → 새 주문 금지" % gap) if stop else ("체결이 %d초 끊김(경고)" % gap))
                if stop:
                    self.g.halt("체결 %d초 끊김 %s" % (gap, c))
                    self._bk("stop_buys", "체결 %d초 끊김 %s" % (gap, c), t + self.g.c["data_cool_sec"])
        self.last[c], self.lastp[c] = max(t, self.last.get(c, t)), tk.price     # 옛 시각이 찍힌 체결 하나로 다음 체결이 '끊김'이 되지 않게
        if self.book is not None and (self.book.off, self.book.off_c) != (self.off, self.off_c):
            self.book.off, self.book.off_c = self.off, self.off_c   # 첫 체결에서 늦은 장 여부가 바뀌었으면 장부에도
        if not self.live:
            self._bk("on_clock", t)                                # 다시 흘릴 때는 체결 시각이 시계다
        if self.close_start() + 300 <= t < self.close_start() + 1200:   # 15:25 ~ 15:40의 첫 체결 = 마감 단일가. 장부에 넘기고 적어 두는 일은 이 체결을 다 다룬 뒤 feed가 한다(중간에 오류가 나도)
            self._cl = (c, t, tk.price)
        if c not in self.opens and self.first_t is not None and self.first_t <= sec("090500") + self.off and not (tk.op and abs(tk.op - tk.price) > 0.5):
            self.opens[c] = (t, tk.price)
            self.open_wall[c] = now_sec() if self.live else t
            try:                                                  # 기록 줄을 적지 못해도 장부에는 시가를 넘긴다(시가는 이미 정해져 다시 오지 않는다. 검토 7)
                self.log.w(t, "open", code=c, price=tk.price, qty=tk.qty)
            finally:
                self._bk("on_open", c, t, tk.price, True)
        elif c not in self.opens and tk.op:                        # 늦게 붙은 날: 체결 기록의 시가 칸으로(판정 시각은 붙은 뒤라 사지는 못한다)
            self.opens[c] = (sec("090000") + self.off, tk.op)
            self.open_wall[c] = now_sec() if self.live else t
            try:
                self.log.w(t, "open", code=c, price=tk.op, source="0B 시가 칸(시가 뒤에 붙음)")
            finally:
                self._bk("on_open", c, t, tk.op, False)
        if t < self.close_start():
            self._bk("on_tick", c, t, tk.price, tk.ask, tk.bid)     # 걸러진 체결만(값 튐은 위에서 돌아갔다). 판정보다 먼저 불러 장부가 마지막 값을 알게 한다
        for k, at in (("0901", sec("090100")), ("0905", sec("090500"))):   # 판정과 상관없이 9:01 · 9:05에 샀다면의 값
            if c in self.tcodes and c not in self.alt[k] and at + self.off <= t <= at + self.off + 60:   # 1분 넘게 늦은 첫 체결은 그 시각의 값이 아니다(늦게 붙은 날)
                self.alt[k][c] = (t, tk.ask or tk.price, tk.price)
        if tk.ask:
            self.quote[c] = (t, tk.ask, tk.bid)
        if self.t_dec is not None and c in self.tcodes and c not in self.alt["dec"] and self.t_dec <= t <= self.t_dec + 30:
            self.alt["dec"][c] = (t, tk.ask or tk.price, tk.price)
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

    def _watch(self, tk):
        """장 끝 20분 들기 후보: 15:10 뒤 첫 체결의 매도 · 매수 호가와 마감 단일가."""
        c, t = tk.code, tk.t
        if c not in self.theme_buy and sec("151000") + self.off_c <= t <= sec("151100") + self.off_c:   # 1분 넘게 늦은 첫 체결은 15:10의 값이 아니다(연결 끊김)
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
            try:
                self.log.w(self.t_dec, "decision", **self.decision)
            finally:
                self._bk("on_decision", self.decision["go"], self.decision.get("reason"), self.t_dec, t_open, bool(self.decision.get("failed")))
            return
        t0 = max(self.open_wall[k] for k in DECIDE)
        wrong = self.dec.prev_wrong(self.day, self.prev)
        if wrong:                                                 # 전날 종가부터 다르면 간격도 모델도 믿을 수 없다
            self.decision = {"day": self.day, "go": False, "failed": True, "source": "fast", "idx_open": dict(self.idx), "reason": "자료가 옛것이거나 틀림 → 쉰다(%s)" % " / ".join(wrong)}
            self._note(now, "alert", msg=self.decision["reason"])   # 못 적어도 아래의 판정 줄 · 장부까지 간다: 그냥 두면 판정은 정해졌는데 장부도 기록도 그것을 몰랐다(검토 8)
        gz, prm = self.dec.gap_z(self.day, self.opens)
        by_gap = not wrong and gz is not None and gz >= prm["g"]
        if not wrong and (len(self.idx) < 2 or not self.dec.ok()):
            self._early(t_open)
            give_up = now - t0 >= self.g.c["idx_give_up_sec"]
            if by_gap:                                            # 크게 오른 시작: 지수나 모델이 없어도 '산다'가 정해진다(go_b는 둘 중 하나면 산다)
                self.decision = {"day": self.day, "go": True, "pup2": None, "gz": round(gz, 3), "a": prm["a"], "g": prm["g"], "source": "gap", "checks": [],
                                 "reason": "간격 %.2f × 하루 폭 ≥ %.2f(지수 시가를 기다리지 않음)" % (gz, prm["g"]), "idx_open": dict(self.idx)}
            else:
                if len(self.idx) < 2 and now >= max(t0 + self.g.c["idx_wait_sec"], sec("090040") + self.off) and now - self.naver_at >= 5:   # 실시간으로 안 오면 네이버에서, 5초마다 다시
                    self.naver_at = now
                    for name in ("kq", "ks"):
                        if name not in self.idx:
                            v = naver_index_open(self.day, name)
                            if v:
                                self.idx[name] = v
                                self.log.w(t_open, "index_open", name=name, open=v, source="naver")
                if len(self.idx) < 2 or not self.dec.ok():
                    if not give_up:
                        return
                    self.decision = {"day": self.day, "go": False, "failed": True, "source": "fast", "idx_open": dict(self.idx),
                                     "reason": "판정 못 함 → 쉰다(%s)" % ("지수 시가를 받지 못함" if len(self.idx) < 2 else "판정 서버: " + str((self.dec.ready or {}).get("error")))}
        if self.decision is None:
            d = self.dec.decide(self.day, self.opens, self.idx)
            if self.live and "fast" not in d and d.get("pup2") is None and not self.dec.ok() and now - t0 < self.g.c["idx_give_up_sec"]:
                return                                            # 묻는 사이에 판정 서버가 죽음 → 다시 띄운 뒤(prepare_again) 다시 묻는다. 2분이 지나면 '판정 못 함'
            self.decision = d
        self.t_dec = max(t_open, int(now_sec())) if self.live else t_open + self.dec.latency
        self.decision["latency_s"] = round((now_sec() if self.live else self.t_dec) - t_open, 1)
        try:                                                      # 기록 줄을 적지 못해도 장부에는 판정을 넘긴다: 판정은 이미 정해져(self.decision) 다음 체결에서 다시 오지 않는다.
            self.log.w(self.t_dec, "decision", **self.decision)   # 그냥 두면 쓰기 한 번 실패에 장부가 그날의 판정을 영영 모른다(검토 7. 적지 못한 줄은 Log가 들고 있다가 뒤에 적는다)
        finally:
            self._bk("on_decision", self.decision["go"], self.decision.get("reason"), self.t_dec, t_open, bool(self.decision.get("failed")))

    def _early(self, t_open):
        """기록만: 지수 시가를 ETF 시가로 어림해 바로 판정하면 어땠나(팀 5 e: '확실한 날은 바로 산다'의 값과 틀리는지를 새 날로 본다). 판정 · 가상 주문에는 쓰지 않는다."""
        if self.early is not None or not self.live or not self.dec.ok():
            return
        self.early = {}
        try:
            est = {}
            for name, path, c in (("kq", "KOSDAQ", "229200"), ("ks", "KOSPI", "122630")):
                D, E = daily_of(path), self.D.get(c) or daily_of(c)
                if c not in self.opens:
                    c, E, k = "233740", self.D["233740"], EST[name][1] / 2
                else:
                    k = EST[name][1]
                p, q = max(d for d in E if d < self.day), max(d for d in D if d < self.day)
                est[name] = D[q][3] * math.exp(k * math.log(self.opens[c][1] / E[p][3]))
            r = self.dec.decide(self.day, self.opens, est)
            self.early = {"go": r["go"], "pup2": r["pup2"], "gz": r["gz"], "idx_est": {k: round(v, 2) for k, v in est.items()},
                          "sure": r["pup2"] is not None and (r["pup2"] >= r["a"] + 0.04 or r["gz"] >= r["g"] + 0.1),
                          "quotes": {c: self.quote.get(c) for c in self.tcodes}}
            self.log.w(t_open, "early_decision", at=hms(now_sec()), **self.early)
        except Exception as e:                                    # 기록용이라 실패해도 본 판정을 막지 않는다
            self.log.w(t_open, "early_decision", error="%s: %s" % (type(e).__name__, str(e)[:120]))

    def _daily(self, c):
        """넣는 돈의 비율 · 전날 종가를 재는 일봉. 아침 준비가 방금 받은 줄이 로컬 파일보다 새것이면 그 줄로 채운다
        (어제 ./daily.sh를 안 돌린 날: 판정은 Decider._merge가 채워서 맞지만 비율은 그제까지의 5일로 재고 있었다 — 팀 8 in-parity)."""
        D, T = self.D.get(c) or {}, (getattr(self.dec, "fresh", None) or {}).get(c) or {}
        T = {d: v for d, v in T.items() if d < self.day}
        if T and max(T) > max((d for d in D if d < self.day), default=""):
            D = self.D[c] = dict(D, **T)
            self.log.w(None, "alert", msg="%s 로컬 일봉이 옛것 → 아침에 받은 줄(%s까지)로 채워 넣는 돈의 비율을 잰다" % (c, max(T)))
        return D

    def _buy(self, c, t):
        px = max(self.window[c]["px"] or [self.lastp[c]])
        w = (RT.vol_weights([self.day], self._daily(c), live_open=self.opens.get(c, (0, px))[1]) or [None])[0] or 1.0
        alloc = self.g.c["capital_krw"] * self.frac[c] * w
        qty = int(alloc // px)
        ok, why = self.g.check_order("buy", c, qty, t, self.last.get(c))
        late = t - self.opens[c][0] if c in self.opens else None
        if c in self.opens and late is not None and late > self.g.c["buy_window_min"] * 60:
            ok, why = False, why + ["시가 뒤 %d분이 지남" % self.g.c["buy_window_min"]]
        self.pos[c] = {"qty": qty if ok else 0, "buy": px, "buy_t": t, "alloc": alloc, "w": w, "low": px, "blocked": None if ok else why}   # 줄보다 먼저: 줄을 적지 못하면 다음 체결에서 또 사려 들어 같은 줄이 두 번 남는다(검토 7)
        self.log.w(t, "virtual_order", code=c, side="매수", qty=qty, price_assumed=px, type="시장가(가정)", allowed=ok, blocked_by=why,
                   weight=round(w, 3), alloc_krw=round(alloc), sent=False)

    def finish(self):
        if self.live and self.book is not None and not self.moved:   # 연결이 끊긴 채 하루가 끝나면 시계(idle)가 한 번도 안 온다 → 15:39에 할 일(못 판 것 알림)을 여기서라도 한다
            self._bk("on_clock", now_sec())                       # 날이 바뀐 채 끝나는 프로세스는 하지 않는다: now_sec()이 새 날의 시각이라 15:20 ~ 15:30에 깨면 어제의 장부에 '제때 만든 종가 주문'이 생겨 다음 날 어제 종가로 맞춰진다(검토 3 A1)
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
                for k in ("0901", "0905", "dec"):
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
                    self._note(self.last.get(c), "alert", code=c, msg=r["problem"])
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
            self._note(max(self.last.values()), "alert", msg="기록이 %s에 끝남 — 장 마감 단일가를 받지 못했다(연결 끊김으로 본다)." % hms(max(self.last.values())))
            self.no_close = True
        bought = any(r.get("qty") for r in rows)
        pnl = sum(r.get("pnl_krw") or 0 for r in rows)
        self.g.end_day(bought, pnl)
        dec = self.decision or {"go": False, "failed": bool(self.n or self.idx),
                                "reason": "시가를 받지 못해 판정 못 함 → 쉰다" if self.n else "지수는 왔는데 종목 체결을 하나도 받지 못해 판정 못 함 → 쉰다" if self.idx else "체결이 하나도 없음(장이 열리지 않은 날로 보임)"}
        if self.decision is None:
            self._note(max(self.last.values()) if self.last else None, "decision", go=False, reason=dec["reason"])
        summary = {"day": self.day, "ticks": self.n, "first": hms(self.first_t) if self.first_t else None,
                   "last": hms(max(self.last.values())) if self.last else None, "session_offset_h": self.off // 3600,
                   "decision": {k: dec.get(k) for k in ("go", "reason", "pup2", "gz", "a", "g", "source", "latency_s", "took_ms", "idx_open", "checks", "failed")}, "early": self.early,
                   "t_decision": hms(self.t_dec) if self.t_dec else None, "rows": rows, "theme_eod": th, "no_theme": None if th or not self.watch else "15:10 ~ 15:11의 체결이나 종가를 받지 못해 기록 없음(연결 끊김)", "anomalies": len(self.anom), "gaps": len(self.gaps),
                   "halted": self.g.halt_reason, "consec_loss": self.g.consec_loss, "no_close": getattr(self, "no_close", False), "sess_seen": sorted(self.sess_seen)}
        summary["book"] = self._bk("finish") if (self.n or self.idx) else None   # 체결도 지수도 오지 않은 날(휴장일)은 장부의 하루로 세지 않는다(팀 8 rollover)
        if not (self.n or self.idx):
            self._bk("last_call")                                 # 세지는 않아도, 적지 못한 알림은 마지막으로 적어 보고 장부 파일에 남긴다(검토 7: 밤 몫을 든 채 온종일 못 붙은 장날)
        self._note(None, "end", **{k: v for k, v in summary.items() if k not in ("rows", "theme_eod")}, rows=rows, theme_eod=th)   # 하루의 마지막 줄들은 못 적어도 요약 파일은 쓴다(닫을 때 한 번 더 적어 본다. 검토 8)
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
    if s.get("restarted"):
        print("   이 날은 프로그램이 %d번 다시 떴다 — 이 요약은 마지막에 뜬 것의 기록뿐(앞에서 한 판정 · 가상 매수는 빠짐). 온 하루는 장 뒤 맞대기와 가상 장부를 본다" % s["restarted"])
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
    elif s.get("no_theme"):
        print("   장 끝 20분 들기: " + s["no_theme"])
    if s["anomalies"] or s["gaps"] or s["halted"]:
        print("   값 이상 %d · 끊김 %d · 그날 멈춤: %s" % (s["anomalies"], s["gaps"], s["halted"]))
    print("   기록: %s (해시 사슬 %s%s)" % (s["log"], "온전" if s["log_ok"] else "깨짐", " · 끝내 적지 못한 줄 %d개" % s["log_unwritten"] if s.get("log_unwritten") else ""))


CLOSED_AFTER = 1800                  # 붙어서 듣고 있었는데 체결도 지수도 없던 정규장 시간이 이만큼(30분) 쌓여야 '장이 열리지 않은 날'로 본다


def closed_day(n_ticks, n_idx, ever_connected, now, test=False, off=0, silent=0):
    """10:30(늦게 여는 날은 11:30)이 지나도록 체결도 지수도 없을 때: 붙어서 30분 넘게 들었는데도 없으면 "closed"(장이 열리지 않은 날 → 끝낸다),
    한 번도 못 붙었으면 "never"(망 · IP 문제 → 계속 붙어 본다), 붙기는 했지만 아직 30분을 듣지 못했으면 None(더 듣는다).
    silent: 이 프로세스가 붙어서 듣는 동안 조용했던 정규장 시간(초, Silence가 센다). 고치기 전에는 시각과 '붙은 적이 있는가'만 봤다:
    ① 아침 내내 IP 미등록(8050)이나 망 문제면 10:30에 '쉬는 날'로 알고 끝나, 뒤늦게 풀려도 15:19 밤 판정과 매도를 놓쳤다.
    ② 10:30 뒤에 뜬 프로세스(장중에 죽어 다시 뜬 것 · 늦게 깬 맥 · 모의 서버 등록을 되돌린 뒤)는 붙자마자 받은 것이 0이라 그 자리에서 '쉬는 날'로 알고 끝났다(팀 8 검토 F0)."""
    if n_ticks or n_idx or test or now <= sec("103000") + off:
        return None
    if not ever_connected:
        return "never"
    return "closed" if silent >= CLOSED_AFTER else None


class Silence:
    """붙어서 듣고 있었는데 체결도 지수도 없던 정규장 시간(초)을 센다. '장이 열리지 않은 날'은 이 프로세스가 직접 본 것으로만 정한다.
    끊겨서 다시 붙기를 기다린 시간, 정규장 밖(9:00:30 전 · 15:19:30 뒤)의 시간, 맥이 잠들어 있던 시간은 세지 않는다(한 번에 10초까지만 더한다).
    쉬는 날에는 붙음(40초 조용) → 끊고 다시 붙음을 되풀이하므로 8:35에 뜬 프로세스는 10:10쯤 30분이 차고 10:30에 끝난다. 시장 전체가 30분 멈춘 때(서킷브레이커)에 다시 뜬 프로세스는 15분쯤만 쌓인다."""

    def __init__(self):
        self.s, self.at, self.conn = 0.0, None, False

    def step(self, x, now, quiet, shift=(0, 0), mono=None):
        """받은 것 하나마다 부른다. quiet: 아직 체결도 지수도 못 봤는가. → 쌓인 초"""
        m = time.monotonic() if mono is None else mono
        if self.conn and self.at is not None and quiet and sec("090030") + shift[0] <= now <= sec("151930") + shift[1]:
            self.s += min(max(m - self.at, 0.0), 10.0)
        self.at = m
        if isinstance(x, tuple) and x[0] == "event" and x[1] in ("connected", "disconnected"):
            self.conn = x[1] == "connected"
        return self.s


class Beat:
    """심장 박동: 밖에서(live/health.py · 장 전 점검) '지금 받고 있는가 · 판정 준비가 됐는가 · 멈춤이 걸렸는가'를 볼 수 있게 5초에 한 번 상태를 파일에 남긴다.
    쓰다 실패해도 그림자 매매는 계속한다."""

    def __init__(self, path, every=5.0):
        self.path, self.every, self.at, self.conn, self.ever, self.told = path, every, -1e9, None, False, False      # ever: 오늘 한 번이라도 붙었는가

    def write(self, day, sd, dec, n_notes, force=False):
        if not force and time.monotonic() - self.at < self.every:
            return False
        self.at = time.monotonic()
        try:
            st = {"day": day, "pid": os.getpid(), "ts": round(time.time(), 1), "at": hms(now_sec()), "conn": self.conn, "ticks": sd.n,
                  "last_tick": {c: hms(t) for c, t in sd.last.items()}, "decider_ok": bool(dec.ok()), "decided": sd.decision is not None,
                  "go": (sd.decision or {}).get("go"), "halted": bool(sd.g.halted), "halt_reason": sd.g.halt_reason, "conn_problems": n_notes}
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False)
            os.replace(self.path + ".tmp", self.path)
            return True
        except Exception:
            return False


def open_book(make, log, tries=3, sleep=time.sleep):
    """가상 장부를 연다. 여는 중의 한때의 쓰기 오류(디스크 · 입출력)면 1초 뒤 다시(세 번까지): 한 번의 오류로 그날 내내 장부 없이 돌면 든 것을 팔지 못한다.
    여는 일은 몇 번을 다시 해도 같다(죽었다 다시 켠 것과 같다). 장부 파일이 깨졌거나 셈이 틀렸다는 오류는 다시 하지 않는다."""
    for i in range(tries):
        try:
            return make()
        except OSError as e:
            if i == tries - 1:
                raise
            log.w(None, "alert", msg="장부를 여는 중 쓰기 오류(%s: %s) — 1초 뒤 다시(%d번째)" % (type(e).__name__, str(e)[:120], i + 1))
            sleep(1)


def earlier_logs(path):
    """같은 날 앞서 뜬 프로세스의 기록들(이름순). path: 이 프로세스의 기록. 장중에 죽어 다시 뜬 날에는 요약이 마지막 프로세스의 것뿐이라는 것을 남긴다."""
    d, me = os.path.dirname(path), os.path.basename(path)
    head = me[:len("shadow_YYYYMMDD_live")]
    try:
        return sorted(x for x in os.listdir(d) if x.startswith(head) and x.endswith(".jsonl") and x != me)
    except OSError:
        return []


def off_day(d):
    """장이 열리지 않는 날인가: 주말이거나 휴장일 표(live/preflight.py, 어림한 음력 휴장일도)에 있으면 True, 아니면 False. 표를 읽지 못하면 None(모름).
    가상 장부가 '팔았어야 할 날을 넘겼는가 · 그날을 하루로 세는가'를 가릴 때 쓴다(일봉이 아직 없어도 가릴 수 있게)."""
    try:
        import datetime
        from live.preflight import KRX_OFF, KRX_OFF_GUESS, KRX_OFF_UNTIL
        if datetime.date(int(d[:4]), int(d[4:6]), int(d[6:8])).weekday() >= 5 or d in KRX_OFF or d in KRX_OFF_GUESS:
            return True
        return None if d > KRX_OFF_UNTIL else False               # 표가 끝난 뒤의 평일은 모른다(일봉으로 가린다)
    except Exception:
        return None


def server_refusal(mode, describe=None):
    """그림자 매매는 실전 서버의 시세로만 돈다. 고른 서버가 실전이 아니면 거절하는 글, 괜찮으면 None(팀 8 launch F2).
    kiwoomcli setup으로 모의 키를 등록하면 '현재 프로필'이 모의로 바뀌고, 프로필을 고르지 않는 이 프로그램은 말없이 모의 서버에 붙는다.
    --mode를 손으로 준 것은 일부러 한 것으로 본다. SDK · 등록이 없을 때는 가르지 않는다(아래의 연결이 알린다)."""
    if mode:
        return None
    try:
        from collect import kiwoom_real as KR
        if describe is None:
            from kiwoom import describe_selection as describe
        return KR.refusal(describe().mode)
    except Exception:
        return None


def lock_owner(f):
    """자물쇠 파일에 적힌 주인: ("시험" | "진짜", pid 글자). 적힌 것이 없거나 읽지 못하면 None."""
    try:
        f.seek(0)
        w = f.read(60).split()
    except (OSError, ValueError):
        return None
    return ("시험" if w[0] == "test" else "진짜", w[1]) if len(w) >= 2 and w[0] in ("test", "real") and w[1].isdigit() else None


def live(a, targets, watch):
    day = time.strftime("%Y%m%d")
    if time.localtime().tm_wday >= 5 and not a.test:
        print("%s 주말이라 돌리지 않습니다(시험은 --test)." % day)
        return
    why = server_refusal(a.mode)
    if why:
        print("!! %s %s" % (time.strftime("%H:%M:%S"), why), flush=True)
        sys.exit(3)                                               # run_shadow.sh는 3을 '죽음'이 아니라 '되돌릴 때까지 1분마다 다시 봄'으로 읽는다
    os.makedirs(OUT, exist_ok=True)
    # 하나만 뜨게(run_shadow.sh의 pgrep은 띄우는 순간에 한 번뿐이고, 손으로 띄우면 거치지도 않는다). 시험 실행(--test)도 같은 자물쇠를 쥔다:
    # 실시간 연결은 키 하나에 하나라 시험과 진짜가 같이 붙으면 서로 끊는다(검토 4 b2. 고치기 전에는 live_test.lock을 따로 써서 둘이 같이 붙었다). 기록 이름만 따로 쓴다
    lock = open(os.path.join(OUT, "live.lock"), "a+")
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        who = lock_owner(lock)
        print("%s 그림자 매매가 이미 돌고 있습니다(%s%s). 끝냅니다." % (time.strftime("%H:%M:%S"), lock.name, " · %s 실행 pid %s" % who if who else ""), flush=True)
        lock.close()
        sys.exit(4)                                               # run_shadow.sh는 4를 '죽음'도 '스스로 끝냄'도 아닌 '이미 도는 것이 있어 그만둠'으로 읽는다(검토 3 D1: 0이면 '장중에 끝남' 알림이 잘못 뜬다)
    try:                                                          # 누가 쥐고 있는지 적어 둔다(뒤에 뜬 쪽의 안내에만 쓴다. 못 적어도 자물쇠는 쥐고 있다)
        lock.seek(0)
        lock.truncate()
        lock.write("%s %d\n" % ("test" if a.test else "real", os.getpid()))
        lock.flush()
    except OSError:
        pass
    stop_s = sec(a.until)
    # 시험 실행(--test)은 그날의 실제 기록과 이름을 따로 쓴다: 같은 이름이면 그날의 원본 · 요약을 덮고, 읽는 쪽이 그날을 '장중에 다시 뜬 날'로 읽는다(검토 3 D3)
    rec = os.path.join(OUT, ("test_record_%s.jsonl" if a.test else "live_record_%s.jsonl") % day)
    log = Log(os.path.join(OUT, "shadow_%s_%s.jsonl" % (day, "test" if a.test else "live")), unique=True)
    log.echo = True
    before = [] if a.test else earlier_logs(log.path)             # 오늘 앞서 뜬 프로세스의 기록(장중에 죽어 다시 뜬 날)
    if before:
        log.w(None, "alert", msg="오늘 %d번째로 뜬 프로세스 — 앞의 기록(%s)에 이어 받는다. 이 프로세스의 요약에는 앞에서 한 판정 · 가상 매수가 빠진다(가상 장부는 파일에서 이어 간다. 온 하루는 장 뒤 맞대기가 다시 셈한다)"
              % (len(before) + 1, " · ".join(before)))
    holiday = None
    try:                                                          # 휴장일 표(live/preflight.py). 표는 다시 붙기를 드물게 하는 데만 쓴다: 끝내지 않는다(표가 틀려도 놓치지 않게)
        from live.preflight import KRX_OFF
        holiday = None if a.test else KRX_OFF.get(day)
    except Exception:
        pass
    if holiday:
        print("휴장일 표에 있는 날(%s): 붙어서 듣되 조용해도 5분에 한 번만 다시 붙는다. 체결이 오면 평소처럼 돈다" % holiday, flush=True)
    dec = Decider("fast", 0, day)
    print("판정 서버: %s" % json.dumps({k: v for k, v in (dec.ready or {}).items() if k != "tail"}, ensure_ascii=False), flush=True)
    if dec.behind:
        print("!! " + dec.behind, flush=True)
        log.w(None, "alert", msg=dec.behind)
    try:
        from kiwoom import describe_selection
        sel = describe_selection(a.mode or None)
        print("키움 연결: %s 서버(등록 별칭 %s) · 시세만 받는다" % ("실전" if sel.mode == "real" else "모의", sel.profile or "-"), flush=True)
    except Exception as e:
        print("키움 등록 확인 실패: %s" % e, flush=True)
    guard = Guard({"capital_krw": a.capital})
    sd = ShadowDay(day, targets, watch, dec, guard, log, live=True)
    try:                                                          # 가상 계좌 장부(주문 없음). 못 열면 장부 없이 돈다
        from live import book as BOOK

        def last_close(c):
            D = sd._daily(c) or daily_of(c)
            ks = [q for q in D if q < day]
            return (D[max(ks)][3], max(ks)) if ks else None          # (값, 그 일봉의 날): 장부가 옛 일봉을 가려낸다

        def close_of(c, d):
            """그날의 종가(없으면 None). 장부가 간 마지막 날이 가장 새 일봉보다 앞일 때(프로그램이 하루 넘게 쉼)만 장부가 묻는다(검토 4 a2)."""
            D = sd._daily(c) or daily_of(c)
            return D[d][3] if d in D and d < day else None

        def make_book():
            return BOOK.Book(os.path.join(OUT, "book_test.json" if a.test else "book_live.json"), day, a.capital, prev_close=last_close,   # 시험으로 돌릴 때는 실제 장부를 건드리지 않는다
                             weight=lambda c: (RT.vol_weights([day], sd._daily(c) or daily_of(c), live_open=1.0) or [None])[0],
                             night=(dec.ready or {}).get("night"), note=lambda kind, t, **kw: log.w(t, kind, **kw), shift=(sd.off, sd.off_c), late=now_sec() > sec("090000") + sd.off,
                             closed=off_day, close_of=close_of)
        sd.book = open_book(make_book, log)
        sd.book_make = make_book                                    # 장부가 기록 쓰기 오류로 멈추면 파일에서 다시 읽어 이어 간다(ShadowDay._bk)
        sd.bk_wait = 0.2
    except Exception as e:
        log.w(None, "alert", msg="장부를 열지 못해 장부 없이 돈다(%s: %s)" % (type(e).__name__, str(e)[:200]))
    notes = []
    codes = sd.codes
    if sd.off_c and a.until == "154000":
        stop_s += sd.off_c                                        # 수능일은 16:30에 닫는다
    if sd.off:
        print("한 시간 늦게 여는 날로 본다(닫는 시각은 %s)" % ("16:30" if sd.off_c else "15:30"), flush=True)

    async def prepare_again():
        """아침 준비(시세 조회 · 모델 배우기)가 실패했거나 판정 서버가 죽었으면 판정할 때까지 20초마다 다시 한다. 시세를 받는 일은 멈추지 않는다."""
        while sd.decision is None:
            if not dec.ok():
                await asyncio.to_thread(dec._start, day)
                log.w(now_sec(), "prepare_retry", ready={k: v for k, v in (dec.ready or {}).items() if k != "tail"})
                if sd.book is not None and not sd.book.night:
                    sd.book.night = (dec.ready or {}).get("night")   # 아침 준비가 늦게 됐으면 밤 판정 재료도 그때 넣는다
            await asyncio.sleep(5 if dec.ok() else 20)

    async def go():
        keep = asyncio.create_task(prepare_again())
        try:
            await feed_all()
        finally:
            keep.cancel()

    beat = Beat(os.path.join(OUT, "heartbeat_test.json" if a.test else "heartbeat.json"))

    async def feed_all():
        errs, sil, fails = 0, Silence(), 0
        async for x in live_source(codes, watch if not a.no_watch else [], a.mode, rec, stop_s, notes, (sd.off, sd.off_c), day, holiday):
            if isinstance(x, tuple) and x[0] == "event" and x[1] in ("connected", "disconnected"):
                beat.conn, beat.ever = x[1], beat.ever or x[1] == "connected"
                fails += x[1] == "disconnected"
            beat.write(day, sd, dec, len(notes))
            try:
                sd.feed(x)
            except Exception as e:                                # 한 건의 처리 오류로 하루 기록이 죽지 않게(원본은 이미 적혔다)
                errs += 1
                if errs <= 20:
                    log.w(now_sec(), "alert", msg="체결 처리 오류 %d번째(%s: %s) — 건너뛰고 계속 받는다" % (errs, type(e).__name__, str(e)[:160]))
            silent = sil.step(x, now_sec(), not (sd.n or sd.idx), (sd.off, sd.off_c))
            why = closed_day(sd.n, len(sd.idx), beat.ever, now_sec(), a.test, sd.off, silent)
            if why == "closed":                                   # 여는 시각 뒤 1시간 30분(보통 날 10:30, 늦게 여는 날 11:30)이 지났고, 붙어서 30분 넘게 들었는데 체결도 지수도 없으면 쉬는 날
                log.w(now_sec(), "alert", msg="%s이 지났고 붙어서 %d분을 들었는데 체결도 지수도 없음 — 장이 열리지 않은 날로 보고 끝낸다." % (hms(sec("103000") + sd.off)[:5], silent // 60))
                return
            if why == "never" and not beat.told and fails >= 3:   # 한 번도 붙지 못했다: 쉬는 날이 아니라 망 · IP 문제다 → 끝내지 않고 계속 붙어 본다(늦게라도 붙으면 밤 판정 · 매도는 한다)
                beat.told = True                                  # 방금 뜬 프로세스(10:30 뒤에 다시 뜬 것)가 처음 한두 번 못 붙은 것은 알리지 않는다: 세 번째 실패부터
                log.w(now_sec(), "alert", msg="%s이 지났는데 이 프로세스는 키움에 한 번도 붙지 못함(%d번 해 봄) — 쉬는 날이 아니라 망이나 IP 등록(8050) 문제로 본다. 끝내지 않고 계속 붙어 본다."
                      % (hms(sec("103000") + sd.off)[:5], fails))
    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        log.w(now_sec(), "alert", msg="사용자가 멈춤(Ctrl-C)")
    except BaseException:                                         # 죽어 나가는 길(쓰기가 연달아 실패 등): 들고 있던 줄을 한 번 더 적어 보고 닫는다. 그냥 두면 메모리의 줄이 프로세스와 같이 사라진다(검토 8)
        log.close()
        raise
    finally:
        dec.close()
    if today() != day:                                            # 잠들었다 다른 날 깬 프로세스: 어제의 하루를 새 날의 시각 없이 닫는다(새 날의 프로그램은 run_shadow.sh가 띄운다)
        sd.moved = True
        log.w(None, "alert", msg="날이 바뀐 뒤에 끝남(%s → %s. 잠들었다 깸) — 어제의 장부는 지금 시각으로 건드리지 않는다. 든 것이 있으면 새로 뜨는 프로그램이 판다" % (day, today()))
    s = sd.finish()
    s["connection_notes"] = notes
    if before:
        s["restarted"], s["earlier_logs"] = len(before), before    # 이 요약은 마지막에 뜬 프로세스의 것뿐이다(앞에서 한 가상 매수는 빠져 있다)
    log.close()
    s["log"], s["log_ok"] = log.path, verify_log(log.path)
    if log.late or log.lost or log.unfit:                         # 끝까지 적지 못한 줄이 있으면 그 수를 남긴다(해시 이음은 맞아도 줄이 빠진 기록이다)
        s["log_unwritten"] = len(log.late) + log.lost + log.unfit
    json.dump(s, open(os.path.join(OUT, "summary_%s_%s.json" % (day, "test" if a.test else "live")), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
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
