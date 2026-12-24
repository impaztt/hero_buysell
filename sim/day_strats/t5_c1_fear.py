#!/usr/bin/env python3
"""t5_c1 공포 뒤에 들기(팀 5 c1, 2026-12-22) — 시험대 전략이 아니라 혼자 도는 계산이다.

규칙
  판정  한국 D일 장 끝에, D일보다 앞선 마지막 미국 거래일의 VIX 종가 ≥ v(30)이면 공포 신호.
  들기  신호가 처음 온 날 종가에 1/4, 그 뒤 10거래일마다 1/4씩(steps · gap) 모두 네 번. 마지막 신호일부터 hold(40)거래일 뒤 종가에 모두 판다.
        (신호가 다시 오면 기간이 늘어난다. 나눠 사는 순서는 처음 산 날부터 센다.)
  종목  KODEX 200(069500, 1배라 퇴직연금에서도 된다). 비중 퇴직연금 0.35 · 일반 0.5(이웃 0.2).
  얹기  낮 층이 사는 날 자리가 모자라면(합이 퇴직연금 0.7 · 일반 1.0을 넘으면) 넘는 몫만 9시 1분에 팔고 장 끝에 다시 산다. 공포 구간의 이익은 밤에 나고 낮은 0 근처였다(1998~2003년만 예외).
비용  살 때 · 팔 때 각 0.075%(반 칸 + 0.05% + 수수료 0.015%). 두 배는 cost=0.0015.

찾은 기간(1990 ~ 2015)은 코스피 · S&P500 지수만 봤다. 2016년 뒤, 069500 일봉(2002 ~), 코스닥 · 닛케이 · 항셍 · 대만 · 유로스톡스는 열지 않았다.

  python3 sim/day_strats/t5_c1_fear.py                    찾은 기간(1990 ~ 2015)
  T5_ROLE=verify python3 sim/day_strats/t5_c1_fear.py     처음 보는 기간 · 다른 나라 · 지금 추천에 더하기까지

열기 전에 정한 통과 기준(셋 모두): ① 코스피 2016년 뒤 사건 초과의 평균이 플러스이고 밀기 p ≤ 0.10 ② 닛케이 · 항셍 · 대만 · 유로스톡스 · 코스닥 전 기간에서 든 날 하루 평균이
안 든 날보다 높은 곳이 다섯 중 넷 이상 ③ 퇴직연금 0.35를 더했을 때 2022년 뒤 · 2025-07 뒤 모두 비용 두 배로도 지금 추천보다 높고, 가장 좋은 사건 하나를 빼도 낮아지지 않는다.
사건은 1년에 0.7번이라 새 날로는 증명할 수 없다. 나라가 달라도 VIX 사건은 같은 날이므로 독립된 표본이 다섯 배로 늘어나는 것은 아니다.

검증자가 쓰는 함수
  daily(mkt=None, **p)   비중 1로 들었을 때의 날마다 손익 {날: %}(비용 뺌, 종가 → 종가). mkt: 069500(verify의 기본) · KOSPI(explore의 기본) · KOSPI200 · KOSDAQ · SPX · N225 · HSI · TWII · STOXX50E
  layer(acct, w=None, **p)  지금 추천에 더할 몫 {날: %}. acct = "pen" · "gen". sim.t5lib.add(acct, layer(acct))
  p: v, hold, steps, gap, cost. 이웃과 견줄 판: steps=1(한 번에) · gap=5 · gap=15 · v=28 · 32 · hold=30 · 50
"""
import bisect
import csv
import json
import math
import os
import random
import statistics as st
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim.uscal import align

DATA = os.path.join(ROOT, "collect", "data")
VERIFY = os.environ.get("T5_ROLE", "explore") == "verify"
END = "99999999" if VERIFY else "20151231"           # 탐색자는 2015년까지만
PARAMS = {"v": 30.0, "hold": 40, "steps": 4, "gap": 10, "cost": 0.00075}
W = {"pen": 0.35, "gen": 0.5}
CAP = {"pen": 0.7, "gen": 1.0}
WORLD = ("N225", "HSI", "TWII", "STOXX50E")


