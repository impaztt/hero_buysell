#!/usr/bin/env python3
"""ETF 날 고르기 · 들고 가기 전략 시험대(§4-49): 같은 자료 · 같은 비용 · 같은 채점으로 전략 파일을 잰다.

  python -m sim.day_eval sim/day_strats/base_cal2.py               기본값(PARAMS)으로 2022-01 ~ 끝, 해마다 · 합
  python -m sim.day_eval sim/day_strats/base_cal2.py --wf          GRID를 해마다 그 앞의 해들로만 골라(walk-forward) 2022 ~ 2026
  python -m sim.day_eval S.py --params '{"a": 0.55}' --account pen --cost2 --json out.json --from 20220101 --to 20261221

자료(모두 collect/data, 저장소에 없음)
  etf/<종목>.csv   네이버 일봉(2019-11 ~, 인버스 제외 1,159개, etf/list.json에 이름 · 구분 tab · 거래대금)
  long/KOSPI.csv · KOSDAQ.csv   지수 일봉
  pup_233740.json · pup_122630.json   그날 아침의 판단 값(pup2 · gap · vol5 · gap_other …, 그날 시가가 있어야 정해짐)
  rethink.json     새 기본 규칙의 해마다 기준(a · g)

전략 파일: PARAMS(기본값 사전), GRID(선택, {이름: [값, …]}, 조합 300개까지), make(params) → 객체. 객체는 아래를 가질 수 있다.
  at_preopen(day, V) 장 시작 전(그날 시가를 모른다). Buy → 그날 시가 단일가에 산다. Sell → 시가 단일가에 판다.
  at_open(day, V)    9시 시가가 찍힌 뒤(판정). Buy → 9시 1분쯤 = 시가 × (1 + 늦게 사는 비용). Sell → 시가 × (1 − 같은 비용).
  at_close(day, V)   장 끝 무렵. V에 그날 고가 · 저가 · 종가가 보인다(15:10 ~ 15:19 값으로 근사).
                     그래서 Buy · Sell은 종가 ± CLOSE_SLIP(호가 반 칸 + 0.05%)으로 친다. 종가를 보고 정하는 신호는 1분봉(2025-12 ~)으로 따로 확인할 것.
  Buy(code, w, exit="close" | ("close", n) | ("open", n) | None, stop=None, take=None, tag="")
     w = 그때 가진 돈(직전에 매긴 값) 가운데 넣을 비율. exit: "close" 그날 종가(시가에 산 것만), ("close", n) 산 날 뒤 n번째 거래일 종가,
     ("open", n) n번째 거래일 시가 단일가, None 전략이 Sell할 때까지(최대 MAX_HOLD일). stop · take = 산 값 대비 % (예: stop=3 → −3%에서 판다).
     같은 날 손절 · 익절이 둘 다 닿으면 손절로 본다. 시가가 이미 넘어가 있으면 시가에 판다. 판 값은 호가 반 칸 불리하게.
  Sell(pos_id)       V.positions()의 id. 부른 때(장 시작 전 / 9시 1분 / 장 끝)의 값으로 판다.

막는 것(결과를 부풀리지 않으려고)
  · 그날 자료가 없거나, 직전 20일 평균 거래대금이 MIN_AMT(기본 10억 원) 미만인 종목은 사지 못한다(rejected로 센다).
  · 계좌: gen 일반(인버스 제외 전부, 넣는 비율 합 ≤ 1, 해외 · 채권 · 원자재 · 기타형 이익의 15.4% 세금),
          pen 퇴직연금(이름으로 어림한 가능 종목만, 채권형 말고는 합 ≤ 0.7, 전체 ≤ 1, 세금 없음). 넘치면 새 주문을 줄인다(clipped).
  · 수수료 각 0.015%. --cost2는 수수료와 늦게 사는 비용 · 종가 비용을 모두 두 배로.
  · 시가 뒤(at_open)에는 직전 20일 평균 거래대금이 MIN_AMT 이상인 종목의 오늘 시가만 보인다(거래가 적은 ETF의 네이버 시가는 9시 뒤 첫 체결이라).
  · --wf: --params는 GRID에 없는 열쇠에만 덮어 쓴다. 점수가 같으면 거래가 적은 쪽, 그래도 같으면 GRID에서 뒤의 값(조심스러운 값을 뒤에 둔다). 조합마다 2020-01 ~ 끝을 한 번 돌리고, 시험하는 해 Y의 조합은 2020 ~ Y−1의 성적(로그 수익 합)만으로 고른다. 2022 ~ 2026을 이어 붙여 채점.
"""
import argparse
import array
import csv
import importlib.util
import itertools
import json
import math
import multiprocessing as mp
import os
import pickle
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "collect", "data")
CACHE = os.path.join(DATA, "day_eval_cache.pkl")
FEE = 0.015           # %, 한쪽
SLIP_K = 0.027        # 9시 1분쯤 사는 비용 = SLIP_K × 직전 5일 하루 폭 + 호가 반 칸 (§4-36)
CLOSE_EXTRA = 0.05    # %, 종가를 보고 정하는 값의 어긋남 어림 + 호가 반 칸
TAX = 15.4
MIN_AMT = 10.0        # 억 원
MAX_HOLD = 60
NAN = float("nan")


