"""팀 9 둘째 바퀴 · wild 갈래: 운용사 기준가 · 좌수(협회 공시)로 여는 세 칸. 주문 없음. 키움을 부르지 않는다.

등록부 collect/data/team9/r2_wild/registry.md의 W1 · W2 · W3을 그대로 돌린다(시험 22가지).
  W1  장 끝 리밸런싱 압력 P로 밤 B 가르기
  W2  종가 괴리(종가 ÷ 그날 기준가 − 1): 밤의 새 층 아홉, 산 날의 칸 둘
  W3  설정 · 환매(좌수 변화) · 회전율: 산 날의 칸 다섯, 쉬는 날의 새 층 둘

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.r2_wild_run            # 찾는 기간(~ 2025-06-30)
  T9_ROLE=verify python3 -m sim.t9.r2_wild_run --to 20261224       # 검증자만(잠근 기간까지)
자료: collect/data/long/units_<종목>.csv(python3 collect/fund_units.py로 받는다. 협회 기준일자 T의 값 = 앞 거래일 장 끝의 값),
      collect/data/newinfo/etfday(실제 값 일봉) · etfflow, long/KOSDAQ · VIX, 산 날은 sim/t9/exit_lib.days.
"""
import argparse
import bisect
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402
from sim.t9 import exit_lib as L  # noqa: E402

DATA = DE.DATA
OUT = os.path.join(DATA, "team9", "r2_wild")
LOCK = "20250630"
FEE = DE.FEE / 100.0
LEV = ("233740", "233160", "278240", "306530")
NAN = float("nan")


