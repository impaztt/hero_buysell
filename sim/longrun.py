#!/usr/bin/env python3
"""장기 시험(§4-50): ETF 대신 지수로 만든 대용 ETF로 2004 ~ 2026년을 하루씩 돈다. 판단 모델도, 기준도 해마다 그 앞의 해로만 배우고 고른다.

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.longrun     (먼저 python3 collect/naver_index.py)

왜: ETF 일봉은 2019-11부터, 판단 값(pup2)은 2019년부터라 규칙을 2022 ~ 2026년(5년)만 볼 수 있었다. 지수는 훨씬 길다
(코스닥 1996 ~, 코스피 1990 ~, S&P500 1970 ~, 나스닥 1971 ~, 반도체 1994 ~, VIX 1990 ~, 원 · 달러 2004-04 ~). 판단 재료가 모두 갖춰지는 2004-04부터 시작한다.

대용(collect/data/long/)
  코스닥150레버리지(233740) ≈ 코스닥 종합지수의 2배(날마다 전날 종가에서 다시 맞춤): 그날 값 = 전날 값 × (1 + 2 × 지수의 전날 종가 대비 등락).
    그래서 그날 시가 → 종가 = (1 + 2 × (종가 ÷ 전날 종가 − 1)) ÷ (1 + 2 × (시가 ÷ 전날 종가 − 1)) − 1, 밤 = 2 × (다음 날 시가 ÷ 종가 − 1).
  코스닥150(229200) ≈ 코스닥 종합지수(1배). 코스닥150 지수는 네이버에 없어서 종합지수로 대신한다(실제 ETF와 얼마나 같은지는 겹치는 해로 잰다).
  다른 종목(KODEX 레버리지) ≈ 코스피 지수의 2배.
판단 재료 43가지는 sim/pupcore.py와 같다(대용 ETF 두 개 + 미국 셋 · VIX · 두 지수 · 환율). 모델도 같다(다섯 평균, 난수 다섯).
비용: 9시 1분 = 0.027 × 대용의 직전 5일 하루 폭 + 호가 반 칸(레버리지 0.05%, 1배 0.02%), 수수료 왕복 0.03%, 장 끝에 사면 반 칸 + 0.05%.
규칙: 낮 층 = 오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭(a · g는 해마다 앞의 해들로, 이웃 3 × 3 평균이 가장 높은 곳), 넣는 돈 = 출렁임에 맞춤.
  밤 층 B = 코스닥 지수가 직전 5일 폭의 k배 넘게 빠지고 앞날 VIX ≥ v면 장 끝에 사서 다음 날 시가에(넣는 돈 0.5 × 출렁임 비율).
  k · v는 '설계값 고정(0.8 · 20)'과 '해마다 앞의 해로 고름(꺼짐 포함)' 둘 다 낸다.
한계: 코스닥 종합지수 ≠ 코스닥150, 레버리지 ETF의 보수 · 괴리는 빼지 않았다, 2016-07 앞은 장이 15:00에 닫혔다.
"""
import bisect
import csv
import json
import math
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from sim import pupcore as PC  # noqa: E402

LONG = os.path.join(ROOT, "collect", "data", "long")
OUT = os.path.join(ROOT, "collect", "data", "longrun%s.json" % ("_w" + os.environ["LONGRUN_WIN"] if os.environ.get("LONGRUN_WIN", "0") != "0" else ""))
SLIP_K, FEE2 = 0.027, 0.03
GA = (0.45, 0.48, 0.50, 0.52, 0.55, 0.58, 0.60, 1.01)
GG = (0.4, 0.5, 0.6, 0.8, 1.0, 99.0)
GK = (0.5, 0.8, 1.2, 99.0)
GV = (0.0, 20.0, 25.0)
START = "20040401"


def load(name):
    with open(os.path.join(LONG, name + ".csv"), encoding="utf-8") as f:
        R = list(csv.DictReader(f))
    if "o" not in R[0]:
        return {r["date"]: float(r["c"]) for r in R}
    return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r.get("v") or 0)) for r in R}