def tick(p):
    return 5 if p >= 2000 else 1


def half_tick(p):
    return 0.5 * tick(p) / p * 100


def pension_ok(name):
    from sim.etf_scan import pension_ok as f
    return f(name)


class Buy:
    __slots__ = ("code", "w", "exit", "stop", "take", "tag")

    def __init__(self, code, w, exit="close", stop=None, take=None, tag=""):
        self.code, self.w, self.exit, self.stop, self.take, self.tag = str(code), float(w), exit, stop, take, tag


class Sell:
    __slots__ = ("pid",)

    def __init__(self, pid):
        self.pid = pid


# ---------------------------------------------------------------- 자료
class Data:
    def __init__(self):
        L = json.load(open(os.path.join(DATA, "etf", "list.json"), encoding="utf-8"))
        self.meta = {x["code"]: {"name": x["name"], "tab": int(x["tab"]), "pension": bool(pension_ok(x["name"]))} for x in L}
        raw = {}
        for c in self.meta:
            p = os.path.join(DATA, "etf", c + ".csv")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    raw[c] = {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])) for r in csv.DictReader(f)
                              if float(r["o"]) > 0 and float(r["c"]) > 0}
        cal = sorted(set(raw.get("069500", {})) | set(raw.get("229200", {})))
        self.days = cal
        self.pos = {d: i for i, d in enumerate(cal)}
        n = len(cal)
        self.o, self.h, self.l, self.c, self.v, self.vol5, self.amt = {}, {}, {}, {}, {}, {}, {}
        for code, R in raw.items():
            A = [array.array("d", [NAN]) * n for _ in range(5)]
            for d, t in R.items():
                i = self.pos.get(d)
                if i is not None:
                    for k in range(5):
                        A[k][i] = t[k]
            self.o[code], self.h[code], self.l[code], self.c[code], self.v[code] = A
            v5 = array.array("d", [NAN]) * n
            am = array.array("d", [NAN]) * n
            rng, val = [], []
            for i in range(n):
                if rng:
                    q = rng[-5:]
                    v5[i] = sum(q) / len(q) if len(q) >= 3 else NAN
                    w = val[-20:]
                    am[i] = sum(w) / len(w) if len(w) >= 5 else NAN
                oo, hh, ll, cc, vv = A[0][i], A[1][i], A[2][i], A[3][i], A[4][i]
                if oo == oo:
                    rng.append((hh - ll) / oo * 100)
                    val.append(cc * vv / 1e8)
            self.vol5[code], self.amt[code] = v5, am
        self.idx = {}
        for name in ("KOSPI", "KOSDAQ"):
            p = os.path.join(DATA, "long", name + ".csv")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    self.idx[name] = {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}
        self.pup = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
        pk = os.path.join(DATA, "pup_122630.json")
        self.pupk = json.load(open(pk, encoding="utf-8")) if os.path.exists(pk) else {}
        rt = os.path.join(DATA, "rethink.json")
        self.plan = {y: {"a": v["a"], "g": v["g"]} for y, v in json.load(open(rt, encoding="utf-8"))["params"]["B"].items()} if os.path.exists(rt) else {}
        self._vwref = {}

    def vw_ref(self, code, year):
        """그 종목의 앞 2년(year−2, year−1) 하루 폭(직전 5일 평균)의 가운데 값. 60일이 안 되면 None."""
        k = (code, year)
        if k not in self._vwref:
            v5 = self.vol5.get(code)
            lo = str(int(year) - 2)
            vals = [] if v5 is None else [v5[i] for i, d in enumerate(self.days) if lo <= d[:4] < year and v5[i] == v5[i]]
            if len(vals) < 300:
                # etf 일봉은 2019-11부터라 2020 · 2021년은 앞 2년이 모자란다(2020년이 늘 1이 되던 문제, 2026-12-21 검증에서 고침).
                # long/<종목>.csv(2018 ~, 주요 10종목)가 있으면 그것으로 앞 2년을 채운다.
                p = os.path.join(DATA, "long", code + ".csv")
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        R = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"])) for r in csv.DictReader(f) if float(r["o"]) > 0]
                    rng = [(h - l) / o * 100 for _, o, h, l in R]
                    lv = [sum(rng[j - 5:j]) / 5 for j in range(5, len(R)) if lo <= R[j][0][:4] < year]
                    if len(lv) > len(vals):
                        vals = lv
            self._vwref[k] = st.median(vals) if len(vals) >= 60 else None
        return self._vwref[k]


