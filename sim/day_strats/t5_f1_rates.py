#!/usr/bin/env python3
"""팀 5 · f1 후보: 판단 값(pup2)의 재료 43가지에 미국 10년 금리의 변화 둘을 더한다. 규칙 · 비용 · 넣는 돈은 지금 규칙 그대로.

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/day_strats/t5_f1_rates.py          찾은 기간(2022-01 ~ 2025-06)
  T5_ROLE=verify PYTHONPATH=. uv run … python sim/day_strats/t5_f1_rates.py                                        처음 보는 기간까지(2025-07 ~)
  … t5_f1_rates.py check                                                                                            그날 뒤의 값을 쓰지 않는지 · 저장된 pup2를 되풀이하는지
  T5_ROLE=verify PYTHONPATH=. uv run … python sim/day_strats/t5_f1_rates.py long                                   지수 대용 2008 ~(아무도 안 본 옛 자료, 앞의 5년으로만 배움)

더한 값(그날 아침 9시에 아는 것: 그날보다 앞선 미국 날짜까지)
  tn1  미국 10년 금리(^TNX) — 우리 앞 거래일 아침에 알던 값 → 오늘 아침에 아는 값의 변화(bp)      tn5  미국 5거래일 변화(bp)
  (T5_F1_SET=four면 달러지수 등락 dx1 · dx5도 더한다: 처음에 적은 묶음. 달러만 넣으면 나아지지 않아 뺐다)
왜: 금리가 내리면 먼 이익을 보고 사는 종목(바이오 · 소프트웨어 · 코스닥)이 오르는데 그 몫이 시가 간격에 다 들어가지 않고 낮에 이어진다(업종 순서로 확인: 헬스케어 > 코스닥 > 코스피 > 은행 > 보험).
배우기: pup2와 같다(2016-07 ~ 앞의 해까지, 모델 다섯 평균, 부스팅 · 숲은 난수 다섯). 기준: rethink.json의 a · g 그대로(TH="fixed"), 또는 새 판단 값으로 앞의 해들만 보고 다시 고름(TH="wf").
daily(kind) → {날: 계좌 %}. kind: gen_day 일반 낮 층만(t5lib.base("gen_day")와 견줌), pen 229200 70%(CD 이자 없음)
extra(kind) → {날: 지금 규칙 낮 층에 견준 차이 %} → t5lib.add("gen", extra())로 밤 층까지 더한 지금 추천과 견준다.
"""
import bisect
import csv
import json
import math
import os
import pickle
import statistics as st
import sys
import warnings

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import pupcore as PC, recal as RC, rethink as RT, t5lib as T  # noqa: E402
from sim.uscal import align  # noqa: E402

warnings.filterwarnings("ignore")
WORK = os.path.join(ROOT, "collect", "data", "team5", "f1")
EXPLORE = T.ROLE != "verify"
END = "20250701" if EXPLORE else "99999999"
CODE, OTHER = "233740", "122630"
FOUR = os.environ.get("T5_F1_SET") == "four"


class Rates:
    def __init__(self):
        spy = sorted(T.world("SPY"))
        self.S = {}
        for n in ("TNX", "DX_Y.NYB"):
            d = {k: v[3] for k, v in T.world(n).items() if v[3] == v[3] and v[3] > 0}
            d = align(d, spy)
            self.S[n] = (d, sorted(d))

    def at(self, n, day, k=0):
        d, ks = self.S[n]
        j = bisect.bisect_left(ks, day) - 1 - k           # day보다 앞선 미국 날짜만
        return d[ks[j]] if j >= 0 else None

    def row(self, day, prev):
        t0, t1, t5 = self.at("TNX", day), self.at("TNX", prev), self.at("TNX", day, 5)
        x0, x1, x5 = self.at("DX_Y.NYB", day), self.at("DX_Y.NYB", prev), self.at("DX_Y.NYB", day, 5)
        return [(t0 - t1) * 100, (t0 - t5) * 100] + ([math.log(x0 / x1) * 100, math.log(x0 / x5) * 100] if FOUR else [])


