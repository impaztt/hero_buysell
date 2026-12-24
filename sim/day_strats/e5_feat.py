"""e5: 판단 재료 표 만들기(전략 파일이 아니다). 2025-06-30 뒤의 자료는 읽자마자 버린다.

  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_feat.py
  E5_LOCK=99999999 … 이면 잠근 기간까지(검증하는 사람만). 기본은 20250630.
  → collect/data/day_team/e5/feat_<LOCK>.json  {날짜: {재료: 값}}  (그날 판단에 쓰는 그날의 값은 시가뿐, 나머지는 전날까지)
     y_B · y_K: 233740 · 229200 시가 → 종가 %(맞힐 것, 배울 때만 씀), n_B · n_K: 9시 1분 비용 · 수수료를 뺀 값
"""
import bisect
import csv
import datetime
import json
import math
import os
import statistics as stt
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import pupcore as PC  # noqa: E402

LOCK = os.environ.get("E5_LOCK", "20250630")
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "day_team", "e5")


def tick(p):
    return 5 if p >= 2000 else 1


def load_etf(code):
    p = os.path.join(DATA, "etf", code + ".csv")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])) for r in csv.DictReader(f)
                if r["date"] <= LOCK and float(r["o"]) > 0 and float(r["c"]) > 0}


def main():
    raw = json.load(open(os.path.join(DATA, "dayraw.json"), encoding="utf-8"))
    S = {k: {d: tuple(v) for d, v in s.items() if d <= LOCK} for k, s in raw["S"].items()}
    FX = {d: v for d, v in raw["fx"].items() if d <= LOCK}
    FXK = sorted(FX)
    EXT = {k: ({d: v[:4] for d, v in S[k].items()}, sorted(S[k])) for k in ("nq", "sox", "spx", "vix", "kq", "ks")}
    PFB = PC.pre_features(S["B"])
    PFA = PC.pre_features(S["A"])
    pup = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    pupk = json.load(open(os.path.join(DATA, "pup_122630.json"), encoding="utf-8"))

    L = json.load(open(os.path.join(DATA, "etf", "list.json"), encoding="utf-8"))
    tab = {x["code"]: int(x["tab"]) for x in L}
    E = {c: load_etf(c) for c in tab}
    E = {c: v for c, v in E.items() if v}
    days = sorted(d for d in PFB if d in PFA)
    # 지수 · 종목 배열
    kq = S["kq"]
    kqd = sorted(kq)
    K229 = E.get("229200", {})
    B = S["B"]
    bd = sorted(B)
    bpos = {d: i for i, d in enumerate(bd)}

    def prev_days(dl, d, n):
        j = bisect.bisect_left(dl, d)
        return dl[max(0, j - n):j]

    # 전 종목 날짜별 (시가, 전날 종가) 간격, 전날 거래대금
    etf_days = {c: sorted(v) for c, v in E.items()}
    # 종목마다 거래대금(억 원) 누적합: 직전 20일 평균으로 '시가 단일가에 늘 체결되는 종목'만 고를 때 쓴다
    cumamt = {}
    for c, ed in etf_days.items():
        acc, run = [0.0], 0.0
        for x in ed:
            run += E[c][x][3] * E[c][x][4] / 1e8
            acc.append(run)
        cumamt[c] = acc
    out = {}
    for d in days:
        if d < "20170101":
            continue
        fb, fa = PFB[d], PFA[d]
        ext_f, nq, gaps = PC.more(EXT, FX, FXK, d)
        r43 = PC.row(fb, fa, d, ext_f, nq, gaps)
        f = {"f%02d" % k: float(v) for k, v in enumerate(r43)}
        f.update({k: float(fb[k]) for k in PC.NAMES})
        f["kq_gap"], f["ks_gap"] = gaps["kq"], gaps["ks"]
        f["nq_ret"], f["sox_ret"], f["spx_ret"] = ext_f[0], ext_f[3], ext_f[6]
        f["vix"], f["vix_chg"] = ext_f[9], ext_f[10]
        f["fx1"], f["fx5"] = ext_f[-2], ext_f[-1]
        # 국면: 코스닥 지수(전날까지)
        pk = prev_days(kqd, d, 260)
        cl = np.array([kq[x][3] for x in pk])
        if len(cl) >= 201:
            lr = np.diff(np.log(cl))
            f["kq_ma20"] = (cl[-1] / cl[-20:].mean() - 1) * 100
            f["kq_ma60"] = (cl[-1] / cl[-60:].mean() - 1) * 100
            f["kq_ma200"] = (cl[-1] / cl[-200:].mean() - 1) * 100
            f["kq_r20"] = math.log(cl[-1] / cl[-21]) * 100
            f["kq_r60"] = math.log(cl[-1] / cl[-61]) * 100
            f["kq_rv20"] = float(lr[-20:].std() * math.sqrt(245) * 100)
            f["kq_rv60"] = float(lr[-60:].std() * math.sqrt(245) * 100)
            f["kq_dd"] = (cl[-1] / cl[-250:].max() - 1) * 100
        # 미국 국면
        for n in ("nq", "sox"):
            s, keys = EXT[n]
            j = bisect.bisect_left(keys, d)
            c_ = np.array([s[x][3] for x in keys[max(0, j - 60):j]])
            if len(c_) >= 50:
                f[n + "_ma50"] = (c_[-1] / c_[-50:].mean() - 1) * 100
                f[n + "_r20"] = math.log(c_[-1] / c_[-21]) * 100
        s, keys = EXT["vix"]
        j = bisect.bisect_left(keys, d)
        v_ = np.array([s[x][3] for x in keys[max(0, j - 60):j]])
        if len(v_) >= 60:
            f["vix_rel60"] = v_[-1] / v_.mean() - 1
            f["vix_chg5"] = math.log(v_[-1] / v_[-6]) * 100
        j = bisect.bisect_left(FXK, d) - 1
        if j >= 20:
            f["fx20"] = math.log(FX[FXK[j]] / FX[FXK[j - 20]]) * 100
        # 233740 장중 · 밤의 최근 흐름(전날까지)
        i = bpos[d]
        if i >= 61:
            oc = [math.log(B[bd[k]][3] / B[bd[k]][0]) * 100 for k in range(i - 60, i)]
            on = [math.log(B[bd[k]][0] / B[bd[k - 1]][3]) * 100 for k in range(i - 60, i)]
            f["oc20"], f["oc60"] = float(np.mean(oc[-20:])), float(np.mean(oc))
            f["on20"], f["on60"] = float(np.mean(on[-20:])), float(np.mean(on))
            f["oc5"] = float(np.sum(oc[-5:]))
        # 전 종목 시가 간격(시장 전체의 아침 분위기) · 거래대금 변화
        gd, gf, g2 = [], [], []
        gL = {10: [], 50: [], 200: []}
        am1 = am20 = 0.0
        for c, R in E.items():
            if d not in R:
                continue
            ed = etf_days[c]
            j = bisect.bisect_left(ed, d)
            if j < 1:
                continue
            pc = R[ed[j - 1]][3]
            g = math.log(R[d][0] / pc) * 100
            if abs(g) > 15:
                continue
            t = tab[c]
            if t in (1, 2):
                gd.append(g)
                if t == 2:
                    g2.append(g)
                if j >= 20:
                    a20p = (cumamt[c][j] - cumamt[c][j - 20]) / 20      # 오늘 앞 20일(오늘 뺌)
                    for L in gL:
                        if a20p >= L:
                            gL[L].append(g)
            elif t == 4:
                gf.append(g)
            if t in (1, 2, 3) and j >= 21:
                a1 = R[ed[j - 1]][3] * R[ed[j - 1]][4]
                a20 = sum(R[ed[k]][3] * R[ed[k]][4] for k in range(j - 21, j - 1)) / 20
                am1 += a1
                am20 += a20
        if len(gd) >= 30:
            f["br_med"] = stt.median(gd)
            f["br_up"] = sum(1 for g in gd if g > 0.1) / len(gd)
            f["br_dn"] = sum(1 for g in gd if g < -0.1) / len(gd)
            f["br_sd"] = float(np.std(gd))
            f["br_th_med"] = stt.median(g2) if len(g2) >= 20 else f["br_med"]
            f["br_for"] = stt.median(gf) if len(gf) >= 10 else 0.0
            f["br_spread"] = f["gap"] - 2 * f["br_med"]
        for L, gg in gL.items():
            if len(gg) >= 15:
                f["brL%d_up" % L] = sum(1 for g in gg if g > 0.1) / len(gg)
                f["brL%d_dn" % L] = sum(1 for g in gg if g < -0.1) / len(gg)
                f["brL%d_med" % L] = stt.median(gg)
                f["brL%d_sd" % L] = float(np.std(gg))
                f["brL%d_spread" % L] = f["gap"] - 2 * f["brL%d_med" % L]
                f["brL%d_n" % L] = len(gg)
        if am20 > 0:
            f["turn1"] = am1 / am20
        # 금리(국고채10년 ETF 20일 등락: 오르면 금리 하락)
        for code, nm in (("148070", "kb10_r20"), ("305080", "ub10_r20")):
            R = E.get(code, {})
            ed = etf_days.get(code, [])
            j = bisect.bisect_left(ed, d)
            if j >= 21:
                f[nm] = math.log(R[ed[j - 1]][3] / R[ed[j - 21]][3]) * 100
        # 판단 값(그해 앞의 해로 배운 값)
        P = pup.get(d) or {}
        for k in ("pup2", "pup", "pup_gb", "pup_lr", "gap_diff"):
            if P.get(k) is not None:
                f[k] = P[k]
        Pk = pupk.get(d) or {}
        if Pk.get("pup2") is not None:
            f["pupk2"] = Pk["pup2"]
        # 맞힐 것(배울 때만)
        o, h, l, c, v = B[d]
        v5 = fb["vol5"]
        slip = 0.027 * v5 + 0.5 * tick(o) / o * 100
        f["y_B"] = (c / o - 1) * 100
        f["n_B"] = (c / (o * (1 + slip / 100)) - 1) * 100 - 0.03
        f["lo_B"] = (l / o - 1) * 100
        f["hi_B"] = (h / o - 1) * 100
        if d in K229:
            o2, h2, l2, c2, _ = K229[d]
            kd = etf_days["229200"]
            j = bisect.bisect_left(kd, d)
            rr = [(K229[kd[k]][1] - K229[kd[k]][2]) / K229[kd[k]][0] * 100 for k in range(max(0, j - 5), j)]
            v52 = sum(rr) / len(rr) if len(rr) >= 3 else 1.5
            f["n_K"] = (c2 / (o2 * (1 + (0.027 * v52 + 0.5 * tick(o2) / o2 * 100) / 100)) - 1) * 100 - 0.03
            f["y_K"] = (c2 / o2 - 1) * 100
        # 다른 종목 묶음(코스피 레버리지 · 반도체 · 코스피200 · 나스닥100)의 자기 간격과 맞힐 것
        for code in ("122630", "091160", "069500", "133690"):
            R = E.get(code, {})
            ed = etf_days.get(code, [])
            j = bisect.bisect_left(ed, d)
            if d not in R or j < 6:
                continue
            o2, h2, l2, c2, _ = R[d]
            rr = [(R[ed[k]][1] - R[ed[k]][2]) / R[ed[k]][0] * 100 for k in range(j - 5, j)]
            v52 = sum(rr) / len(rr)
            g2 = math.log(o2 / R[ed[j - 1]][3]) * 100
            f["gap_" + code] = g2
            f["gapz_" + code] = g2 / v52 if v52 > 0 else 0.0
            f["n_" + code] = (c2 / (o2 * (1 + (0.027 * v52 + 0.5 * tick(o2) / o2 * 100) / 100)) - 1) * 100 - 0.03
        out[d] ={k: (round(float(x), 5) if x == x else None) for k, x in f.items()}
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, "feat_%s.json" % LOCK), "w"), ensure_ascii=False)
    ks = sorted(out)
    print(len(out), ks[0], ks[-1], len(out[ks[-1]]), "재료")


if __name__ == "__main__":
    main()
