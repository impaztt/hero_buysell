"""팀 9 셋째 바퀴 · flow 묶음 반박자의 부품. 주문 없음 · 키움을 부르지 않음 · 읽기만.

얼린 스크립트(r2_sizeflow_*) · 검증자의 재계산(r3_flow_flow) · 시험대를 부르지 않고 규칙 글(collect/data/team9/r3/flow_brief.md)에서 다시 짰다.
깃발(그날 아침에 아는 값으로 '줄일 날'을 정하는 함수)을 규칙과 떼어 놓아, 같은 틀에 다른 깃발(하루 민 것 · 다른 투자자 · 값만으로 만든 것 · 아무 날)을 끼워 볼 수 있다.

  Day(code, frac, upto).rows(a, b, costx)   날마다 {d, go, leg, w, ret, base, …}  base = 계좌 대비 %, ret = 넣은 돈 대비 %
  Flow(upto).z(name, col, day, n, lag)      day보다 lag 거래일 앞 줄의 값 ÷ 그 줄까지 n줄의 모집단 표준편차
  apply(rows, flag, mult)                   [(d, base, cand, cut)]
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
LOCK_A, LOCK_B = "20250701", "20261224"
FIND_A, FIND_B = "20210101", "20250630"
FEE, SLIPK = 0.015, 0.027


def rd(*p):
    with open(os.path.join(DATA, *p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def bars(code, upto="99999999", sub=None):
    """{날: (시, 고, 저, 종)}. sub를 안 주면 long/이 있으면 그것, 없으면 etf/."""
    if sub is None:
        sub = "long" if os.path.exists(os.path.join(DATA, "long", code + ".csv")) else "etf"
    out = {}
    for r in rd(sub, code + ".csv"):
        if r["date"] > upto:
            continue
        try:
            o, h, l, c = float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])
        except (ValueError, KeyError):
            continue
        if o > 0 and c > 0:
            out[r["date"]] = (o, h, l, c)
    return out


def vol5(B):
    """{날: 그날보다 앞의 5거래일 (고 − 저) ÷ 시가 %의 평균}. 앞이 3일 미만이면 없음."""
    out, past = {}, []
    for d in sorted(B):
        if len(past) >= 3:
            out[d] = sum(past[-5:]) / len(past[-5:])
        o, h, l, c = B[d]
        past.append((h - l) / o * 100.0)
    return out


def tick(p):
    return 5.0 if p >= 2000 else 1.0


class Flow:
    """collect/data/newinfo/flow/<이름>.csv. 아무 칸(person · foreign · inst)이나 읽는다."""

    def __init__(self, upto="99999999"):
        self.S = {}
        self.upto = upto

    def series(self, name, col):
        k = (name, col)
        if k not in self.S:
            X = {}
            for r in rd("newinfo", "flow", name + ".csv"):
                if r["date"] > self.upto or r.get(col) in ("", None):
                    continue
                X[r["date"]] = float(r[col])
            self.S[k] = (X, sorted(X))
        return self.S[k]

    def row(self, name, col, day, lag=1):
        """day보다 lag 거래일 앞의 줄(lag 0 = 그날 줄 — 아침에는 모르는 값, 견주기용)."""
        X, ks = self.series(name, col)
        j = (bisect.bisect_right(ks, day) - 1) if lag == 0 else (bisect.bisect_left(ks, day) - lag)
        return j, X, ks

    def z(self, name, col, day, n=60, lag=1):
        j, X, ks = self.row(name, col, day, lag)
        if j < n or j >= len(ks):
            return None
        w = [X[k] for k in ks[j - n + 1:j + 1]]
        sd = st.pstdev(w)
        return X[ks[j]] / sd if sd > 0 else None

    def fz(self, day, n=60, lag=1, wk=0.5, spot=("KOSDAQ", "foreign"), fut=("FUT", "foreign")):
        a = self.z(spot[0], spot[1], day, n, lag) if wk > 0 else 0.0
        b = self.z(fut[0], fut[1], day, n, lag) if wk < 1 else 0.0
        if a is None or b is None:
            return None
        return wk * a + (1 - wk) * b


class Day:
    """지금 규칙의 낮 층(기준). 판정은 늘 233740의 판단 파일, 값과 vol5는 그 종목의 것."""

    def __init__(self, code="233740", frac=1.0, upto=LOCK_B):
        self.code, self.frac, self.upto = code, frac, upto
        self.B = bars(code, upto)
        self.d = sorted(self.B)
        self.v5 = vol5(self.B)
        with open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8") as f:
            self.P = {d: v for d, v in json.load(f).items() if d <= upto}
        with open(os.path.join(DATA, "rethink.json"), encoding="utf-8") as f:
            self.plan = json.load(f)["params"]["B"]
        self._ref = {}

    def ref(self, y):
        if y not in self._ref:
            v = [self.v5[q] for q in self.d if q in self.v5 and str(int(y) - 2) <= q[:4] < y]
            self._ref[y] = st.median(v) if len(v) >= 60 else None
        return self._ref[y]

    def judge(self, d):
        p = self.P.get(d)
        if not p or p.get("pup2") is None:
            return None
        q = self.plan.get(d[:4]) or {"a": 0.58, "g": 99.0}
        gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
        lp, lg = p["pup2"] >= q["a"], gz >= q["g"]
        return (lp or lg), ("PG" if lp and lg else "P" if lp else "G" if lg else "-"), p["pup2"], gz

    def rows(self, a, b, costx=1.0, all_days=False):
        """all_days면 쉬는 날에도 '샀다면'의 ret · w를 채운다(go는 그대로)."""
        out = []
        prev = None
        for d in self.d:
            if d < a or d > b:
                prev = d
                continue
            o, h, l, c = self.B[d]
            j = self.judge(d)
            v5 = self.v5.get(d)
            r = {"d": d, "go": False, "leg": "-", "w": 0.0, "ret": 0.0, "base": 0.0, "pup2": None, "gz": None, "v5": v5,
                 "oc": (c / o - 1) * 100.0, "prev": (self.B[prev][3] / self.B[prev][0] - 1) * 100.0 if prev else None,
                 "would": 0.0, "judged": j is not None}
            if j is not None and v5 is not None:
                slip = costx * (SLIPK * v5 + 0.5 * tick(o) / o * 100.0)
                px = o * (1 + slip / 100.0)
                ret = (c * (1 - costx * FEE / 100.0) / (px * (1 + costx * FEE / 100.0)) - 1) * 100.0
                rf = self.ref(d[:4])
                w = self.frac * (1.0 if not rf else min(1.0, rf / v5))
                r.update(go=bool(j[0]), leg=j[1], pup2=j[2], gz=j[3])
                if j[0] or all_days:
                    r.update(w=w, ret=ret, base=w * ret if j[0] else 0.0, would=w * ret)
            out.append(r)
            prev = d
        return out


def apply(rows, flag, mult=0.5):
    """flag(d) → True면 그 산 날의 몫 × mult. → [(d, base, cand, cut)]"""
    out = []
    for r in rows:
        cut = bool(r["go"] and flag(r["d"]))
        out.append((r["d"], r["base"], r["base"] * (mult if cut else 1.0), cut))
    return out


# ---------------------------------------------------------------- 셈
def mdd(xs):
    cum = peak = dd = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    return dd


def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    sd = st.stdev(xs)
    return (sum(xs) / n) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0, 0.0
    ma, mb = st.mean(a), st.mean(b)
    se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
    return ma - mb, ((ma - mb) / se if se > 0 else 0.0)


def summ(T):
    b, c = [t[1] for t in T], [t[2] for t in T]
    df = [y - x for x, y in zip(b, c)]
    return {"n": len(T), "cut": sum(1 for t in T if t[3]), "base": sum(b), "cand": sum(c), "diff": sum(df), "t": tstat(df),
            "mdd_b": mdd(b), "mdd_c": mdd(c), "worst_b": min(b), "worst_c": min(c), "sd_b": st.pstdev(b), "sd_c": st.pstdev(c)}


def line(tag, s):
    return "  %-30s 줄인 날 %3d · 기준 %+7.2f → 후보 %+7.2f (차이 %+6.2f%%p, t %+.2f) · 폭 %6.2f → %6.2f · 가장 나쁜 날 %+.2f → %+.2f · 표준편차 %.3f → %.3f" % (
        tag, s["cut"], s["base"], s["cand"], s["diff"], s["t"], s["mdd_b"], s["mdd_c"], s["worst_b"], s["worst_c"], s["sd_b"], s["sd_c"])


def wcsv(name, T):
    p = os.path.join(OUT, name)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for t in T:
            w.writerow([t[0], "%.6f" % t[1], "%.6f" % t[2]])
    return p


def rcsv(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["d"].replace("-", "")[:8]] = (float(r["base"]), float(r["cand"]))
    return out


def ols2(y, x1, x2):
    """y = b0 + b1 x1 + b2 x2 → (b, t) 순수 파이썬(3 × 3 정규방정식)."""
    n = len(y)
    X = [[1.0, a, b] for a, b in zip(x1, x2)]
    A = [[sum(X[i][p] * X[i][q] for i in range(n)) for q in range(3)] for p in range(3)]
    v = [sum(X[i][p] * y[i] for i in range(n)) for p in range(3)]

    def inv3(M):
        a, b, c = M[0]; d, e, f = M[1]; g, h, i = M[2]
        det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
        return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
                [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
                [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]
    I = inv3(A)
    beta = [sum(I[p][q] * v[q] for q in range(3)) for p in range(3)]
    res = [y[i] - sum(beta[p] * X[i][p] for p in range(3)) for i in range(n)]
    s2 = sum(e * e for e in res) / (n - 3)
    return beta, [beta[p] / math.sqrt(s2 * I[p][p]) for p in range(3)]
