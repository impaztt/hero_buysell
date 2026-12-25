#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · sizeflow — 일봉으로 재는 것(A 수급 칸 · C 다리별 크기 · E 남는 돈 · F1 · F2 밤 B · G1 · G3 · H). 주문 없음.

  python3 -m sim.t9.r2_sizeflow_run check | A | C | E | F | G | H | all        (탐색자: ~ 2025-06-30만 읽는다)
가설 · 값 · 선은 collect/data/team9/r2_sizeflow/registry.md(돌리기 전에 적음). 결과는 같은 폴더의 *.txt · *.csv.
"""
import csv
import os
import statistics as st
import sys
import time

from sim.t9 import r2_sizeflow_lib as L

A0, A1 = "20210101", "20190101"          # 본 기간의 처음 · 옛 기간 포함
TESTS = {}


def P(*a):
    print(*a)
    sys.stdout.flush()


def go_days(T, a=A0, b="99999999"):
    return [t for t in T if t["go"] and a <= t["d"] <= b]


def halves(rows, cut="20231231"):
    """rows [(d, base, cand)] → 앞 / 뒤 토막의 (기준 합, 후보 합)."""
    f = lambda R: (sum(r[1] for r in R), sum(r[2] for r in R))
    return f([r for r in rows if r[0] <= cut]), f([r for r in rows if r[0] > cut])


def by_year(rows):
    Y = {}
    for d, b, c in rows:
        e = Y.setdefault(d[:4], [0.0, 0.0, 0])
        e[0] += b; e[1] += c; e[2] += abs(c - b) > 1e-12
    return " · ".join("%s %+.1f→%+.1f(%d)" % (y[2:], e[0], e[1], e[2]) for y, e in sorted(Y.items()))


def show(name, rows, save=None):
    v = L.versus([r[1] for r in rows], [r[2] for r in rows])
    P(L.vline(name, v))
    P("      해마다 기준→후보(바뀐 날): " + by_year(rows))
    if save:
        L.write_csv(save, rows)
    return v


# ---------------------------------------------------------------- check
def check():
    T, _ = L.table()
    F = {r["d"]: r for r in csv.DictReader(open(os.path.join(L.DATA, "team9", "day", "features.csv"), encoding="utf-8"))}
    bad = {"go": 0, "ret": 0, "vw": 0, "fz": 0, "nb": 0, "night": 0}
    n = 0
    for t in T:
        f = F.get(t["d"])
        if not f:
            continue
        n += 1
        bad["go"] += int(f["go"]) != int(t["go"])
        bad["ret"] += abs(float(f["ret"]) - t["ret"]) > 1e-4
        bad["vw"] += abs(float(f["vw"]) - t["vw"]) > 1e-4
        if f["f_foreign"] and f["fut_foreign"] and t["fz"] is not None:
            bad["fz"] += abs((float(f["f_foreign"]) + float(f["fut_foreign"])) / 2 - t["fz"]) > 1e-3
        bad["nb"] += int(f["nb_today"]) != int(t["nb"])
        if f["night"] and t["night"] is not None:
            bad["night"] += abs(float(f["night"]) - t["night"]) > 1e-4
    P("첫 바퀴 day의 표(features.csv)와 맞대기: 같은 날 %d(%s ~ %s) · 다른 칸 %s" % (n, T[0]["d"], T[-1]["d"], bad))
    # 시험대로 낸 산 날(sim.t9.exit_lib.days = sim.exit_study.buy_days와 같음을 첫 바퀴가 확인)과 맞대기
    from sim.t9 import exit_lib as XL
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        mine = {t["d"]: t for t in L.table(code, frac, a=A0)[0] if t["go"]}
        ref = {u["d"]: u for u in XL.days(code, frac, a=A0, b=L.cap("99999999")) if u["go"]}
        diff = sum(1 for d in ref if d not in mine or abs(mine[d]["px"] - ref[d]["px"]) > 1e-6 or abs(mine[d]["w"] - ref[d]["w"]) > 1e-9 or abs(mine[d]["ret"] - XL.day_ret(ref[d])) > 1e-9)
        P("  %s 시험대 쪽 산 날 %d · 여기 %d · 한쪽에만 %d · 값이 다른 날 %d · 계좌 합 %+.2f" % (code, len(ref), len(mine), len(set(ref) ^ set(mine)), diff, sum(t["base"] for t in mine.values())))


# ---------------------------------------------------------------- A 수급 칸
def flow_rows(G, cut, mult):
    return [(t["d"], t["base"], t["base"] * (mult if (cut is not None and t["fz"] is not None and t["fz"] < cut) else 1.0)) for t in G]


def wf_cuts(T, years=("2021", "2022", "2023", "2024", "2025", "2026", "2027"), grid=(None, 0.0, -0.5, -1.0)):
    """해 Y의 경계: 2019 ~ Y−1의 산 날에서 'fz < c인 날을 쉬었을 때'의 계좌 합이 가장 큰 c. 같으면 앞의 것(안 씀 → 0.0 → −0.5 → −1.0)."""
    G = [t for t in T if t["go"]]
    last = G[-1]["y"] if G else "0"
    out, score = {}, {}
    for y in years:
        tr = [t for t in G if t["y"] < y]
        if len({t["y"] for t in tr}) < 2 or y > str(int(last) + 1):
            continue
        S = [(round(sum(t["base"] for t in tr if c is None or t["fz"] is None or t["fz"] >= c), 9), -i) for i, c in enumerate(grid)]
        out[y] = grid[-max(S)[1]]
        score[y] = [s for s, _ in S]
    return out, score


def wf_rows(G, cuts, mult):
    return [(t["d"], t["base"], t["base"] * (mult if (cuts.get(t["y"]) is not None and t["fz"] is not None and t["fz"] < cuts[t["y"]]) else 1.0)) for t in G]


def part_A():
    P("\n#### A. 전날 외국인 수급 칸 — 본 뒤의 가설(찾는 기간의 숫자는 근거가 아니다)")
    for name in ("KOSDAQ", "FUT"):
        p = os.path.join(L.DATA, "newinfo", "flow", name + ".csv")
        rows = open(p, encoding="utf-8").read().strip().split("\n")
        P("  [파일] %s 고친 때 %s · 마지막 줄 %s  (탐색자는 내용의 마지막 줄을 날짜만 본다)" % (name, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(p))), rows[-1].split(",")[0]))
    for code, frac, tag in (("233740", 1.0, "gen"), ("229200", 0.7, "pen")):
        T, (E, J, F, N) = L.table(code, frac)
        G, Gold = go_days(T), go_days(T, A1, "20201231")
        lag = [t for t in G if F.asof(t["d"]) != E.d[E.pos[t["d"]] - 1]]
        P("\n  [%s × %.1f] 산 날 본 기간 %d(%s ~ %s) · 옛 기간 %d · 수급 값이 바로 앞 거래일의 것이 아닌 산 날 %d · fz 없는 산 날 %d" % (
            code, frac, len(G), G[0]["d"], G[-1]["d"], len(Gold), len(lag), sum(t["fz"] is None for t in G)))
        for cut in (-1.0, -0.5, 0.0):
            lo, hi = [t["ret"] for t in G if t["fz"] is not None and t["fz"] < cut], [t["ret"] for t in G if t["fz"] is None or t["fz"] >= cut]
            d, tt = L.tdiff(lo, hi)
            lo2, hi2 = [t["ret"] for t in Gold if t["fz"] is not None and t["fz"] < cut], [t["ret"] for t in Gold if t["fz"] is None or t["fz"] >= cut]
            d2, t2 = L.tdiff(lo2, hi2)
            P("   칸 fz < %+.1f: 본 %d일 %+.2f%% 대 %d일 %+.2f%%(t %+.1f) · 옛 %d일 %+.2f%% 대 %d일 %+.2f%%(t %+.1f)" % (
                cut, len(lo), st.mean(lo) if lo else 0, len(hi), st.mean(hi) if hi else 0, tt, len(lo2), st.mean(lo2) if lo2 else 0, len(hi2), st.mean(hi2) if hi2 else 0, t2))
        P("   A1 고정(−0.5): 본 기간 2021 ~ 2025-06")
        for mult, nm in ((0.5, "half"), (0.0, "skip")):
            rows = flow_rows(G, -0.5, mult)
            v = show("A1 fz<−0.5 → × %.1f" % mult, rows, "flow_fixed_%s_%s" % (tag, nm))
            (h1b, h1c), (h2b, h2c) = halves(rows)
            n = sum(1 for t in G if t["fz"] is not None and t["fz"] < -0.5)
            pr = L.rand_ctl([r[1] for r in rows], n, mult, v["cand"]["sum"])
            P("      토막 21 ~ 23: %+.1f → %+.1f · 24 ~ 25.6: %+.1f → %+.1f | 아무 %d일이나 × %.1f 했을 때 이만큼 되는 비율 %.1f%%" % (h1b, h1c, h2b, h2c, n, mult, 100 * pr))
            ro = flow_rows(Gold, -0.5, mult)
            vo = L.versus([r[1] for r in ro], [r[2] for r in ro])
            P("      옛 기간 2019 ~ 2020: 합 %+.1f → %+.1f, 폭 %.1f → %.1f, 같은 표준편차 선과 %+.1f" % (vo["base"]["sum"], vo["cand"]["sum"], vo["base"]["mdd"], vo["cand"]["mdd"], vo["same_sd"]))
        P("   A1의 이웃(경계를 흔듦, × 0.5):")
        for cut in (-1.0, -0.75, -0.25, 0.0):
            show("fz<%+.2f → × 0.5" % cut, flow_rows(G, cut, 0.5))
        cuts, score = wf_cuts(T)
        P("   A2 해마다 앞의 해로 고른 경계: " + " · ".join("%s %s" % (y, "안 씀" if c is None else "%+.1f" % c) for y, c in cuts.items()))
        P("      (고를 때의 점수 = 앞의 해들에서 [안 씀, <0.0 쉼, <−0.5 쉼, <−1.0 쉼]의 계좌 합: " + " | ".join("%s %s" % (y, " ".join("%+.0f" % s for s in v)) for y, v in score.items()) + ")")
        for mult, nm in ((0.5, "half"), (0.0, "skip")):
            rows = wf_rows(G, cuts, mult)
            show("A2 해마다 고른 경계 → × %.1f" % mult, rows, "flow_wf_%s_%s" % (tag, nm))
            (h1b, h1c), (h2b, h2c) = halves(rows)
            P("      토막 21 ~ 23: %+.1f → %+.1f · 24 ~ 25.6: %+.1f → %+.1f" % (h1b, h1c, h2b, h2c))
    TESTS["A"] = 2 * (2 + 4 + 8)


# ---------------------------------------------------------------- H 수급을 재료로 · VIX 5일 변화
def auc(pos, neg):
    if not pos or not neg:
        return 0.5
    xs = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    r, i, n = 0.0, 0, len(xs)
    while i < n:
        j = i
        while j < n and xs[j][0] == xs[i][0]:
            j += 1
        rank = (i + j + 1) / 2
        r += rank * sum(1 for k in range(i, j) if xs[k][1])
        i = j
    return (r - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def part_H():
    T, _ = L.table()
    P("\n#### H2. 수급을 판단 재료로 — 모든 날(2019 ~ %s, %d일)에서 9시 1분 → 종가" % (T[-1]["d"], len(T)))
    for key, nm in (("fz", "현물 + 선물"), ("fs", "현물"), ("ff", "선물")):
        X = [t for t in T if t[key] is not None]
        P("   %-8s 그날 오른 날을 가르는 AUC: 모든 날 %.3f · 쉬는 날 %.3f · 산 날 %.3f | 해마다(모든 날) %s" % (
            nm, auc([t[key] for t in X if t["ret"] > 0], [t[key] for t in X if t["ret"] <= 0]),
            auc([t[key] for t in X if t["ret"] > 0 and not t["go"]], [t[key] for t in X if t["ret"] <= 0 and not t["go"]]),
            auc([t[key] for t in X if t["ret"] > 0 and t["go"]], [t[key] for t in X if t["ret"] <= 0 and t["go"]]),
            " ".join("%s %.2f" % (y[2:], auc([t[key] for t in X if t["ret"] > 0 and t["y"] == y], [t[key] for t in X if t["ret"] <= 0 and t["y"] == y])) for y in sorted({t["y"] for t in X}))))
    for lab, f in (("쉬는 날 전체", lambda t: not t["go"]), ("쉬는 날 pup2 < 0.45", lambda t: not t["go"] and t["pup2"] < 0.45), ("쉬는 날 pup2 0.45 ~ a", lambda t: not t["go"] and t["pup2"] >= 0.45), ("산 날", lambda t: t["go"])):
        X = [t for t in T if f(t) and t["fz"] is not None]
        lo, hi = [t["ret"] for t in X if t["fz"] < -0.5], [t["ret"] for t in X if t["fz"] >= -0.5]
        d, tt = L.tdiff(lo, hi)
        ys = sorted({t["y"] for t in X})
        sg = [L.tdiff([t["ret"] for t in X if t["y"] == y and t["fz"] < -0.5], [t["ret"] for t in X if t["y"] == y and t["fz"] >= -0.5])[0] for y in ys]
        P("   %-18s fz < −0.5 %4d일 %+.2f%% 대 그 밖 %4d일 %+.2f%% · 차이 %+.2f(t %+.1f) · 해마다 차이 %s (음수인 해 %d/%d)" % (
            lab, len(lo), st.mean(lo), len(hi), st.mean(hi), d, tt, " ".join("%+.1f" % x for x in sg), sum(x < 0 for x in sg), len(sg)))
    P("\n#### H1. VIX 5일 변화 — 산 날 가운데 VIX가 5거래일 전보다 안 내린 날은 × 0.5 (본 뒤의 가설)")
    for a, b, nm in ((A0, "99999999", "본 2021 ~ 25.6"), (A1, "20201231", "옛 2019 ~ 20")):
        G = go_days(T, a, b)
        rows = [(t["d"], t["base"], t["base"] * (0.5 if (t["vix"] is not None and t["vix5"] is not None and t["vix"] - t["vix5"] >= 0) else 1.0)) for t in G]
        show("H1 %s" % nm, rows, "vix5_%s" % ("main" if a == A0 else "old"))
    TESTS["H"] = 4 + 3 + 2


# ---------------------------------------------------------------- C 다리별 크기
def part_C():
    T, (E, J, F, N) = L.table()
    P("\n#### C. G만인 날(간격만 넘은 날)의 크기 — 해마다 앞의 해로")
    G = go_days(T)
    ms = {}
    for y in sorted({t["y"] for t in G}):
        q = J.q(y)
        if q["g"] >= 99:
            ms[y] = None
            continue
        prev = [t for t in T if t["y"] < y]
        g_ = [t["ret"] for t in prev if t["pup2"] < q["a"] and t["gz"] >= q["g"]]
        p_ = [t["ret"] for t in prev if t["pup2"] >= q["a"]]
        if len(g_) < 10:
            ms[y] = (0.5, len(g_), None, None)
            continue
        kg, kp = st.mean(g_) / st.variance(g_), st.mean(p_) / st.variance(p_)
        r = kg / kp if kp > 0 else 1.0
        ms[y] = (min((0.0, 0.5, 1.0), key=lambda m: abs(m - max(0.0, min(1.0, r)))), len(g_), st.mean(g_), r)
    P("   해마다 고른 배수: " + " · ".join("%s %s" % (y, "G 다리 없음" if v is None else "× %.1f(앞의 해 G만 %d일 평균 %s, 비 %s)" % (v[0], v[1], "%+.2f%%" % v[2] if v[2] is not None else "-", "%.2f" % v[3] if v[3] is not None else "-")) for y, v in ms.items()))
    leg = {l: [t["ret"] for t in G if t["leg"] == l] for l in ("P", "G", "PG")}
    P("   본 기간 다리별(넣은 돈 대비): " + " · ".join("%s %d일 %+.2f%%(t %+.1f)" % (l, len(v), st.mean(v) if v else 0, L.tstat(v)) for l, v in leg.items()))
    for nm, fn, save in (("해마다 고른 배수", lambda t: (ms[t["y"]][0] if ms.get(t["y"]) else 1.0), "gleg_wf"), ("고정 × 0.5", lambda t: 0.5, "gleg_half"), ("고정 × 0", lambda t: 0.0, "gleg_skip")):
        rows = [(t["d"], t["base"], t["base"] * (fn(t) if t["leg"] == "G" else 1.0)) for t in G]
        show("C " + nm, rows, save)
        (h1b, h1c), (h2b, h2c) = halves(rows)
        P("      토막 21 ~ 23: %+.1f → %+.1f · 24 ~ 25.6: %+.1f → %+.1f" % (h1b, h1c, h2b, h2c))
    TESTS["C"] = 3


# ---------------------------------------------------------------- E 남는 돈
def part_E():
    T, (E, J, F, N) = L.table()
    G = go_days(T)
    P("\n#### E. 남는 돈(1 − vw) — 본 뒤의 가설. 산 날 %d, vw < 1인 날 %d, 평균 남는 돈 %.3f" % (len(G), sum(t["vw"] < 1 - 1e-9 for t in G), st.mean(1 - t["vw"] for t in G)))
    up = L.cap("99999999")
    for X, nm in (("091160", "e1 남는 돈 → 091160"), ("122630", "e1b 남는 돈 → 122630")):
        Ex = L.Etf(X, up)
        rows = [(t["d"], t["base"], t["base"] + ((1 - t["vw"]) * Ex.ret(t["d"]) if (t["vw"] < 1 - 1e-9 and t["d"] in Ex.B and t["d"] in Ex.v5) else 0.0)) for t in G]
        show(nm, rows, "rest_%s" % X)
        (h1b, h1c), (h2b, h2c) = halves(rows)
        full = [(t["d"], t["base"], t["ret"]) for t in G]
        vf = L.versus([r[2] for r in full], [r[2] for r in rows])
        P("      토막 21 ~ 23: %+.1f → %+.1f · 24 ~ 25.6: %+.1f → %+.1f | '233740에 전부'(같은 돈)와: 합 차이 %+.2f(t %+.1f) · 같은 표준편차 선과 %+.2f · 같은 폭 선과 %+.2f | 산 날 상관 %.2f" % (
            h1b, h1c, h2b, h2c, vf["diff"], vf["t"], vf["same_sd"], vf["same_mdd"],
            st.correlation([t["ret"] for t in G if t["d"] in Ex.v5], [Ex.ret(t["d"]) for t in G if t["d"] in Ex.v5])))
    rows = [(t["d"], t["base"], t["ret"]) for t in G]
    show("e3 233740에 전부(맞춤 끔)", rows, "rest_full")
    for k in (1.25, 1.5, 2.0):
        show("   출렁임 맞춤 k %.2f" % k, [(t["d"], t["base"], E.vw(t["d"], k) * t["ret"]) for t in G])
    TESTS["E"] = 3


# ---------------------------------------------------------------- F 밤 B
def part_F():
    T, (E, J, F, N) = L.table()
    P("\n#### F1. 밤 B(코스닥 급락 × 앞날 VIX ≥ 20) — 233740, 종가 무렵 → 다음 날 시가 단일가, 비용 뒤. 2019 ~ %s" % T[-1]["d"])
    NB = [t for t in T if t["nb"] and t["night"] is not None]
    f = lambda X: "%3d밤 %+.3f%%(t %+.2f, 오른 밤 %d, 가장 나쁜 %+.2f)" % (len(X), st.mean(X) if X else 0, L.tstat(X), sum(x > 0 for x in X), min(X) if X else 0)
    P("   전체           " + f([t["night"] for t in NB]))
    P("   2021 ~         " + f([t["night"] for t in NB if t["y"] >= "2021"]))
    P("   2022년만       " + f([t["night"] for t in NB if t["y"] == "2022"]))
    P("   2022년을 빼면  " + f([t["night"] for t in NB if t["y"] != "2022"]) + " | 2021 ~ 에서 2022년을 빼면 " + f([t["night"] for t in NB if t["y"] >= "2021" and t["y"] != "2022"]))
    P("   해마다: " + " · ".join("%s %d밤 %+.2f%%" % (y, len(v), st.mean(v)) for y in sorted({t["y"] for t in NB}) for v in [[t["night"] for t in NB if t["y"] == y]]))
    for lo, hi in ((20, 25), (25, 30), (30, 999)):
        P("   앞날 VIX %d ~ %s  %s | 2022년을 빼면 %s" % (lo, hi if hi < 999 else "", f([t["night"] for t in NB if lo <= t["vix"] < hi]), f([t["night"] for t in NB if lo <= t["vix"] < hi and t["y"] != "2022"])))
    P("   낮에도 산 날의 밤 B " + f([t["night"] for t in NB if t["go"]]) + " · 쉰 날의 밤 B " + f([t["night"] for t in NB if not t["go"]]))
    P("   견줌: 밤 B가 아닌 모든 밤 " + f([t["night"] for t in T if not t["nb"] and t["night"] is not None]) + " · 급락만(VIX < 20) " + f([t["night"] for t in T if (N.kz(t["d"]) or 0) < -0.8 and not t["nb"] and t["night"] is not None]))
    P("   크기 표(낮 층 + 밤 B × nf × vw, 계좌 대비 날마다 값의 합. 2021 ~, 괄호는 2022년을 뺀 것): 사용자가 정할 값이라 표만 낸다")
    D = [t for t in T if t["y"] >= "2021"]
    for nf in (0.0, 0.25, 0.5, 0.75, 1.0):
        xs = [t["base"] + (nf * t["vw"] * t["night"] if t["nb"] and t["night"] is not None else 0.0) for t in D]
        x2 = [x for x, t in zip(xs, D) if t["y"] != "2022"]
        s, s2 = L.stat(xs), L.stat(x2)
        P("     nf %.2f  합 %+7.1f 폭 %6.2f 가장 나쁜 날 %+.2f 합÷폭 %5.1f  (합 %+7.1f 폭 %6.2f 가장 나쁜 날 %+.2f 합÷폭 %5.1f)" % (nf, s["sum"], s["mdd"], s["worst"], -s["sum"] / s["mdd"], s2["sum"], s2["mdd"], s2["worst"], -s2["sum"] / s2["mdd"]))
    P("\n#### F2. 밤 전용 판정 — 밤 B가 아닌 밤, 그날 아침 pup2 ≥ th")
    R = [t for t in T if not t["nb"] and t["night"] is not None]
    for th in (0.55, 0.58, 0.60, 0.62):
        X = [t for t in R if t["pup2"] >= th]
        ys = {y: st.mean([t["night"] for t in X if t["y"] == y]) for y in sorted({t["y"] for t in X})}
        rest = [t["night"] for t in R if t["pup2"] < th]
        P("   pup2 ≥ %.2f  %s | 나머지 %+.3f%% | 플러스인 해 %d/%d (%s)" % (th, f([t["night"] for t in X]), st.mean(rest), sum(v > 0 for v in ys.values()), len(ys), " ".join("%s %+.2f" % (y[2:], v) for y, v in ys.items())))
    TESTS["F12"] = 4


# ---------------------------------------------------------------- G1 · G3
def part_G():
    T, (E, J, F, N) = L.table()
    G = go_days(T)
    up = L.cap("99999999")
    P("\n#### G1. 칸 A(fz < −0.5)인 산 날에 233740 대신 X — 본 뒤의 가설. 칸 A %d일" % sum(1 for t in G if t["fz"] is not None and t["fz"] < -0.5))
    a1 = flow_rows(G, -0.5, 0.5)
    for X in ("122630", "091160", "229200", "069500"):
        Ex = L.Etf(X, up)
        rows = [(t["d"], t["base"], (Ex.vw(t["d"]) * Ex.ret(t["d"]) if (t["fz"] is not None and t["fz"] < -0.5 and t["d"] in Ex.v5) else t["base"])) for t in G]
        show("G1 칸 A → %s" % X, rows, "cellA_%s" % X)
        va = L.versus([r[2] for r in a1], [r[2] for r in rows])
        (h1b, h1c), (h2b, h2c) = halves([(r[0], q[2], r[2]) for r, q in zip(rows, a1)])
        P("      A1(같은 날 233740 절반)과: 합 차이 %+.2f(t %+.1f) · 폭 %.2f 대 %.2f · 토막 21 ~ 23 %+.1f → %+.1f · 24 ~ 25.6 %+.1f → %+.1f" % (va["diff"], va["t"], va["cand"]["mdd"], va["base"]["mdd"], h1b, h1c, h2b, h2c))
    P("\n#### G3. 같은 지수 2배 둘(233740 · 233160) 가운데 덜 비싸게 열린 쪽")
    Tw = L.Etf("233160", up)
    ok = [t for t in G if t["d"] in Tw.v5 and Tw.pos[t["d"]] > 0 and E.pos[t["d"]] > 0]
    gap = lambda X, d: (X.B[d][0] / X.B[X.d[X.pos[d] - 1]][3] - 1) * 100
    alw = [(t["d"], t["base"], Tw.vw(t["d"]) * Tw.ret(t["d"])) for t in ok]
    v0 = show("우연의 자: 늘 233160", alw)
    for m in (0.0, 0.1):
        rows = [(t["d"], t["base"], (Tw.vw(t["d"]) * Tw.ret(t["d"]) if gap(Tw, t["d"]) < gap(E, t["d"]) - m else t["base"])) for t in ok]
        show("G3 간격이 %.1f%%p 넘게 작으면 233160" % m, rows, "twin_m%02d" % (m * 10))
        (h1b, h1c), (h2b, h2c) = halves(rows)
        opp = [(t["d"], t["base"], (Tw.vw(t["d"]) * Tw.ret(t["d"]) if gap(Tw, t["d"]) > gap(E, t["d"]) + m else t["base"])) for t in ok]
        P("      토막 21 ~ 23: %+.1f → %+.1f · 24 ~ 25.6: %+.1f → %+.1f | 거꾸로(더 비싸게 열린 쪽) 차이 %+.2f | 두 간격의 차 표준편차 %.3f%%p" % (
            h1b, h1c, h2b, h2c, sum(r[2] - r[1] for r in opp), st.pstdev([gap(Tw, t["d"]) - gap(E, t["d"]) for t in ok])))
    TESTS["G13"] = 6


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    parts = {"check": check, "A": part_A, "C": part_C, "E": part_E, "F": part_F, "G": part_G, "H": part_H}
    for k, fn in parts.items():
        if which in (k, "all"):
            fn()
    P("\n시험 수: " + " · ".join("%s %d" % kv for kv in TESTS.items()) + " = %d" % sum(TESTS.values()))


if __name__ == "__main__":
    main()