def raw():
    p = os.path.join(WORK, "raw_%s.pkl" % ("explore" if EXPLORE else "verify"))
    if not os.path.exists(p):
        DD = {c: PC.daily(c, END) for c in (CODE, OTHER)}
        pickle.dump((DD, *PC.fetch_ext(END)), open(p, "wb"))
    return pickle.load(open(p, "rb"))


def walk(days, X, y, win=0, first=0):
    """해마다 앞의 해로만(win이 있으면 앞의 win년으로만) 배운 다섯 모델의 평균."""
    yr, p = np.array([int(d[:4]) for d in days]), np.full(len(days), np.nan)
    X = PC.clip(X)
    for Y in sorted(set(yr)):
        tr, te = (yr < Y) & ((yr >= Y - win) if win else True), yr == Y
        if tr.sum() >= 400 and Y >= first:
            p[te] = np.mean([mk().fit(X[tr], (y[tr] > 0).astype(int)).predict_proba(X[te])[:, 1] for mk in PC.models5().values()], axis=0)
    return p


def pups(added=True):
    """{날: {"pup2", "gap", "vol5"}} — added=False면 지금의 pup2와 같은 값."""
    f = os.path.join(WORK, "pup_%s_%s_%s.json" % (("four" if FOUR else "rates") if added else "base", "explore" if EXPLORE else "verify", "".join(map(str, PC.SEEDS))))
    if os.path.exists(f):
        return json.load(open(f))
    DD, EXT, (FX, FXK) = raw()
    PF, R = {c: PC.pre_features(DD[c]) for c in DD}, Rates()
    ko, days, X = sorted(DD[OTHER]), [d for d in sorted(PF[CODE]) if d in PF[OTHER]], []
    for d in days:
        e, nq, gaps = PC.more(EXT, FX, FXK, d)
        X.append(PC.row(PF[CODE][d], PF[OTHER][d], d, e, nq, gaps) + (R.row(d, ko[bisect.bisect_left(ko, d) - 1]) if added else []))
    p = walk(days, X, np.array([PF[CODE][d]["y"] for d in days]))
    o = {d: {"pup2": round(float(q), 4), "gap": round(float(PF[CODE][d]["gap"]), 3), "vol5": round(float(PF[CODE][d]["vol5"]), 3)} for d, q in zip(days, p) if q == q}
    json.dump(o, open(f, "w"))
    return o


def plan(P, th="fixed"):
    if th == "fixed":
        return {y: (v["a"], v["g"]) for y, v in RT.load_plan().items()}
    day = {c: {d: r for d, r in v.items() if d < END} for c, v in RC.day_returns(RC.BASKET, real=True).items()}
    ds = [d for d in P if all(d in day[c] for c in (CODE, "229200"))]
    gz = {d: P[d]["gap"] / P[d]["vol5"] if P[d]["vol5"] else 0.0 for d in ds}
    zero = {c: {d: 0.0 for d in ds} for c in RC.BASKET}
    return {y: (v["a"], v["g"]) for y, v in RT.plan(P, ds, gz, day, zero, {n: {} for n in (20, 60, 120)})["B"].items()}


def trades(code=CODE, cost2=False):
    """{날: (9시 1분에 사서 종가 단일가에 판 %, 출렁임 비율)}"""
    D = {d: v for d, v in RC.load(code).items() if d < END}
    ds = sorted(D)
    w, o = dict(zip(ds, RT.vol_weights(ds, D))), {}
    for j in range(5, len(ds)):
        v5 = st.mean((D[q][1] - D[q][2]) / D[q][0] for q in ds[j - 5:j])
        op, c = D[ds[j]][0], D[ds[j]][3]
        b = T.buy_open(op, v5)
        o[ds[j]] = (T.net2(op, b, c, c) if cost2 else T.net(b, c), w[ds[j]] or 1.0)
    return o


