"""팀 9 셋째 바퀴 · penops 반박자의 공통 계산. 주문 없음 · 키움을 부르지 않음 · 읽기만.

검증자의 계산(sim/t9/r3_penops_common.py)과 얼린 쪽의 계산을 import하지 않고 규칙 글(collect/data/team9/r3/penops_brief.md)만 보고 원자료에서 다시 짰다.
  일봉 collect/data/etf/<종목>.csv(분배금으로 고친 값) · 1분봉 collect/data/kiwoom_min_<종목>.csv(실제 값, tm = 봉이 시작한 때)
  1시간봉 collect/data/newinfo/hour/<종목>.csv(실제 값, 0900 봉의 종가 = 10:00의 값) · 코스닥 지수 1분봉 collect/data/kiwoom_idxmin_101.csv(지수 × 100)
  지수 · VIX 일봉 collect/data/long/ · 판단 collect/data/pup_233740.json + rethink.json
"""
import bisect
import csv
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r3")
FEE, SLIP, CEX = 0.015, 0.027, 0.05


def tk(p):
    return 5.0 if p >= 2000 else 1.0


def halfpct(p):
    return 0.5 * tk(p) / p * 100


def rt(buy, sell, x=1.0):
    f = x * FEE / 100
    return (sell * (1 - f) / (buy * (1 + f)) - 1) * 100


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def tstat(xs):
    if len(xs) < 3:
        return 0.0
    sd = st.stdev(xs)
    return mean(xs) / (sd / math.sqrt(len(xs))) if sd > 0 else 0.0


def comp(xs):
    e = pk = 1.0
    m = 0.0
    for x in xs:
        e *= 1 + x / 100
        pk = max(pk, e)
        m = min(m, e / pk - 1)
    return (e - 1) * 100, m * 100


def mdd_add(xs):
    pk = cum = w = 0.0
    for x in xs:
        cum += x
        pk = max(pk, cum)
        w = min(w, cum - pk)
    return w


def pct_rank(dist, v):
    """v보다 작거나 같은 값의 비율(%)"""
    return 100.0 * sum(1 for z in dist if z <= v) / len(dist)


def minus(t, m):
    return "%02d%02d" % divmod(int(t[:2]) * 60 + int(t[2:]) - m, 60)