def _csv(*p):
    with open(os.path.join(DATA, *p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(mkt):
    """→ [(날, 시가, 종가)]"""
    if mkt in ("KOSPI", "KOSPI200", "SPX", "KOSDAQ", "VIX"):
        if mkt == "KOSDAQ" and not VERIFY:
            raise SystemExit("KOSDAQ은 검증자만 연다")
        R = [(r["date"], float(r["o"] or 0), float(r["c"] or 0)) for r in _csv("long", mkt + ".csv")]
    else:
        if not VERIFY:
            raise SystemExit(mkt + "은 검증자만 연다")
        R = [(r["date"], float(r["open"] or 0), float(r["close"] or 0)) for r in _csv("newinfo", "world" if mkt in WORLD else "etfday", mkt + ".csv")]
    return [x for x in R if "19900101" <= x[0] <= END and x[2] > 0]


def vix():
    ref = [r[0] for r in load("SPX")]
    V = align({d: c for d, _, c in load("VIX")}, ref)
    k = sorted(V)
    return k, [V[d] for d in k]


def weights(days, v=30.0, hold=40, steps=4, gap=10, cost=None):
    """target[i] = i번째 날 종가에 정하는 비중(0 ~ 1). 그 비중으로 i 종가 → i+1 종가를 든다."""
    K, X = vix()
    out, last, first = [], -10 ** 9, None
    for i, d in enumerate(days):
        j = bisect.bisect_left(K, d) - 1
        if j >= 0 and X[j] >= v:
            last = i
        if i - last >= hold:                             # 마지막 신호일에서 hold거래일 뒤 종가에 판다
            first = None
            out.append(0.0)
        else:
            first = i if first is None else first
            out.append(min(steps, 1 + (i - first) // gap) / steps)
    return out


def _run(R, T, cost):
    """날마다 {날: %}: 전날 종가에 정한 비중으로 든 손익 − 그날 종가에 비중을 바꾼 비용."""
    o = {}
    for i in range(1, len(R)):
        w = T[i - 1]
        x = w * (R[i][2] / R[i - 1][2] - 1) - abs(T[i] - w) * cost
        if w or T[i]:
            o[R[i][0]] = x * 100
    return o


def daily(mkt=None, **p):
    q = dict(PARAMS, **p)
    R = load(mkt or ("069500" if VERIFY else "KOSPI"))
    return _run(R, weights([r[0] for r in R], **q), q["cost"])


# ------------------------------------------------------------------ 지금 추천에 얹기
def mix(R, T, w, used, cap, cost=0.00075):
    """R = [(날, 시, 종)], T = 비중(0 ~ 1), used = {날: 낮 층이 그날 쓰는 비중}. → {날: %}(계좌 대비)"""
    o = {}
    for i in range(1, len(R)):
        d, op, cl = R[i]
        f, pc = w * T[i - 1], R[i - 1][2]
        if not f and not T[i]:
            continue
        x = min(f, max(0.0, f + used.get(d, 0.0) - cap))                       # 9시 1분에 비켜 줄 몫
        op = op if op > 0 else pc
        r = (f - x) * (cl / pc - 1) + x * (op / pc - 1)                         # 비켜 준 몫은 밤만 든다
        r -= x * cost + abs(w * T[i] - (f - x)) * cost                          # 9시 1분 매도 + 장 끝에 다시 맞추기
        o[d] = r * 100
    return o


def day_used(acct):
    """낮 층이 쓰는 비중 {날: 비중}: 지금 규칙(rethink.json)이 사는 날 × 출렁임 비율. 일반은 233740 × 1, 퇴직연금은 229200 × 0.7"""
    from sim import rethink as RT
    P = {d: x for d, x in json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8")).items() if d <= END}
    plan = RT.load_plan()
    code = {"gen": "233740", "pen": "229200"}[acct]
    D = {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in _csv("long", code + ".csv") if r["date"] <= END}
    days = sorted(d for d in P if d in D)
    vw = RT.vol_weights(days, D) if days else []
    return {d: CAP[acct] * (x if x is not None else 1.0) for d, x in zip(days, vw) if RT.go_b(P[d], plan.get(d[:4]))}


def layer(acct, w=None, mkt=None, **p):
    q = dict(PARAMS, **p)
    R = load(mkt or ("069500" if VERIFY else "KOSPI"))
    return mix(R, weights([r[0] for r in R], **q), W[acct] if w is None else w, day_used(acct), CAP[acct], q["cost"])


# ------------------------------------------------------------------ 채점
def events(mkt, a="0", b="99999999", **p):
    """사건마다 (첫 산 날 뒤 첫날, 끝, 거래일, 손익 합 %, 같은 비중을 아무 때나 들었을 때를 뺀 초과 %)"""
    q = dict(PARAMS, **p)
    R = [r for r in load(mkt)]
    T = weights([r[0] for r in R], **q)
    I = [i for i in range(1, len(R)) if a <= R[i][0] <= b]
    if len(I) < 60:
        return [], None
    ret = [0.0] + [(R[i][2] / R[i - 1][2] - 1) * 100 for i in range(1, len(R))]
    mu = st.mean(ret[i] for i in I)
    E, cur = [], None
    for i in I:
        f = T[i - 1]
        if f:
            cur = cur or [R[i][0], None, 0, 0.0, 0.0]
            x = f * ret[i] - abs(T[i] - f) * q["cost"] * 100
            cur[1], cur[2], cur[3], cur[4] = R[i][0], cur[2] + 1, cur[3] + x, cur[4] + x - f * mu
        elif cur:
            E.append(tuple(cur)); cur = None
    if cur:
        E.append(tuple(cur))
    on, off = [ret[i] for i in I if T[i - 1]], [ret[i] for i in I if not T[i - 1]]
    d = {R[i][0]: T[i - 1] * ret[i] - abs(T[i] - T[i - 1]) * q["cost"] * 100 for i in I}
    x = list(d.values())
    e = pk = 1.0; dd = 0.0; eh = ph = 1.0; dh = 0.0
    for i, v in zip(I, x):
        e *= 1 + v / 100; pk = max(pk, e); dd = min(dd, e / pk - 1)
        eh *= 1 + ret[i] / 100; ph = max(ph, eh); dh = min(dh, eh / ph - 1)
    y = (datetime.strptime(R[I[-1]][0], "%Y%m%d") - datetime.strptime(R[I[0]][0], "%Y%m%d")).days / 365.25
    rnd, tw = random.Random(1), [T[i - 1] for i in I]
    base, n = sum(t * ret[i] for t, i in zip(tw, I)), len(I)
    rr = [ret[i] for i in I]
    hit = 0
    for _ in range(300):
        k = rnd.randrange(20, n - 20)
        s = tw[k:] + tw[:k]
        hit += sum(t * r for t, r in zip(s, rr) if t) >= base
    sh = lambda v: st.mean(v) / st.pstdev(v) * math.sqrt(245) if st.pstdev(v) else 0.0
    s3 = sorted(x)
    return E, {"on%": 100.0 * len(on) / n, "avg_w": st.mean(tw), "on": st.mean(on) if on else 0.0, "off": st.mean(off) if off else 0.0, "cagr": (e ** (1 / y) - 1) * 100, "mdd": dd * 100, "sh": sh(x),
               "hold_cagr": (eh ** (1 / y) - 1) * 100, "hold_mdd": dh * 100, "hold_sh": sh(rr), "p": hit / 300, "minus3d": sum(s3[:-3]), "sum": sum(x), "minus3e": sum(sorted(z[3] for z in E)[:-3])}


def table(mkt, a="0", b="99999999", name="", detail=False, **p):
    E, o = events(mkt, a, b, **p)
    if not o or not E:
        return print("%-10s 자료나 사건이 없음" % mkt)
    ex = [z[4] for z in E]
    t = st.mean(ex) / st.stdev(ex) * math.sqrt(len(ex)) if len(ex) > 2 else float("nan")
    print("%-9s %-14s 든 날 %2.0f%%(평균 비중 %.2f) 하루 %+.3f 대 안 든 날 %+.3f · 1년 %+.1f%% 폭 %.0f 샤프 %.2f(늘 들기 %+.1f · %.0f · %.2f) · 사건 %d 이김 %d 평균 %+.1f 초과 t %.1f · 합 %+.0f, 좋은 3일 빼면 %+.0f, 좋은 3사건 빼면 %+.0f · 밀기 p %.2f" % (
        mkt, name, o["on%"], o["avg_w"], o["on"], o["off"], o["cagr"], o["mdd"], o["sh"], o["hold_cagr"], o["hold_mdd"], o["hold_sh"], len(E), sum(z[3] > 0 for z in E), st.mean(z[3] for z in E), t, o["sum"], o["minus3d"], o["minus3e"], o["p"]))
    if detail:
        print("           " + "  ".join("%s~%s %+.0f" % (z[0], z[1][2:], z[3]) for z in E))


def main():
    print("== 찾은 기간 1990 ~ 2015(지수, 비중 1, 비용 뺌)")
    V = [("기본", {}), ("비용 두 배", {"cost": 0.0015}), ("한 번에", {"steps": 1}), ("5일마다", {"gap": 5}), ("15일마다", {"gap": 15}), ("VIX 28", {"v": 28}), ("VIX 32", {"v": 32}), ("30일", {"hold": 30}), ("50일", {"hold": 50})]
    for m in ("KOSPI", "SPX", "KOSPI200"):
        for n, p in V:
            table(m, "0", "20151231", n, detail=n == "기본", **p)
    for u, w in (("1990", "1997"), ("1998", "2003"), ("2004", "2009"), ("2010", "2015")):
        table("KOSPI", u + "0101", w + "1231", u + "~" + w)
        table("SPX", u + "0101", w + "1231", u + "~" + w)
    if not VERIFY:
        return
    print("\n== 처음 보는 자료")
    for m in ("KOSPI", "069500", "SPX", "KOSPI200"):
        for n, p in V[:5]:
            table(m, "20160101", "99999999", n, detail=n == "기본", **p)
    for m in WORLD + ("KOSDAQ", "069500"):
        table(m, name="전 기간", detail=True)
        table(m, name="전 기간 한 번에", steps=1)
    from sim import t5lib as T5
    for acct in ("pen", "gen"):
        for w in (0.2, W[acct]):
            for n, p in (("기본", {}), ("두 배 비용", {"cost": 0.0015}), ("한 번에", {"steps": 1})):
                L = layer(acct, w, **p)
                for a in ("20220101", "20250701"):
                    T5.add(acct, L, a=a, name="%s %.2f %s" % (acct, w, n))


if __name__ == "__main__":
    main()
