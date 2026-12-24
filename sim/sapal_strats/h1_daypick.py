"""r1(할 날과 안 할 날 고르기): 사팔사팔을 그날 할지를 장 시작 무렵에 정한다. 안 하는 날은 손익 0.

안쪽 매매(inner)는 처음 규칙(base.py)과 같다: 체결가가 직전 저점에서 up칸 오르면 한 묶음 사고 산 값 + g칸에 지정가 매도(같은 값에는 한 묶음).
down이 "hi_gap"이면 g1_trend.py의 거르기(그날 지금까지의 고점에서 d% 넘게 내려와 있으면 안 삼)를 같이 쓴다.

할지 판단(gate): 첫 체결 뒤 start분이 지난 첫 체결에서 한 번만 본다. 조건(feature, op, value)이 모두 맞으면 그 뒤부터 매매, 아니면 그날 쉰다.
  쓰는 값(모두 그 순간에 알 수 있는 것만)
    pup2 · pup · gap · vol5 · gap_diff · gapv(gap ÷ vol5)   collect/data/pup_<판단 종목>.json의 그날 값(9시 시가 뒤에 정해짐).
                                                            233740 · 233160은 pup_233740, 122630은 pup_122630.
    prev_ret · prev_oc · prev_pos · ret5d · vol5d · ma20    그 종목의 전날까지 일봉(collect/data/etf/<종목>.csv, 그날보다 앞선 날짜만)
    nq · sox · spx · vix · vixchg                            전날 밤 미국(collect/data/long/*.csv, 그날보다 앞선 날짜만): 등락 % · VIX 값 · VIX 등락 %
    dow                                                      요일(0 월 ~ 4 금)
    go_b · gap_y                                             ETF 매매 대시보드의 '하는 날'(1/0) · gapv − 그해 g(0 이상이면 '크게 오른 시작').
                                                            a · g는 collect/data/rethink.json(해마다 앞의 해들로 고른 값)
    r_k · rng_k · pos_k · hig_k                              첫 체결부터 지금까지: 첫 값 대비 % · (고 − 저) ÷ 첫 값 % · 범위 안 위치 0 ~ 1 · 고점에서 몇 % 아래

r1이 낸 후보(2026-12-22, 찾는 날 + 1분봉 어림 2025-12 ~ 2026-06으로만 봄, 모두 약함):
  크게 오른 시작 + 넓은 익절  --params '{"up": 1, "g": 20, "gate": [["gap_y", ">=", 0]], "only": ["233740", "233160"]}'
  크게 오른 시작 + 처음 규칙  --params '{"gate": [["gap_y", ">=", 0]], "only": ["233740", "233160"]}'
  대시보드 하는 날 + 처음 규칙 --params '{"gate": [["go_b", ">=", 1]], "only": ["233740", "233160"]}'
"""
import csv
import datetime
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "collect", "data")
PARAMS = {"up": 3, "g": 5, "down": "none", "d": 0.5, "start": 0, "gate": [], "only": []}
# only: 이 종목들에서만 한다(빈 목록이면 모두). up · g는 칸. "g_pct"를 주면 그날 첫 값의 %를 칸으로 바꿔 g로 쓴다(적어도 1칸).
PUP_SRC = {"233740": "233740", "233160": "233740", "122630": "122630"}
_cache = {}


def _pup(code):
    k = "pup" + code
    if k not in _cache:
        _cache[k] = json.load(open(os.path.join(DATA, "pup_%s.json" % PUP_SRC.get(code, code))))
    return _cache[k]


def _daily(path):
    if path not in _cache:
        rows = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    try:
                        rows.append((r["date"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])))
                    except (KeyError, ValueError):
                        continue
        rows.sort()
        _cache[path] = rows
    return _cache[path]


def _before(rows, d, n):
    """날짜 d보다 앞선 마지막 n줄."""
    lo, hi = 0, len(rows)
    while lo < hi:
        m = (lo + hi) // 2
        if rows[m][0] < d:
            lo = m + 1
        else:
            hi = m
    return rows[max(0, lo - n):lo]