class Dly:
    """일봉 한 종목: v5(직전 5일 (고 − 저) ÷ 시 % 평균, 그날은 안 넣음) · 앞 2년 가운데 값 · vw"""

    def __init__(self, code):
        rows = []
        with open(os.path.join(DATA, "etf", code + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                o, c = float(r["o"] or 0), float(r["c"] or 0)
                if o > 0 and c > 0:
                    rows.append((r["date"], o, float(r["h"]), float(r["l"]), c, float(r["v"] or 0)))
        rows.sort()
        self.code = code
        self.days = [r[0] for r in rows]
        self.pos = {d: i for i, d in enumerate(self.days)}
        self.B = {r[0]: r[1:] for r in rows}
        self.v5, self.amt = {}, {}
        for i, r in enumerate(rows):
            prev = rows[max(0, i - 5):i]
            if len(prev) >= 3:
                self.v5[r[0]] = mean([(p[2] - p[3]) / p[1] * 100 for p in prev])
            pv = rows[max(0, i - 20):i]
            if len(pv) >= 5:
                self.amt[r[0]] = mean([p[4] * p[5] / 1e8 for p in pv])
        self._ref = {}

    def nxt(self, d):
        i = self.pos[d] + 1
        return self.days[i] if i < len(self.days) else None

    def prv(self, d, k=1):
        i = self.pos[d] - k
        return self.days[i] if i >= 0 else None

    def vw(self, d):
        y = d[:4]
        if y not in self._ref:
            lo = str(int(y) - 2)
            vals = [self.v5[z] for z in self.days if z in self.v5 and lo <= z[:4] < y]
            self._ref[y] = st.median(vals) if len(vals) >= 60 else None
        r, v = self._ref[y], self.v5.get(d)
        return 1.0 if not r or not v else min(1.0, r / v)


_J = {}


def _load(name):
    if name not in _J:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            _J[name] = json.load(f)
    return _J[name]


def go(d):
    """지금 규칙의 판정(그날 9시 시가까지의 값으로): pup2 ≥ a 또는 간격 ÷ vol5 ≥ g"""
    P = _load("pup_233740.json").get(d)
    q = _load("rethink.json")["params"]["B"].get(d[:4])
    if not P or P.get("pup2") is None or not q:
        return None
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    return bool(P["pup2"] >= q["a"] or gz >= q["g"])


def minute(code, a="0", b="9"):
    """{날: {HHMM(시작): (시, 고, 저, 종, 량)}}"""
    R = {}
    with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if a <= d <= b:
                R.setdefault(d, {})[r["tm"][8:12]] = (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"]))
    return R


def idxmin(a="0", b="9"):
    R = {}
    with open(os.path.join(DATA, "kiwoom_idxmin_101.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if a <= d <= b:
                R.setdefault(d, {})[r["tm"][8:12]] = float(r["c"]) / 100.0
    return R


def hour(code, a="0", b="9"):
    R = {}
    with open(os.path.join(DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if a <= r["date"] <= b and r["time"] < "1500":
                R.setdefault(r["date"], {})[r["time"]] = (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
    return R


def at(bars, T, back=0, col=3):
    """T에 끝난 1분봉(T − 1분에 시작)의 종가. 없으면 back분 안의 앞선 봉. → (값, 몇 분 앞) 또는 (None, None)"""
    for g in range(back + 1):
        b = bars.get(minus(T, 1 + g))
        if b is not None:
            return (b[col] if isinstance(b, tuple) else b), g
    return None, None


def longcsv(name):
    with open(os.path.join(DATA, "long", name + ".csv"), encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}


class Kq:
    """밤 B의 재료. morning(d) = (전날 지수 종가, 직전 5일 폭 % 평균, 앞날(그날보다 앞선 마지막 미국 장) VIX 종가)"""

    def __init__(self):
        self.K, self.V = longcsv("KOSDAQ"), longcsv("VIX")
        self.kd, self.vd = sorted(self.K), sorted(self.V)

    def morning(self, d):
        j = bisect.bisect_left(self.kd, d)
        if j < 6 or j >= len(self.kd) or self.kd[j] != d:
            return None
        w = mean([(self.K[z][1] - self.K[z][2]) / self.K[z][0] * 100 for z in self.kd[j - 5:j]])
        i = bisect.bisect_left(self.vd, d) - 1
        if i < 0 or not w:
            return None
        return self.K[self.kd[j - 1]][3], w, self.V[self.vd[i]][3]

    def z(self, d, level):
        m = self.morning(d)
        return None if not m else (level / m[0] - 1) * 100 / m[1]


def night_rt(E, d, x=1.0, buy=None):
    n = E.nxt(d)
    if not n:
        return None
    c = E.B[d][3]
    px = buy if buy is not None else c * (1 + x * (halfpct(c) + CEX) / 100)
    return rt(px, E.B[n][0], x)


def read3(path):
    R = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R[r["d"][:8]] = (float(r["base"]), float(r["cand"]))
    return R


def write3(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in rows:
            w.writerow([r[0], "%.5f" % r[1], "%.5f" % r[2]])
    return path


def match(rows, path):
    """내 값과 다른 쪽 파일을 날마다 맞댄 한 줄"""
    T = read3(path)
    M = {r[0]: (r[1], r[2]) for r in rows}
    both = sorted(set(M) & set(T))
    worst = max([max(abs(M[d][0] - T[d][0]), abs(M[d][1] - T[d][1])) for d in both] or [0.0])
    return "같이 있는 날 %d · 내 쪽에만 %d · 그쪽에만 %d · 가장 큰 차이 %.4f%%p · 합 내 쪽 %+.3f / %+.3f · 그쪽 %+.3f / %+.3f (%s)" % (
        len(both), len(set(M) - set(T)), len(set(T) - set(M)), worst, sum(M[d][0] for d in both), sum(M[d][1] for d in both),
        sum(T[d][0] for d in both), sum(T[d][1] for d in both), os.path.relpath(path, ROOT))


def cp_lower(k, n, alpha=0.05):
    """이항 비율의 한쪽 95% 아래 끝(클로퍼-피어슨, 이분법)"""
    if k == 0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        tail = sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))
        if tail < alpha:
            lo = p
        else:
            hi = p
    return lo