def daily(kind="gen_day", added=True, th="fixed", cost2=False, a="20220101", a0=None):
    """{날: 계좌 %}(사는 날만). a0를 주면 오를 가능성 기준만 그 값으로 고정(간격 기준은 그대로)."""
    code, frac = ("229200", 0.7) if kind.startswith("pen") else (CODE, 1.0)
    P, R = pups(added), trades(code, cost2)
    H, o = plan(P, th), {}
    for d, p in P.items():
        if d >= a and d in R and d[:4] in H:
            A, G = a0 or H[d[:4]][0], H[d[:4]][1]
            if p["pup2"] >= A or (p["vol5"] and p["gap"] / p["vol5"] >= G):
                o[d] = R[d][0] * R[d][1] * frac
    return o


def extra(kind="gen_day", th="fixed", cost2=False, a0=None):
    n, b = daily(kind, True, th, cost2, a0=a0), daily(kind, False, "fixed", cost2)
    return {d: n.get(d, 0.0) - b.get(d, 0.0) for d in set(n) | set(b)}


# ---------------------------------------------------------------- 옛 자료(지수 대용, sim/longrun.py와 같은 대용 · 비용 · 규칙)
def long_daily(added=True, win=5, a0=0.58, g0=None):
    """코스닥 지수 2배 대용으로 2004-04 ~, 앞의 win년으로만 배움. 기준은 a0(와 g0) 고정 → ({날: 계좌 %}, {날: 판단 값}, {날: 낮 %}). explore에서는 2022-01 ~ 2025-06만 돌려준다."""
    from sim import longrun as LR
    KQ, KS = LR.load("KOSDAQ"), LR.load("KOSPI")
    PF, PO = PC.pre_features(LR.lev(KQ, 2)), PC.pre_features(LR.lev(KS, 2))
    EXT, FX, FXK = LR.ext_series()
    R, kd = Rates(), sorted(KQ)
    pos = {d: i for i, d in enumerate(kd)}
    days = [d for d in sorted(PF) if d in PO and LR.START <= d < END]
    X = []
    for d in days:
        e, nq, gaps = PC.more(EXT, FX, FXK, d)
        X.append(PC.row(PF[d], PO[d], d, e, nq, gaps) + (R.row(d, kd[pos[d] - 1]) if added else []))
    p = walk(days, X, np.array([PF[d]["y"] for d in days]), win, 2022 if EXPLORE else 0)
    v5 = {d: PF[d]["vol5"] for d in days}
    ref, o, q, r = {}, {}, {}, {}
    for d, s in zip(days, p):
        if s != s or (EXPLORE and d < "20220101"):
            continue
        Y = d[:4]
        if Y not in ref:
            v = [v5[k] for k in days if str(int(Y) - 2) <= k[:4] < Y]
            ref[Y] = st.median(v) if len(v) >= 60 else None
        pc, (op, _, _, c, _) = KQ[kd[pos[d] - 1]][3], KQ[d]
        r[d] = ((1 + 2 * (c / pc - 1)) / (1 + 2 * (op / pc - 1)) - 1) * 100 - (LR.SLIP_K * v5[d] + 0.05) - LR.FEE2
        q[d] = float(s)
        if s >= a0 or (g0 and PF[d]["gapz"] >= g0):
            o[d] = r[d] * (min(1.0, ref[Y] / v5[d]) if ref[Y] else 1.0)
    return o, q, r


def show(name, o, n_all):
    e = pk = 1.0
    m = 0.0
    for d in sorted(o):
        e *= 1 + o[d] / 100
        pk = max(pk, e)
        m = min(m, e / pk - 1)
    v = sorted(o.values())
    f = lambda x: (math.prod(1 + i / 100 for i in x) - 1) * 100
    ys = sorted({d[:4] for d in o})
    print("%-22s %4d일(전체 %d) 합 %+.1f%% 폭 %.1f 좋은 3일 빼면 %+.1f 10일 빼면 %+.1f | %s" % (name, len(o), n_all, (e - 1) * 100, m * 100, f(v[:-3]), f(v[:-10]), " ".join("%s %+.1f(%d)" % (y[2:], f([o[d] for d in o if d[:4] == y]), sum(d[:4] == y for d in o)) for y in ys)))