def rows(*p):
    with open(os.path.join(DATA, *p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Units:
    """협회 기준가 · 설정원본. at(d) = 거래일 d 장 끝의 (기준가, 설정원본 백만 원): 기준일자가 d보다 큰 첫 줄."""

    def __init__(self, code):
        R = [(r["date"], float(r["nav"]), float(r["units_mil"])) for r in rows("long", "units_%s.csv" % code) if float(r["units_mil"]) > 0]
        self.k = [r[0] for r in R]
        self.v = {r[0]: (r[1], r[2]) for r in R}

    def at(self, d):
        j = bisect.bisect_right(self.k, d)
        if j >= len(self.k) or j == 0:
            return None
        if int(self.k[j]) - int(d) > 20 and self.k[j][:6] == d[:6]:      # 같은 달인데 3주 넘게 떨어진 줄은 쓰지 않는다
            return None
        return self.v[self.k[j]]

    def aum(self, d):
        x = self.at(d)
        return x[0] * x[1] / 10000.0 if x else None                      # 백만 원


class Px:
    """실제 값 일봉(etfday)."""

    def __init__(self, code, b):
        R = [r for r in rows("newinfo", "etfday", "%s.csv" % code) if r["date"] <= b and float(r["close"]) > 0]
        self.d = [r["date"] for r in R]
        self.i = {d: i for i, d in enumerate(self.d)}
        self.o = [float(r["open"]) for r in R]
        self.c = [float(r["close"]) for r in R]
        self.v = [float(r["volume"]) for r in R]


def ts(xs):
    n = len(xs)
    if n < 2:
        return (n, xs[0] if xs else 0.0, 0.0)
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return (n, m, m / math.sqrt(v / n) if v > 0 else 0.0)


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0
    va, vb = st.variance(a), st.variance(b)
    s = math.sqrt(va / len(a) + vb / len(b))
    return (st.mean(a) - st.mean(b)) / s if s > 0 else 0.0


def f3(x):
    return "n %3d 평균 %+.3f%% t %+.2f" % ts(x)


def rank(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and xs[o[j + 1]] == xs[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2.0
        i = j + 1
    return r


def corr(a, b):
    n = len(a)
    if n < 3:
        return 0.0
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa > 0 and sb > 0 else 0.0


def spearman(a, b):
    return corr(rank(a), rank(b))


def pct_prev(hist, x):
    """앞의 값들(hist) 안에서 x의 자리 0 ~ 1."""
    if len(hist) < 60:
        return None
    return sum(1 for h in hist if h < x) / float(len(hist))


def night_flags(b):
    """밤 B(exit_lib.night_b와 같은 식)를 long/KOSDAQ.csv로 1996년부터."""
    K = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in rows("long", "KOSDAQ.csv") if r["date"] <= b]
    V = [(r["date"], float(r["c"])) for r in rows("long", "VIX.csv") if r["c"] not in ("", None)]
    vk = [x[0] for x in V]
    out = {}
    for i in range(6, len(K)):
        d = K[i][0]
        rng = [(K[i - j][2] - K[i - j][3]) / K[i - j][1] * 100 for j in range(1, 6) if K[i - j][1]]
        if len(rng) < 3 or sum(rng) <= 0 or not K[i - 1][4]:
            continue
        z = (K[i][4] / K[i - 1][4] - 1) * 100 / (sum(rng) / len(rng))
        jv = bisect.bisect_left(vk, d) - 1
        out[d] = z < -0.8 and jv >= 0 and V[jv][1] >= 20.0
    return out


def night_ret(c, o_next, extra=True):
    """종가 × (1 + 반 칸 + 0.05%)에 사서 다음 날 시가 단일가에 판 손익 %(수수료 양쪽)."""
    buy = c * (1 + (DE.half_tick(c) + DE.CLOSE_EXTRA) / 100.0) if extra else c
    return o_next * (1 - FEE) / (buy * (1 + FEE)) * 100 - 100


def build(b):
    U = {c: Units(c) for c in LEV + ("229200", "232080")}
    P = {c: Px(c, b) for c in ("233740", "229200")}
    return U, P


# ───────────────────────── W1
def w1(U, P, a, b, say):
    X, Q = P["233740"], P["229200"]
    NB = night_flags(b)
    # 식이 exit_lib와 같은가(시험대 달력이 있는 2019-11부터)
    dd = [u["d"] for u in L.days("233740", 1.0, "20191201", min(b, LOCK))]
    bad = sum(1 for d in dd if NB.get(d) != L.night_b(d))
    say("[W1] 밤 B 판정이 exit_lib.night_b와 다른 날 %d / %d" % (bad, len(dd)))
    R = []
    for d in X.d:
        if not (a <= d) or not NB.get(d):
            continue
        i = X.i[d]
        if i + 1 >= len(X.d) or i < 21 or d not in Q.i or Q.i[d] < 1:
            continue
        prev = X.d[i - 1]
        aum = sum((U[c].aum(prev) or 0.0) for c in LEV)
        if aum <= 0:
            continue
        r = abs(Q.c[Q.i[d]] / Q.c[Q.i[d] - 1] - 1)
        amt = sum(X.v[j] * X.c[j] for j in range(i - 20, i)) / 20.0 / 1e6       # 백만 원
        Pw = 2 * aum * r
        R.append({"d": d, "pa": Pw / amt, "pb": 2 * r * 100, "ret": night_ret(X.c[i], X.o[i + 1]), "aum": aum, "amt": amt})
    say("[W1] 밤 B %d밤(%s ~ %s) · 233740 밤 %s" % (len(R), R[0]["d"], R[-1]["d"], f3([x["ret"] for x in R])))
    say("     순자산 합(2배 넷, 조 원) 해마다 가운데 값: " + " ".join("%s %.2f" % (y, st.median([x["aum"] for x in R if x["d"][:4] == y]) / 1e6) for y in sorted({x["d"][:4] for x in R})))
    res = {}
    for key, nm in (("pa", "(가) P ÷ 233740 20일 평균 거래대금"), ("pb", "(나) 2 × |등락|(순자산 없음)")):
        ym = {}
        for x in R:
            ym.setdefault(x["d"][:4], []).append(x[key])
        dm = [x[key] - st.mean(ym[x["d"][:4]]) for x in R]
        rho = spearman(dm, [x["ret"] for x in R])
        n = len(R)
        t_rho = rho * math.sqrt((n - 2) / max(1e-9, 1 - rho * rho))
        hi, lo, hist, tag = [], [], [], {}
        for x in R:
            if len(hist) >= 20:
                m = st.median(hist)
                (hi if x[key] > m else lo).append(x)
                tag[x["d"]] = x[key] > m
            hist.append(x[key])
        H, Lo = [x["ret"] for x in hi], [x["ret"] for x in lo]
        say("  %s: ① 순위 상관 ρ %+.3f(t %+.2f, %d밤) ② 큰 밤 %s / 작은 밤 %s / 차 t %+.2f" % (nm, rho, t_rho, n, f3(H), f3(Lo), welch(H, Lo)))
        for nm2, f in (("~ 2020", lambda d: d < "20210101"), ("2021 ~", lambda d: d >= "20210101")):
            h2, l2 = [x["ret"] for x in hi if f(x["d"])], [x["ret"] for x in lo if f(x["d"])]
            say("      %s: 큰 밤 %s / 작은 밤 %s / 차 %+.3f%%p(t %+.2f)" % (nm2, f3(h2), f3(l2), (st.mean(h2) if h2 else 0) - (st.mean(l2) if l2 else 0), welch(h2, l2)))
        res[key] = (rho, t_rho, welch(H, Lo), tag)
    # 날마다 파일: 일반 계좌 밤 B 50% 대 (가) 큰 밤 75% · 작은 밤 25%
    tag = res["pa"][3]
    out = [(x["d"], 0.5 * x["ret"], (0.75 if tag[x["d"]] else 0.25) * x["ret"]) for x in R if x["d"] in tag]
    return out


# ───────────────────────── W2
def disc_series(U, X):
    """날마다 괴리 %와 dz(수준을 빼고 표준편차로 나눈 값). 앞날까지만 써서 만든다."""
    ds, raw = [], []
    for i, d in enumerate(X.d):
        u = U.at(d)
        if not u:
            continue
        ds.append(d)
        raw.append((X.c[i] / u[0] - 1) * 100)
    dz = {}
    for k in range(60, len(ds)):
        sd = st.pstdev(raw[k - 60:k])
        if sd > 0:
            dz[ds[k]] = (raw[k] - st.median(raw[k - 20:k])) / sd
    return dict(zip(ds, raw)), dz


def w2(U, P, a, b, say):
    d = L.D()
    NB = night_flags(b)
    raw2, dz2 = disc_series(U["233740"], P["233740"])
    raw1, dz1 = disc_series(U["229200"], P["229200"])
    for nm, raw in (("233740", raw2), ("229200", raw1)):
        ys = sorted({k[:4] for k in raw if k >= "20160101"})
        say("[W2] %s 괴리 %% 해마다 가운데 값 · 표준편차: %s" % (nm, " ".join("%s %+.2f/%.2f" % (y, st.median([v for k, v in raw.items() if k[:4] == y]), st.pstdev([v for k, v in raw.items() if k[:4] == y])) for y in ys)))
    # 기준가의 날짜 맞춤 확인(손익 아님): 기준가 등락과 종가 등락의 상관, 한 칸 밀었을 때와 견줌
    X = P["229200"]
    A, B, C = [], [], []
    for i in range(2, len(X.d) - 1):
        u0, u1, u2 = U["229200"].at(X.d[i - 1]), U["229200"].at(X.d[i]), U["229200"].at(X.d[i + 1])
        if u0 and u1 and u2 and X.d[i] >= "20160101":
            A.append(X.c[i] / X.c[i - 1] - 1)
            B.append(u1[0] / u0[0] - 1)
            C.append(u2[0] / u1[0] - 1)
    say("[W2] 229200 종가 등락과 기준가 등락의 상관: 같은 날로 맞춘 것 %.3f · 하루 밀린 것 %.3f(%d일)" % (corr(A, B), corr(A, C), len(A)))

    def nights(code):
        out = {}
        for i, day in enumerate(d.days[:-1]):
            nx = d.days[i + 1]
            if not (max(a, "20191101") <= day and nx <= b):
                continue
            c, o = d.c[code][i], d.o[code][i + 1]
            if c == c and o == o:
                out[day] = night_ret(c, o)
        return out

    N1, N2 = nights("229200"), nights("233740")
    say("[W2] 아무 밤: 229200 %s · 233740 %s · 그 가운데 밤 B 아닌 밤 233740 %s" % (f3(list(N1.values())), f3(list(N2.values())), f3([v for k, v in N2.items() if not NB.get(k)])))
    best = None
    for nm, dz, N in (("229200 괴리 → 229200 밤", dz1, N1), ("233740 괴리 → 233740 밤", dz2, N2), ("229200 괴리 → 233740 밤", dz1, N2)):
        for th in (-1.0, -1.5, -2.0):
            S = [(k, N[k]) for k in sorted(N) if k in dz and dz[k] <= th]
            no = [(k, v) for k, v in S if not NB.get(k)]
            h1, h2 = [v for k, v in no if k < "20230101"], [v for k, v in no if k >= "20230101"]
            say("  %s · dz ≤ %.1f: 모든 밤 %s | 밤 B 아닌 밤 %s (~2022 %s · 2023~ %s) · 가장 나쁜 밤 %+.2f" % (
                nm, th, f3([v for _, v in S]), f3([v for _, v in no]), f3(h1), f3(h2), min([v for _, v in no] or [0])))
            if nm.endswith("233740 밤") and nm.startswith("229200") and th == -1.5:
                best = no
    # 산 날의 칸: 어제의 dz가 직전 250일 안에서 아래 · 위 삼분위
    for nm, dz in (("233740", dz2), ("229200", dz1)):
        keys = sorted(dz)
        pos = {k: i for i, k in enumerate(keys)}
        for tag, (pa, pb) in (("본 기간 2021-01 ~", (max(a, "20210101"), b)), ("옛 기간 2019-11 ~ 2020", ("20191101", "20201231"))):
            lo, mid, hi = [], [], []
            for u in L.days("233740", 1.0, pa, pb):
                if not u["go"]:
                    continue
                prev = d.days[u["i"] - 1]
                if prev not in pos or pos[prev] < 250:
                    continue
                q = pct_prev([dz[k] for k in keys[pos[prev] - 250:pos[prev]]], dz[prev])
                r = L.day_ret(u)
                (lo if q <= 1 / 3 else hi if q >= 2 / 3 else mid).append(r)
            say("  [칸] 어제 %s 괴리 dz · %s: 아래 삼분위(할인으로 끝남) %s / 가운데 %s / 위 %s / 아래 − 위 t %+.2f" % (nm, tag, f3(lo), f3(mid), f3(hi), welch(lo, hi)))
    return [(k, 0.0, 0.5 * v) for k, v in (best or [])]


# ───────────────────────── W3
def w3(U, P, a, b, say):
    d = L.D()
    X = P["233740"]
    days = [x for x in X.d if x >= "20160101"]
    F1, TO = {}, {}
    for i in range(1, len(days)):
        d0, d1 = days[i - 1], days[i]
        num = den = 0.0
        for c in LEV:
            u0, u1 = U[c].at(d0), U[c].at(d1)
            if u0 and u1:
                num += (u1[1] - u0[1]) * u1[0] / 10000.0
                den += u0[0] * u0[1] / 10000.0
        if den > 0:
            F1[d1] = num / den * 100
        a0 = U["233740"].aum(d0)
        if a0:
            TO[d1] = X.v[X.i[d1]] * X.c[X.i[d1]] / 1e6 / a0 * 100
    ks = sorted(F1)
    kp = {k: i for i, k in enumerate(ks)}
    F5 = {ks[i]: sum(F1[ks[j]] for j in range(i - 4, i + 1)) for i in range(4, len(ks))}
    # 늦음 재기(손익 아님): 2차 시장 순매수(개인 + 외국인, etfflow) ÷ 순자산 과 k일 뒤의 233740 좌수 변화
    EF = {r["date"]: (float(r["foreign"] or 0) + float(r["person"] or 0)) for r in rows("newinfo", "etfflow", "233740.csv") if r["date"] <= b}
    u = U["233740"]
    own = {}
    for i in range(1, len(days)):
        u0, u1 = u.at(days[i - 1]), u.at(days[i])
        if u0 and u1:
            own[days[i]] = (u1[1] - u0[1]) / u0[1] * 100
    line = []
    for k in range(-1, 5):
        A, B = [], []
        for i, day in enumerate(days):
            if 0 <= i + k < len(days) and day in EF and days[i + k] in own and day in X.i:
                au = u.aum(day)
                if au:
                    A.append(EF[day] * X.c[X.i[day]] / 1e6 / au * 100)
                    B.append(own[days[i + k]])
        line.append("%+d일 %.2f" % (k, corr(A, B)))
    say("[W3] 233740: 2차 시장 순매수(개인 + 외국인) 대 k일 뒤 좌수 변화의 상관 — " + " · ".join(line))
    say("[W3] 하루 설정 비율 F1 %%: 가운데 값 %+.3f · 표준편차 %.3f · 5%% %+.2f · 95%% %+.2f (%d일)" % (
        st.median(F1.values()), st.pstdev(F1.values()), sorted(F1.values())[len(F1) // 20], sorted(F1.values())[-len(F1) // 20], len(F1)))

    def q_of(S, keys, pos, day):
        if day not in pos or pos[day] < 250:
            return None
        return pct_prev([S[k] for k in keys[pos[day] - 250:pos[day]]], S[day])

    sigs = {}
    for nm, S, lag in (("F1L0", F1, 1), ("F1L1", F1, 2), ("F5L0", F5, 1), ("F5L1", F5, 2), ("TO", TO, 1)):
        keys = sorted(S)
        sigs[nm] = (S, keys, {k: i for i, k in enumerate(keys)}, lag)
    Q9 = {u_["d"]: L.day_ret(u_) for u_ in L.days("229200", 0.7, "20191101", b)}
    cand = None
    for nm in ("F1L0", "F1L1", "F5L0", "F5L1", "TO"):
        S, keys, pos, lag = sigs[nm]
        for tag, (pa, pb) in (("본 기간", (max(a, "20210101"), b)), ("옛 기간", ("20191101", "20201231"))):
            lo, hi, lo9, hi9, rowsx = [], [], [], [], []
            for x in L.days("233740", 1.0, pa, pb):
                if not x["go"] or x["i"] < lag:
                    continue
                q = q_of(S, keys, pos, d.days[x["i"] - lag])
                if q is None:
                    continue
                r = L.day_ret(x)
                if q >= 2 / 3:
                    hi.append(r)
                    hi9.append(Q9.get(x["d"], NAN))
                elif q <= 1 / 3:
                    lo.append(r)
                    lo9.append(Q9.get(x["d"], NAN))
                rowsx.append((x["d"], x["w"] * r, x["w"] * r * (0.5 if q >= 2 / 3 else 1.0)))
            hi9, lo9 = [v for v in hi9 if v == v], [v for v in lo9 if v == v]
            say("  [칸] %s · %s: 위 삼분위 %s / 아래 %s / 위 − 아래 %+.3f%%p t %+.2f | 229200 위 %+.3f%% 아래 %+.3f%%" % (
                nm, tag, f3(hi), f3(lo), (st.mean(hi) if hi else 0) - (st.mean(lo) if lo else 0), welch(hi, lo), st.mean(hi9) if hi9 else 0, st.mean(lo9) if lo9 else 0))
            if nm == "F5L1" and tag == "본 기간":
                cand = rowsx
    # 쉬는 날의 새 층: F1L1이 아래 10% · 위 10%
    S, keys, pos, lag = sigs["F1L1"]
    allr, lo, hi = [], [], []
    for x in L.days("233740", 1.0, max(a, "20210101"), b):
        if x["go"] or x["pup2"] is None or x["i"] < lag:
            continue
        q = q_of(S, keys, pos, d.days[x["i"] - lag])
        r = L.day_ret(x)
        allr.append(r)
        if q is not None and q <= 0.10:
            lo.append((x["d"], r))
        if q is not None and q >= 0.90:
            hi.append((x["d"], r))
    for nm, Z in (("큰 환매(아래 10%)", lo), ("큰 설정(위 10%)", hi)):
        h1, h2 = [v for k, v in Z if k < "20230701"], [v for k, v in Z if k >= "20230701"]
        say("  [쉬는 날] %s 다음다음 날의 9시 1분 → 종가: %s (앞 %s · 뒤 %s) | 쉬는 날 전체 %s" % (nm, f3([v for _, v in Z]), f3(h1), f3(h2), f3(allr)))
    return cand or []


def write(name, R):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in R:
            w.writerow([r[0], "%.5f" % r[1], "%.5f" % r[2]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="20160101")
    ap.add_argument("--to", dest="b", default=LOCK)
    A = ap.parse_args()
    if A.b > LOCK and os.environ.get("T9_ROLE") != "verify":
        raise SystemExit("잠근 기간(%s 뒤)은 검증자만 돌린다(T9_ROLE=verify)" % LOCK)
    lines = []

    def say(s):
        print(s)
        lines.append(s)

    U, P = build(A.b)
    say("기간 %s ~ %s" % (A.a, A.b))
    r1 = w1(U, P, A.a, A.b, say)
    say("")
    r2 = w2(U, P, A.a, A.b, say)
    say("")
    r3 = w3(U, P, A.a, A.b, say)
    write("w1_p_size", r1)
    write("w2_disc_night", r2)
    write("w3_f5l1_half", r3)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "out.txt" if A.b <= LOCK else "out_verify.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