def lev(D, k, start="20000101"):
    """지수 일봉 → k배 대용 ETF 일봉(날마다 전날 종가에서 다시 맞춤)."""
    ds = [d for d in sorted(D) if d >= start]
    out, L = {}, 10000.0
    for i in range(1, len(ds)):
        pc = D[ds[i - 1]][3]
        o, h, l, c, v = D[ds[i]]
        f = lambda x: L * (1 + k * (x / pc - 1))
        out[ds[i]] = (f(o), f(h), f(l), f(c), v)
        L = f(c)
    return out


def ext_series():
    E = {}
    for k, n in (("nq", "NASDAQ"), ("sox", "SOX"), ("spx", "SPX"), ("vix", "VIX"), ("kq", "KOSDAQ"), ("ks", "KOSPI")):
        S = {d: v[:4] for d, v in load(n).items()}
        E[k] = (S, sorted(S))
    F = load("USDKRW")
    return E, F, sorted(F)


def comp(rs):
    E = 1.0
    for r in rs:
        E *= 1 + r / 100
    return (E - 1) * 100


def mdd(rs):
    E = pk = 1.0
    m = 0.0
    for r in rs:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    return m * 100


def main():
    KQ, KS = load("KOSDAQ"), load("KOSPI")
    own, oth = lev(KQ, 2), lev(KS, 2)
    EXT, FX, FXK = ext_series()
    PF, PO = PC.pre_features(own), PC.pre_features(oth)
    days = [d for d in sorted(PF) if d in PO and d >= START and d in KQ]
    rows = []
    for d in days:
        f, nq, gaps = PC.more(EXT, FX, FXK, d)
        rows.append(PC.row(PF[d], PO[d], d, f, nq, gaps))
    X = PC.clip(rows)
    y = np.array([PF[d]["y"] for d in days])
    yr = np.array([int(d[:4]) for d in days])
    M5 = PC.models5()
    P = np.full((len(M5), len(days)), np.nan)
    win = int(os.environ.get("LONGRUN_WIN", "0"))     # 0 = 앞의 해 전부로 배움, 5 = 앞의 5년만(최근 자료로 다시 배움)
    for Y in sorted(set(yr)):
        tr, te = (yr < Y) & ((yr >= Y - win) if win else True), yr == Y
        if tr.sum() < 400:
            continue
        for k, make in enumerate(M5.values()):
            P[k, te] = make().fit(X[tr], (y[tr] > 0).astype(int)).predict_proba(X[te])[:, 1]
        print("  %d 배움 %d일" % (Y, tr.sum()), flush=True)
    pup2 = P.mean(axis=0)
    from sklearn.metrics import roc_auc_score
    ok = ~np.isnan(pup2)
    print("판단 값: %s ~ %s, 채점 %d일, AUC %.3f" % (days[int(np.argmax(ok))], days[-1], ok.sum(), roc_auc_score(y[ok] > 0, pup2[ok])))

    # 날마다의 값
    kd = sorted(KQ)
    kpos = {d: i for i, d in enumerate(kd)}
    vixS, vixK = EXT["vix"]
    D = {}
    for i, d in enumerate(days):
        if np.isnan(pup2[i]):
            continue
        j = kpos[d]
        pc, (o, h, l, c, _) = KQ[kd[j - 1]][3], KQ[d]
        nxt = kd[j + 1] if j + 1 < len(kd) else None
        v5L, v5I = PF[d]["vol5"], PF[d]["vol5"] / 2
        day2 = ((1 + 2 * (c / pc - 1)) / (1 + 2 * (o / pc - 1)) - 1) * 100 - (SLIP_K * v5L + 0.05) - FEE2
        day1 = (c / o - 1) * 100 - (SLIP_K * v5I + 0.02) - FEE2
        rng = [(KQ[kd[q]][1] - KQ[kd[q]][2]) / KQ[kd[q]][0] * 100 for q in range(j - 5, j)]
        z = (c / pc - 1) * 100 / (sum(rng) / 5)
        vj = bisect.bisect_left(vixK, d) - 1
        night2 = 2 * (KQ[nxt][0] / c - 1) * 100 - (0.05 + 0.05) - FEE2 if nxt else None
        D[d] = {"p": float(pup2[i]), "gz": PF[d]["gapz"], "v5": v5L, "day2": day2, "day1": day1, "z": z, "vix": vixS[vixK[vj]][3] if vj >= 0 else None,
                "night2": night2, "nxt": nxt, "kq": (c / pc - 1) * 100}
    ds = sorted(D)
    # 넣는 돈(출렁임): 앞 2년 대용 하루 폭의 가운데 값 ÷ 직전 5일
    ref = {}
    for d in ds:
        Y = d[:4]
        if Y not in ref:
            v = [D[q]["v5"] for q in ds if str(int(Y) - 2) <= q[:4] < Y]
            ref[Y] = st.median(v) if len(v) >= 60 else None
        D[d]["vw"] = 1.0 if not ref[Y] else min(1.0, ref[Y] / D[d]["v5"])
    years = sorted({d[:4] for d in ds})

    # 해마다 기준(낮 층): 앞의 해들 대용 2배의 순 낮 손익 합, 이웃 3 × 3 평균
    plan = {}
    for Y in years[2:] + [str(int(years[-1]) + 1)]:
        tr = [d for d in ds if d[:4] < Y]
        S = {(a, g): sum(D[d]["day2"] for d in tr if D[d]["p"] >= a or D[d]["gz"] >= g) for a in GA for g in GG}

        def sm(i, j):
            v = [S[(GA[ii], GG[jj])] for ii in (i - 1, i, i + 1) for jj in (j - 1, j, j + 1) if 0 <= ii < len(GA) and 0 <= jj < len(GG)]
            return sum(v) / len(v)
        bi, bj = max(((i, j) for i in range(len(GA)) for j in range(len(GG))), key=lambda q: (round(sm(*q), 9), -GA[q[0]], -GG[q[1]]))
        # 밤 층: 앞의 해들 밤 순손익 합, 동점이면 꺼짐(99) 쪽
        def ns(k, v):
            return round(sum(D[d]["night2"] for d in tr if D[d]["night2"] is not None and D[d]["z"] < -k and (D[d]["vix"] or 0) >= v), 9)
        kv = max(((k, v) for k in GK for v in GV), key=lambda q: (ns(*q) if q[0] != 99.0 else 0.0, q[0] == 99.0, q[1]))
        if ns(*kv) <= 0:
            kv = (99.0, 0.0)
        plan[Y] = {"a": GA[bi], "g": GG[bj], "k": kv[0], "v": kv[1]}

    def sim(lev2=True, frac=1.0, night=None, nfrac=0.5):
        """night: None 없음, "fix" 0.8 · 20 고정, "wf" 해마다 고름 → 날짜별 계좌 수익률 %(그날 아침 밤 몫 + 낮 몫)"""
        out = []
        carry = 0.0
        for d in ds:
            Y = d[:4]
            if Y not in plan:
                continue
            p = plan[Y]
            x = D[d]
            r = (1 + carry / 100)
            go = x["p"] >= p["a"] or x["gz"] >= p["g"]
            w = frac * x["vw"]
            r *= 1 + (w * (x["day2"] if lev2 else x["day1"]) / 100 if go else 0.0)
            carry = 0.0
            if night and x["night2"] is not None:
                k, v = (0.8, 20.0) if night == "fix" else (p["k"], p["v"])
                if k < 99 and x["z"] < -k and (x["vix"] or 0) >= v:
                    carry = nfrac * x["vw"] * (x["night2"] if lev2 else x["night2"] / 2)
            out.append((d, (r - 1) * 100, go))
        return out

    R = {"일반 · 지금 규칙(낮 층)": sim(True, 1.0, None), "일반 · 추천(+ 밤 층 B 절반, 0.8 · 20 고정)": sim(True, 1.0, "fix"),
         "일반 · 밤 층도 해마다 고름": sim(True, 1.0, "wf"), "퇴직연금 · 지금 규칙(1배 70%)": sim(False, 0.7, None)}
    hold = {}
    for d in ds:
        hold.setdefault(d[:4], []).append(D[d]["kq"])
    res = {"from": ds[0], "to": ds[-1], "plan": plan, "years": {}, "total": {}, "auc": round(float(roc_auc_score(y[ok] > 0, pup2[ok])), 4)}
    print("\n해마다 고른 값:", " ".join("%s:a%.2f g%s 밤%s" % (Y[2:], p["a"], p["g"] if p["g"] < 99 else "-", ("%.1f·%d" % (p["k"], p["v"])) if p["k"] < 99 else "-") for Y, p in plan.items()))
    print("\n%-6s %8s" % ("해", "코스닥") + "".join("%14s" % k.split("·")[0][:6] + k.split(" ")[2][:6] for k in R))
    for Y in sorted({d[:4] for d in ds if d[:4] in plan}):
        line = "%-6s %+7.1f%%" % (Y, comp(hold[Y]))
        for k, rows_ in R.items():
            rs = [r[1] for r in rows_ if r[0][:4] == Y]
            res["years"].setdefault(k, {})[Y] = {"ret": round(comp(rs), 2), "mdd": round(mdd(rs), 2), "buys": sum(1 for r in rows_ if r[0][:4] == Y and r[2])}
            line += "  %+7.1f%%(%3d일)" % (comp(rs), res["years"][k][Y]["buys"])
        print(line)
    for k, rows_ in R.items():
        rs = [r[1] for r in rows_]
        n = len(rs) / 245
        yv = [v["ret"] for v in res["years"][k].values()]
        res["total"][k] = {"ret": round(comp(rs), 1), "cagr": round(((1 + comp(rs) / 100) ** (1 / n) - 1) * 100, 2), "mdd": round(mdd(rs), 1),
                           "worst_year": min(yv), "best_year": max(yv), "neg_years": sum(v < 0 for v in yv), "years": len(yv)}
        print("%-40s %s ~ %s 합 %+.0f%% · 1년 %+.1f%% · 줄어든 폭 %.1f%% · 해마다 최소 %+.1f 최대 %+.1f · 마이너스인 해 %d/%d" % (
            k, rows_[0][0], rows_[-1][0], comp(rs), res["total"][k]["cagr"], mdd(rs), min(yv), max(yv), res["total"][k]["neg_years"], len(yv)))
    res["daily"] = {k: [[d, round(r, 4)] for d, r, _ in v] for k, v in R.items()}
    res["days"] = {d: {k: (round(v, 5) if isinstance(v, float) else v) for k, v in D[d].items()} for d in ds}
    # 대용과 실제 ETF 맞대기(겹치는 해)
    try:
        def etf(c):
            with open(os.path.join(ROOT, "collect", "data", "long", c + ".csv"), encoding="utf-8") as f:
                return {r["date"]: (float(r["o"]), float(r["c"])) for r in csv.DictReader(f)}
        for c, key, k_ in (("233740", "day2", 2), ("229200", "day1", 1)):
            E = etf(c)
            pairs = [((E[d][1] / E[d][0] - 1) * 100, (D[d][key] + FEE2 + SLIP_K * D[d]["v5"] / (2 / k_) + (0.05 if k_ == 2 else 0.02))) for d in ds if d in E and d >= "20160101"]
            a, b = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
            print("대용 맞대기 %s: %d일, 시가 → 종가 상관 %.3f, 평균 차 %+.3f%%p, 표준편차 차 %.2f%%p" % (c, len(a), np.corrcoef(a, b)[0, 1], (b - a).mean(), (b - a).std()))
            res.setdefault("proxy", {})[c] = {"n": len(a), "corr": round(float(np.corrcoef(a, b)[0, 1]), 4), "mean_diff": round(float((b - a).mean()), 4)}
        P0 = json.load(open(os.path.join(ROOT, "collect", "data", "pup_233740.json"), encoding="utf-8"))
        cm = [(P0[d]["pup2"], D[d]["p"]) for d in ds if d in P0 and P0[d].get("pup2") is not None]
        a, b = np.array([x[0] for x in cm]), np.array([x[1] for x in cm])
        agree = float(((a >= 0.58) == (b >= 0.58)).mean())
        print("판단 값 맞대기(ETF로 만든 pup2 대 지수 대용): %d일, 상관 %.3f, 0.58 판정 같음 %.1f%%" % (len(a), np.corrcoef(a, b)[0, 1], agree * 100))
        res["pup_compare"] = {"n": len(a), "corr": round(float(np.corrcoef(a, b)[0, 1]), 4), "agree58": round(agree * 100, 1)}
    except Exception as e:
        print("맞대기 건너뜀:", e)
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("→", OUT)


if __name__ == "__main__":
    main()