def auc(pairs):
    """[(판단 값, 낮 %)] → 맞히는 힘"""
    from sklearn.metrics import roc_auc_score
    return roc_auc_score([r > 0 for _, r in pairs], [p for p, _ in pairs])


if __name__ == "__main__":
    if "check" in sys.argv:        # 그날 뒤의 값을 쓰지 않는가: 금리 자료를 어느 날 앞에서 끊어도 그날 값이 같은지
        R, days = Rates(), sorted(pups(True))
        full = {n: v for n, v in R.S.items()}
        for d, prev in list(zip(days[1:], days))[::37]:
            a = R.row(d, prev)
            R.S = {n: ({k: x for k, x in v[0].items() if k < d}, [k for k in v[1] if k < d]) for n, v in full.items()}
            assert R.row(d, prev) == a, d
            R.S = full
        old = json.load(open(os.path.join(ROOT, "collect", "data", "pup_233740.json")))
        b = pups(False)
        print("금리 값은 앞에서 끊어도 같음 · 지금 재료로 다시 배운 값과 저장된 pup2의 가장 큰 차이 %.4f(%d일)" % (max(abs(b[d]["pup2"] - old[d]["pup2"]) for d in b if d in old and old[d].get("pup2") is not None), len(b)))
        sys.exit()
    if "long" in sys.argv:
        for nm, ad in (("지금 재료", False), ("+ 금리", True)):
            o, q, r = long_daily(ad)
            show("대용 " + nm, o, len(q))
            for a, b in (("2004", "2009"), ("2010", "2015"), ("2016", "2021"), ("2022", "2027")):
                L = [(q[d], r[d]) for d in q if a <= d[:4] <= b]
                hi = [x for p, x in L if p >= 0.58]
                if len(L) > 50:
                    print("     %s ~ %s 맞히는 힘 %.3f, 0.58 이상 %d일 한 번 %+.2f%%" % (a, b, auc(L), len(hi), st.mean(hi) if hi else 0))
        sys.exit()
    R = trades()
    for a, b in (("20220101", "20250630"),) + (() if EXPLORE else (("20250701", "99999999"), ("20220101", "99999999"))):
        print("== %s ~ %s" % (a, b if b < "9" else "끝"))
        for nm, ad in (("지금 재료", False), ("+ 금리", True)):
            P = {d: p for d, p in pups(ad).items() if a <= d <= b and d in R}
            hi = [R[d][0] for d, p in P.items() if p["pup2"] >= 0.58]
            print("%-10s 맞히는 힘 %.3f, 0.58 이상 %d일 한 번 %+.2f%%" % (nm, auc([(p["pup2"], R[d][0]) for d, p in P.items()]), len(hi), st.mean(hi)))
            for tag, k in (("일반 낮 층", {}), ("비용 두 배", {"cost2": True}), ("기준 다시 고름", {"th": "wf"}), ("퇴직연금 229200", {"kind": "pen"})):
                show("  " + tag, {d: v for d, v in daily(added=ad, **k).items() if a <= d <= b}, len(P))
        for x in (0.54, 0.56, 0.60, 0.62):
            for nm, ad in (("지금 재료", False), ("+ 금리", True)):
                show("  기준 %.2f %s" % (x, nm), {d: v for d, v in daily(added=ad, a0=x).items() if a <= d <= b}, 0)
        T.add("gen", extra(), a, b, name="추천에 바꿔 넣음")
        T.add("pen", extra("pen"), a, b, name="퇴직연금에 바꿔 넣음")