def load_data():
    """한 번 읽은 자료는 collect/data/day_eval_cache.pkl에 둔다(etf 폴더 · 판단 파일이 바뀌면 다시 읽는다)."""
    srcs = [os.path.join(DATA, "etf", "list.json"), os.path.join(DATA, "pup_233740.json"), os.path.join(DATA, "rethink.json"),
            os.path.join(DATA, "etf", "069500.csv"), os.path.join(DATA, "etf", "233740.csv")]
    stamp = [os.path.getmtime(p) if os.path.exists(p) else 0 for p in srcs]
    for sub in ("etf", "long"):                      # 폴더 안 어느 파일이 바뀌어도 다시 읽는다(검증에서 발견: 지수 · 다른 ETF만 바뀌면 옛 자료를 씀)
        d = os.path.join(DATA, sub)
        stamp.append(max((e.stat().st_mtime for e in os.scandir(d) if e.name.endswith(".csv")), default=0) if os.path.isdir(d) else 0)
    stamp.append(os.path.getmtime(os.path.join(DATA, "pup_122630.json")) if os.path.exists(os.path.join(DATA, "pup_122630.json")) else 0)
    for sub in ("etf", "long"):                      # 고친 때가 그대로인 채 내용이 바뀐 파일(되돌린 파일 · 때를 지키는 복사)도 알아채게 크기의 합을 더한다
        d = os.path.join(DATA, sub)
        stamp.append(sum(e.stat().st_size for e in os.scandir(d) if e.name.endswith(".csv")) if os.path.isdir(d) else 0)
    here = os.path.dirname(os.path.abspath(__file__))
    stamp += [os.path.getmtime(os.path.join(here, n)) for n in ("day_eval.py", "etf_scan.py", "rethink.py") if os.path.exists(os.path.join(here, n))]   # 계산을 고치면 다시 읽는다
    if os.path.exists(CACHE):
        try:
            with open(CACHE, "rb") as f:
                s, D = pickle.load(f)
            if s == stamp:
                return D
        except Exception:
            pass
    D = Data()
    with open(CACHE + ".tmp", "wb") as f:           # 다 쓴 뒤에 바꿔치기(쓰는 도중에 읽거나 죽어도 반쪽 파일이 남지 않는다)
        pickle.dump((stamp, D), f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(CACHE + ".tmp", CACHE)
    return D


# ---------------------------------------------------------------- 전략이 보는 창(뒤의 자료를 보지 못한다)
class View:
    PHASES = ("preopen", "open", "close")

    def __init__(self, D, book, account, min_amt):
        self.D, self.book, self.account, self.min_amt = D, book, account, min_amt
        self.i, self.day, self.phase = 0, None, "preopen"
        self.strict = not os.environ.get("DAY_EVAL_LOOSE_OPEN")

    def _ok(self, k):
        return k > 0 or (k == 0 and self.phase != "preopen")

    def bar(self, code, k=0):
        """k거래일 앞의 (시, 고, 저, 종, 량). k=0 오늘: 장 시작 전 None, 시가 뒤 (시, None, None, None, None), 장 끝 전부. 자료 없으면 None."""
        j = self.i - k
        if j < 0 or k < 0 or code not in self.D.o:
            return None
        o = self.D.o[code][j]
        if o != o or not self._ok(k):
            return None
        if k == 0 and self.phase == "open":
            # 거래가 적은 ETF의 네이버 '시가'는 9시 단일가가 아니라 그날 첫 체결(9시 뒤일 수 있음)이라 뒤의 움직임이 섞인다(e5 발견, 2026-12-21).
            # 그래서 시가 뒤에는 직전 20일 평균 거래대금이 MIN_AMT 이상인 종목의 시가만 보여 준다(DAY_EVAL_LOOSE_OPEN=1이면 예전처럼 전부).
            if self.strict:
                am = self.amt(code)
                if am is None or am < self.min_amt:
                    return None
            return (o, None, None, None, None)
        return (o, self.D.h[code][j], self.D.l[code][j], self.D.c[code][j], self.D.v[code][j])

    def hist(self, code, n, field="c"):
        """오늘 앞의 n거래일 값(오래된 것부터, 없는 날 None). field: o h l c v."""
        A = getattr(self.D, field).get(code)
        if A is None:
            return [None] * n
        lo = max(0, self.i - n)
        out = [A[j] if A[j] == A[j] else None for j in range(lo, self.i)]
        return [None] * (n - len(out)) + out

    def open(self, code):
        b = self.bar(code, 0)
        return b[0] if b else None

    def close(self, code):
        b = self.bar(code, 0)
        return b[3] if b and self.phase == "close" else None

    def vol5(self, code):
        """직전 5거래일 하루 폭((고 − 저) ÷ 시가, %)의 평균."""
        a = self.D.vol5.get(code)
        x = a[self.i] if a is not None else NAN
        return x if x == x else None

    def amt(self, code):
        """직전 20거래일 평균 거래대금(억 원)."""
        a = self.D.amt.get(code)
        x = a[self.i] if a is not None else NAN
        return x if x == x else None

    def vw(self, code):
        """넣는 돈을 출렁임에 맞춘 비율(§4-39): min(1, 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭)."""
        ref, cur = self.D.vw_ref(code, self.day[:4]), self.vol5(code)
        return 1.0 if not ref or not cur else min(1.0, ref / cur)

    def pup(self):
        """오늘 아침 판단 값(코스닥150레버리지 기준: pup2 · pup · pup_gb · pup_lr · gap · gap_other · gap_diff · vol5). 시가 뒤에만."""
        return self.D.pup.get(self.day) if self.phase != "preopen" else None

    def pupk(self):
        """같은 값의 KODEX 레버리지(코스피) 판. 시가 뒤에만. 없을 수 있다."""
        return self.D.pupk.get(self.day) if self.phase != "preopen" else None

    def pup_hist(self, n, key="pup2", kospi=False):
        P = self.D.pupk if kospi else self.D.pup
        return [(P.get(d) or {}).get(key) for d in self.D.days[max(0, self.i - n):self.i]]

    def plan(self):
        """새 기본 규칙의 그해 기준 {"a", "g"}(rethink.json, 그해 앞의 자료로 고른 값)."""
        return self.D.plan.get(self.day[:4])

    def index(self, name, k=0):
        """지수 일봉(KOSPI · KOSDAQ) k거래일 앞. 오늘(k=0)은 시가 뒤 (시, None, None, None), 장 끝 전부."""
        j = self.i - k
        if j < 0 or not self._ok(k):
            return None
        t = self.D.idx.get(name, {}).get(self.D.days[j])
        if t is None:
            return None
        return (t[0], None, None, None) if k == 0 and self.phase == "open" else t

    def meta(self, code):
        return self.D.meta.get(code)

    def codes(self, min_amt=None):
        """이 계좌에서 오늘 살 수 있는 종목(그날 자료가 있고 거래대금이 기준 이상)."""
        m = self.min_amt if min_amt is None else min_amt
        out = []
        for c, x in self.D.meta.items():
            if self.account == "pen" and not x["pension"]:
                continue
            a = self.D.o.get(c)
            if a is None or a[self.i] != a[self.i]:
                continue
            am = self.amt(c)
            if am is None or am < m:
                continue
            out.append(c)
        return out

    def positions(self):
        return [{"id": p["id"], "code": p["code"], "w": p["w"], "entry_day": self.D.days[p["i0"]], "entry_px": p["px"],
                 "held": self.i - p["i0"], "tag": p["tag"]} for p in self.book.pos.values()]

    def equity(self):
        return self.book.mark(self.i, self.phase)


# ---------------------------------------------------------------- 계좌
class Book:
    def __init__(self, D, account, costx):
        self.D, self.account, self.k = D, account, costx
        self.cash, self.pos, self.nid = 1.0, {}, 0
        self.legs, self.rej, self.clip = [], 0, 0

    def px(self, code, i, field):
        x = getattr(self.D, field)[code][i]
        return x if x == x else None

    def mark(self, i, phase):
        return self.cash + sum(p["qty"] * self._q(p, i, phase) for p in self.pos.values())

    def _q(self, p, i, phase):
        """그 시점에 매기는 값: 장 시작 전 = 직전 종가, 시가 뒤 = 오늘 시가, 장 끝 = 오늘 종가(없으면 그 앞의 종가)."""
        if phase == "open":
            q = self.px(p["code"], i, "o")
            if q is not None:
                return q
        j = i - 1 if phase == "preopen" else i
        for jj in range(j, p["i0"] - 1, -1):
            q = self.px(p["code"], jj, "c")
            if q is not None:
                return q
        return p["px"]

    def expo(self, i, phase):
        E = self.mark(i, phase)
        tot = risky = 0.0
        for p in self.pos.values():
            q = self._q(p, i, phase)
            v = p["qty"] * q / E if E > 0 else 0
            tot += v
            if self.D.meta[p["code"]]["tab"] != 6:
                risky += v
        return E, tot, risky

    def buy(self, b, i, phase, V):
        D = self.D
        if b.code not in D.meta or (self.account == "pen" and not D.meta[b.code]["pension"]) or b.w <= 0:
            self.rej += 1
            return
        o = self.px(b.code, i, "o")
        am = V.amt(b.code)
        if o is None or am is None or am < V.min_amt:
            self.rej += 1
            return
        if phase == "preopen":
            px = o
        elif phase == "open":
            v5 = V.vol5(b.code) or 3.0
            px = o * (1 + self.k * (SLIP_K * v5 + half_tick(o)) / 100)
        else:
            c = self.px(b.code, i, "c")
            px = c * (1 + self.k * (half_tick(c) + CLOSE_EXTRA) / 100)
        E, tot, risky = self.expo(i, phase)
        w = b.w
        room = 1.0 - tot
        if self.account == "pen" and D.meta[b.code]["tab"] != 6:
            room = min(room, 0.7 - risky)
        if w > room + 1e-9:
            self.clip += 1
            w = max(0.0, room)
        alloc = min(w * E, self.cash)
        if alloc <= 1e-12:
            return
        qty = alloc / (px * (1 + self.k * FEE / 100))
        self.cash -= alloc
        self.nid += 1
        self.pos[self.nid] = {"id": self.nid, "code": b.code, "qty": qty, "px": px, "alloc": alloc, "w": w, "i0": i, "ph0": phase,
                              "exit": b.exit, "stop": b.stop, "take": b.take, "tag": b.tag}

    def sell(self, pid, i, px, why):
        p = self.pos.pop(pid)
        proceeds = p["qty"] * px * (1 - self.k * FEE / 100)
        pnl = proceeds - p["alloc"]
        tax = 0.0
        if self.account == "gen" and pnl > 0 and self.D.meta[p["code"]]["tab"] not in (1, 2, 3):
            tax = pnl * TAX / 100
        self.cash += proceeds - tax
        self.legs.append({"code": p["code"], "d0": self.D.days[p["i0"]], "d1": self.D.days[i], "ret": (proceeds - tax) / p["alloc"] * 100 - 100,
                          "w": p["w"], "tag": p["tag"], "why": why})

    def due(self, p, i, kind):
        ex = p["exit"]
        if ex is None:
            return i - p["i0"] >= MAX_HOLD and kind == "close"
        if ex == "close":
            return kind == "close" and (p["ph0"] != "close")
        k, n = ex
        return k == kind and i - p["i0"] >= n


LOCK = os.environ.get("DAY_EVAL_LOCK")   # 잠근 기간: 이 날짜 뒤는 돌리지 않는다(찾는 사람용, §4-49)


def run(strat, D, account="gen", a="20220101", b="99999999", costx=1.0, min_amt=MIN_AMT):
    """→ (날짜별 [날, 그날 수익률 %, 장 끝 넣은 비율], 거래 목록, 센 값)"""
    if LOCK:
        b = min(b, LOCK)
    book = Book(D, account, costx)
    V = View(D, book, account, min_amt)
    idx = [i for i, d in enumerate(D.days) if a <= d <= b]
    rows = []
    prevE = 1.0
    fn = {ph: getattr(strat, "at_" + ph, None) for ph in View.PHASES}
    for i in idx:
        V.i, V.day = i, D.days[i]
        # 장 시작 전: 시가 단일가 청산 → 전략
        V.phase = "preopen"
        for p in list(book.pos.values()):
            if book.due(p, i, "open"):
                o = book.px(p["code"], i, "o")
                if o is not None:
                    book.sell(p["id"], i, o, "open")
        if fn["preopen"]:
            for x in fn["preopen"](V.day, V) or []:
                if isinstance(x, Sell) and x.pid in book.pos:
                    o = book.px(book.pos[x.pid]["code"], i, "o")
                    if o is not None:
                        book.sell(x.pid, i, o, "preopen")
                elif isinstance(x, Buy):
                    book.buy(x, i, "preopen", V)
        V.phase = "open"
        if fn["open"]:
            for x in fn["open"](V.day, V) or []:
                if isinstance(x, Sell) and x.pid in book.pos:
                    p = book.pos[x.pid]
                    o = book.px(p["code"], i, "o")
                    if o is not None:
                        book.sell(x.pid, i, o * (1 - book.k * (SLIP_K * (V.vol5(p["code"]) or 3.0) + half_tick(o)) / 100), "open")
                elif isinstance(x, Buy):
                    book.buy(x, i, "open", V)
        # 장중: 손절 · 익절(같은 날 둘 다 닿으면 손절)
        for p in list(book.pos.values()):
            if p["stop"] is None and p["take"] is None:
                continue
            o, h, l = (book.px(p["code"], i, f) for f in ("o", "h", "l"))
            if o is None:
                continue
            same = p["i0"] == i
            sp = p["px"] * (1 - p["stop"] / 100) if p["stop"] is not None else None
            tp = p["px"] * (1 + p["take"] / 100) if p["take"] is not None else None
            if p["ph0"] == "close" and same:
                continue
            if sp is not None and ((not same and o <= sp) or l <= sp):
                book.sell(p["id"], i, (o if (not same and o <= sp) else sp) * (1 - book.k * half_tick(o) / 100), "stop")
            elif tp is not None and ((not same and o >= tp) or h >= tp):
                book.sell(p["id"], i, (o if (not same and o >= tp) else tp) * (1 - book.k * half_tick(o) / 100), "take")
        V.phase = "close"
        for p in list(book.pos.values()):
            if book.due(p, i, "close"):
                c = book.px(p["code"], i, "c")
                if c is not None:
                    book.sell(p["id"], i, c, "close")
        if fn["close"]:
            for x in fn["close"](V.day, V) or []:
                if isinstance(x, Sell) and x.pid in book.pos:
                    p = book.pos[x.pid]
                    c = book.px(p["code"], i, "c")
                    if c is not None:
                        book.sell(x.pid, i, c * (1 - book.k * (half_tick(c) + CLOSE_EXTRA) / 100), "close_sig")
                elif isinstance(x, Buy):
                    book.buy(x, i, "close", V)
        E, tot, _ = book.expo(i, "close")
        rows.append([D.days[i], (E / prevE - 1) * 100, round(tot, 3)])
        prevE = E
    return rows, book.legs, {"rejected": book.rej, "clipped": book.clip}


# ---------------------------------------------------------------- 채점
def mdd(rs):
    E = pk = 1.0
    m = 0.0
    for r in rs:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    return m * 100


def summary(rows, legs):
    rs = [r[1] for r in rows]
    E = 1.0
    for r in rs:
        E *= 1 + r / 100
    yrs = len(rs) / 245 if rs else 1
    inv = [r[1] for r in rows if abs(r[1]) > 1e-9]
    top = sorted(rs, reverse=True)[:10]
    E10 = 1.0
    for r in sorted(rs, reverse=True)[10:]:
        E10 *= 1 + r / 100
    days_in = sum(1 for r in rows if abs(r[1]) > 1e-9)
    t = (st.mean(inv) / (st.stdev(inv) / math.sqrt(len(inv)))) if len(inv) > 2 and st.stdev(inv) > 0 else 0.0
    win = sum(1 for x in legs if x["ret"] > 0)
    return {"ret": (E - 1) * 100, "cagr": (E ** (1 / yrs) - 1) * 100 if E > 0 else -100, "mdd": mdd(rs), "worst": min(rs) if rs else 0,
            "days": len(rs), "days_in": days_in, "days_in_per_year": days_in / yrs, "legs": len(legs),
            "leg_win": win / len(legs) * 100 if legs else 0, "leg_avg": st.mean(x["ret"] for x in legs) if legs else 0,
            "t": t, "no_top10": (E10 - 1) * 100, "top10_sum": sum(top)}


def by_year(rows, legs):
    out = {}
    for y in sorted({r[0][:4] for r in rows}):
        out[y] = summary([r for r in rows if r[0][:4] == y], [x for x in legs if x["d1"][:4] == y])
    return out


def load_strat(path):
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_G = {}


def _one(args):
    path, prm, account, a, b, costx, min_amt = args
    m = load_strat(path)
    rows, legs, cnt = run(m.make(dict(m.PARAMS, **prm)), _G["D"], account, a, b, costx, min_amt)
    return prm, rows, legs, cnt


def walk_forward(path, account="gen", costx=1.0, min_amt=MIN_AMT, b="99999999", train_from="20200101", test_years=None, procs=None, base=None):
    """조합마다 train_from ~ b를 한 번 돌리고, 해마다 그 앞의 해들 성적(로그 수익 합)으로 조합을 고른다. base: 모든 조합에 덮어 쓸 값(--params)."""
    m = load_strat(path)
    grid = getattr(m, "GRID", None) or {}
    keys = sorted(grid)
    combos = [dict(zip(keys, v)) for v in itertools.product(*[grid[k] for k in keys])] or [{}]
    if len(combos) > 300:
        raise SystemExit("GRID 조합이 %d개다(300개까지)" % len(combos))
    _G["D"] = load_data()
    jobs = [(path, dict(base or {}, **c), account, train_from, b, costx, min_amt) for c in combos]
    if len(jobs) > 1:
        with mp.get_context("fork").Pool(procs or max(1, (os.cpu_count() or 2) - 1)) as pool:
            res = pool.map(_one, jobs)
    else:
        res = [_one(jobs[0])]
    years = test_years or [y for y in sorted({r[0][:4] for r in res[0][1]}) if y >= "2022"]
    rows_wf, legs_wf, pick = [], [], {}
    for y in years:
        def score(r):
            # 점수가 같으면(앞의 해들에서 한 번도 걸리지 않은 기준끼리) 앞의 해들에서 거래가 적은 쪽을 고른다.
            # 전에는 GRID 순서의 앞 것을 골라, 2020 ~ 2021에 한 번도 쓰이지 않은 g 0.8이 '안 씀'(99)을 이기고 2022년에 날을 더 샀다(2026-12-21 독립 재계산에서 발견).
            s = round(sum(math.log(1 + x[1] / 100) for x in r[1] if x[0][:4] < y), 9)
            return (s, -sum(1 for x in r[2] if x["d1"][:4] < y))
        best = max(reversed(res), key=score)   # 그래도 같으면 GRID에서 뒤의 값(이 저장소의 GRID는 뒤로 갈수록 조심스러운 값: 큰 기준 · 99 = 안 씀)
        pick[y] = best[0]
        rows_wf += [x for x in best[1] if x[0][:4] == y]
        legs_wf += [x for x in best[2] if x["d1"][:4] == y]
    return rows_wf, legs_wf, pick, res


def fmt(s):
    return "합 %+.1f%% · 1년 %+.1f%% · 가장 크게 줄어든 폭 %.1f%% · 가장 나쁜 날 %.1f%% · 들어간 날 %d(1년 %.0f일) · 매매 %d번 이익 %.0f%% 평균 %+.2f%% · t %.1f · 좋았던 10일 빼면 %+.1f%%" % (
        s["ret"], s["cagr"], s["mdd"], s["worst"], s["days_in"], s["days_in_per_year"], s["legs"], s["leg_win"], s["leg_avg"], s["t"], s["no_top10"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strat")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--wf", action="store_true")
    ap.add_argument("--account", default="gen", choices=["gen", "pen"])
    ap.add_argument("--from", dest="a", default="20220101")
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--cost2", action="store_true")
    ap.add_argument("--min-amt", type=float, default=MIN_AMT)
    ap.add_argument("--json")
    ap.add_argument("--split", help="이 날짜 앞 / 뒤로 나눠 합계를 하나 더 찍는다(예: 잠근 기간 20250701)")
    ap.add_argument("--procs", type=int, default=4, help="--wf에서 동시에 돌릴 프로세스 수")
    a = ap.parse_args()
    costx = 2.0 if a.cost2 else 1.0
    if a.wf:
        rows, legs, pick, _ = walk_forward(a.strat, a.account, costx, a.min_amt, a.b, procs=a.procs, base=json.loads(a.params))
        cnt = {}
        print("해마다 고른 값:", json.dumps(pick, ensure_ascii=False))
    else:
        m = load_strat(a.strat)
        D = load_data()
        rows, legs, cnt = run(m.make(dict(m.PARAMS, **json.loads(a.params))), D, a.account, a.a, a.b, costx, a.min_amt)
        pick = None
    Y = by_year(rows, legs)
    for y, s in Y.items():
        print(" %s  %s" % (y, fmt(s)))
    S = summary(rows, legs)
    print(" 전체 %s ~ %s  %s %s" % (rows[0][0] if rows else "-", rows[-1][0] if rows else "-", fmt(S), json.dumps(cnt, ensure_ascii=False) if cnt else ""))
    if a.split:
        for lab, f in (("앞", lambda d: d < a.split), ("뒤", lambda d: d >= a.split)):
            R = [r for r in rows if f(r[0])]
            if R:
                print(" %s %s ~ %s  %s" % (lab, R[0][0], R[-1][0], fmt(summary(R, [x for x in legs if f(x["d1"])]))))
    if a.json:
        json.dump({"strat": a.strat, "account": a.account, "wf": a.wf, "cost2": a.cost2, "pick": pick, "total": S, "years": Y,
                   "rows": rows, "legs": legs}, open(a.json, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    from sim.day_eval import main as _main      # 전략 파일이 쓰는 Buy · Sell과 같은 모듈의 것을 쓰도록
    _main()