def day_feats(code, d):
    """장 시작 무렵에 아는 하루 값(그날 종가 · 고저는 읽지 않음)."""
    f = {}
    pu = _pup(code).get(d) or {}
    for k in ("pup2", "pup", "gap", "vol5", "gap_diff"):
        if pu.get(k) is not None:
            f[k] = pu[k]
    if pu.get("gap") is not None and pu.get("vol5"):
        f["gapv"] = pu["gap"] / pu["vol5"]
    r = _before(_daily(os.path.join(DATA, "etf", "%s.csv" % code)), d, 21)
    if len(r) >= 2:
        f["prev_ret"] = (r[-1][4] / r[-2][4] - 1) * 100
        f["prev_oc"] = (r[-1][4] / r[-1][1] - 1) * 100
        f["prev_pos"] = (r[-1][4] - r[-1][3]) / (r[-1][2] - r[-1][3]) if r[-1][2] > r[-1][3] else 0.5
    if len(r) >= 6:
        f["ret5d"] = (r[-1][4] / r[-6][4] - 1) * 100
        f["vol5d"] = sum((x[2] - x[3]) / x[4] * 100 for x in r[-5:]) / 5
    if len(r) >= 20:
        f["ma20"] = (r[-1][4] / (sum(x[4] for x in r[-20:]) / 20) - 1) * 100
    for nm, k in (("NASDAQ", "nq"), ("SOX", "sox"), ("SPX", "spx"), ("VIX", "vix")):
        u = _before(_daily(os.path.join(DATA, "long", "%s.csv" % nm)), d, 2)
        if len(u) == 2:
            if k == "vix":
                f["vix"] = u[-1][4]
                f["vixchg"] = (u[-1][4] / u[-2][4] - 1) * 100
            else:
                f[k] = (u[-1][4] / u[-2][4] - 1) * 100
    f["dow"] = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday()
    # ETF 매매 대시보드의 '하는 날'(새 기본 규칙 B, sim.rethink.go_b): 해마다 앞의 해들로 고른 a · g(collect/data/rethink.json)
    if "rethink" not in _cache:
        _cache["rethink"] = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    yp = _cache["rethink"].get(d[:4])
    if yp and "pup2" in f and "gapv" in f:
        f["go_b"] = 1 if (f["pup2"] >= yp["a"] or f["gapv"] >= yp["g"]) else 0
        f["gap_y"] = f["gapv"] - yp["g"]          # 크게 오른 시작(간격 ≥ 그해 g × 하루 폭)이면 0 이상
    return f


OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, "<": lambda a, b: a < b,
       "in": lambda a, b: a in b, "notin": lambda a, b: a not in b}


def gate_ok(f, gate):
    for k, op, v in gate:
        if k not in f or not OPS[op](f[k], v):
            return False
    return True


class DayPick:
    def __init__(self, prm):
        self.p = prm

    def start(self, day):
        self.low = None
        self.on_ = None             # None: 아직 안 봄, True: 함, False: 쉼
        if self.p["only"] and day.code not in self.p["only"]:
            self.on_ = False
        self.g = max(1, round(self.p["g_pct"] / 100 * day.lv[0])) if self.p.get("g_pct") else self.p["g"]
        self.f = day_feats(day.code, day.d)
        self.t0 = None
        self.p0 = self.hi = self.lo = None

    def on(self, ctx):
        p = ctx.p
        if self.t0 is None:
            self.t0, self.p0, self.hi, self.lo = ctx.t, p, p, p
        self.hi, self.lo = max(self.hi, p), min(self.lo, p)
        if self.on_ is None:
            if ctx.t - self.t0 < self.p["start"] * 60:
                return
            f = dict(self.f)
            f["r_k"] = (p / self.p0 - 1) * 100
            f["rng_k"] = (self.hi - self.lo) / self.p0 * 100
            f["pos_k"] = (p - self.lo) / (self.hi - self.lo) if self.hi > self.lo else 0.5
            f["hig_k"] = (self.hi - p) / p * 100
            self.on_ = gate_ok(f, self.p["gate"])
            self.low = p
            return
        if not self.on_:
            return
        if p - self.low >= self.p["up"]:
            if self.p["down"] != "hi_gap" or ctx.feats()["hi_gap"] < self.p["d"]:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                if len(ctx.lots()) < ctx.max_lots and all(L["buy"] != b for L in ctx.lots()):
                    lid = ctx.buy()
                    if lid is not None:
                        ctx.limit_sell(lid, b + self.g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return DayPick(dict(PARAMS, **prm))
