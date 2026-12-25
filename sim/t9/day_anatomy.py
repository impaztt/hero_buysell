"""팀 9 · day — 실패 해부(H1 ~ H4) · 놓친 날(H7). features.csv(sim.t9.day_feat)를 읽어 칸마다 날 수 · 평균 · 이김 · t를 낸다.

  python3 -m sim.t9.day_anatomy            # 산 날 안에서 한 변수씩(2021 ~ 2025-06 = 본 기간, 2019 ~ 2020 = 옛 기간)
  python3 -m sim.t9.day_anatomy --miss     # 쉬는 날 가운데 크게 오른 날

값은 '산 값 대비 %'(9시 1분쯤 사서 종가 단일가, 비용 뺌). 칸 대 나머지의 t는 웰치.
"""
import csv
import json
import math
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "collect", "data", "team9", "day")
MAIN, OLD = ("2021", "2025"), ("2019", "2020")
NTEST = [0]


def load():
    R = []
    with open(os.path.join(OUT, "features.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = {}
            for k, v in r.items():
                if k in ("d", "y", "leg"):
                    t[k] = v
                else:
                    t[k] = float(v) if v != "" else None
            R.append(t)
    return R


def tstat(x):
    if len(x) < 3:
        return 0.0
    sd = st.stdev(x)
    return st.mean(x) / sd * math.sqrt(len(x)) if sd else 0.0


def welch(a, b):
    if len(a) < 3 or len(b) < 3:
        return 0.0
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    return (st.mean(a) - st.mean(b)) / math.sqrt(va + vb) if va + vb > 0 else 0.0


def auc(pos, neg):
    """pos의 값이 neg보다 클 확률."""
    if not pos or not neg:
        return float("nan")
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    rk, i = {}, 0
    s = 0.0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        r = (i + j + 1) / 2
        s += r * sum(1 for k in range(i, j) if allv[k][1] == 1)
        i = j
    return (s - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def cell(S, rest, key="ret"):
    x = [t[key] for t in S if t[key] is not None]
    y = [t[key] for t in rest if t[key] is not None]
    if not x:
        return None
    ys = {}
    for t in S:
        if t[key] is not None:
            ys.setdefault(t["y"], []).append(t[key])
    pos = sum(1 for v in ys.values() if len(v) >= 5 and st.mean(v) > 0)
    tot = sum(1 for v in ys.values() if len(v) >= 5)
    return {"n": len(x), "mean": st.mean(x), "win": sum(v > 0 for v in x) / len(x) * 100, "t0": tstat(x), "tr": welch(x, y), "sum": sum(x),
            "yrs": "%d/%d" % (pos, tot), "worst": min(x)}


def tert(S, var):
    v = sorted(t[var] for t in S if t[var] is not None)
    if len(v) < 9:
        return None
    return v[len(v) // 3], v[2 * len(v) // 3]


def bins_of(S, var, cuts):
    """cuts: 오름차순 경계. → [(이름, 부분집합)]"""
    out = []
    edges = [-1e18] + list(cuts) + [1e18]
    for lo, hi in zip(edges, edges[1:]):
        nm = ("< %.3g" % hi) if lo < -1e17 else ("≥ %.3g" % lo) if hi > 1e17 else ("%.3g ~ %.3g" % (lo, hi))
        out.append((nm, [t for t in S if t[var] is not None and lo <= t[var] < hi]))
    return out


def show(title, S, groups, extra=None, store=None, key="ret"):
    """groups: [(이름, 부분집합)] — S 안의 칸. extra: {'229200': 키, '옛': 부분집합 함수}"""
    print("\n## %s  (산 날 %d, 평균 %+.2f%%, 이김 %.0f%%)" % (title, len(S), st.mean(t[key] for t in S), 100 * sum(t[key] > 0 for t in S) / len(S)))
    print("  %-16s %4s %7s %5s %6s %6s %5s %7s | %7s %6s" % ("칸", "날", "평균", "이김", "t(0)", "t(나머지)", "해", "최악", "229200", "t(나머지)"))
    for nm, G in groups:
        ids = {id(t) for t in G}
        rest = [t for t in S if id(t) not in ids]
        c = cell(G, rest, key)
        if not c:
            continue
        NTEST[0] += 1
        q = cell(G, rest, "ret_q")
        print("  %-16s %4d %+7.2f %4.0f%% %+6.1f %+6.1f %5s %+7.2f | %+7.2f %+6.1f" % (nm, c["n"], c["mean"], c["win"], c["t0"], c["tr"], c["yrs"], c["worst"], q["mean"] if q else 0, q["tr"] if q else 0))
        if store is not None:
            store.append({"title": title, "bin": nm, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in c.items()}, "q_mean": round(q["mean"], 3) if q else None, "q_tr": round(q["tr"], 2) if q else None})


def one_var(R, var, cuts=None, store=None, label=None):
    """본 기간의 삼분위(또는 주어진 경계)로 칸을 나누고, 같은 경계를 옛 기간에도 건다."""
    M = [t for t in R if t["go"] and MAIN[0] <= t["y"] <= MAIN[1]]
    O = [t for t in R if t["go"] and OLD[0] <= t["y"] <= OLD[1]]
    cu = cuts if cuts is not None else tert(M, var)
    if cu is None:
        return
    lose = [t[var] for t in M if t[var] is not None and t["ret"] <= 0]
    win = [t[var] for t in M if t[var] is not None and t["ret"] > 0]
    a = auc(win, lose)
    show("%s — 본 기간 2021 ~ 2025-06 (이긴 날이 더 클 확률 AUC %.2f, 이긴 날 가운데 값 %.2f · 진 날 %.2f)" % (label or var, a, st.median(win), st.median(lose)), M, bins_of(M, var, cu), store=store)
    if O:
        show("%s — 옛 기간 2019 ~ 2020 (같은 경계)" % (label or var), O, bins_of(O, var, cu))
    return a


def main():
    R = load()
    store = []
    M = [t for t in R if t["go"] and MAIN[0] <= t["y"] <= MAIN[1]]
    O = [t for t in R if t["go"] and OLD[0] <= t["y"] <= OLD[1]]
    if "--miss" in sys.argv:
        return miss(R)
    print("# 산 날 해부 — 233740, 9시 1분쯤 → 종가 단일가, 비용 뺌(산 값 대비 %)")
    print("본 기간 산 날 %d(진 날 %d), 옛 기간 산 날 %d(진 날 %d)" % (len(M), sum(t["ret"] <= 0 for t in M), len(O), sum(t["ret"] <= 0 for t in O)))
    # H1 다리
    show("H1 다리 — 본 기간", M, [(g, [t for t in M if t["leg"] == g]) for g in ("P", "G", "PG")], store=store)
    G = [t for t in M if t["leg"] == "G"]
    show("H1 G 다리 안의 pup2", M, [("G pup2<0.45", [t for t in G if t["pup2"] < 0.45]), ("G 0.45~0.52", [t for t in G if 0.45 <= t["pup2"] < 0.52]), ("G 0.52~a", [t for t in G if t["pup2"] >= 0.52])], store=store)
    Pn = [t for t in M if t["leg"] in ("P", "PG")]
    show("H1 P 다리 안의 pup2", M, [("a~0.60", [t for t in Pn if t["pup2"] < 0.60]), ("0.60~0.63", [t for t in Pn if 0.60 <= t["pup2"] < 0.63]), ("0.63~0.67", [t for t in Pn if 0.63 <= t["pup2"] < 0.67]), ("≥0.67", [t for t in Pn if t["pup2"] >= 0.67])], store=store)
    aucs = {}
    aucs["gz"] = one_var(R, "gz", (0.0, 0.3, 0.6, 1.0), store, "H1 간격 ÷ vol5")
    aucs["pup2"] = one_var(R, "pup2", None, store, "H1 pup2 삼분위")
    for v, lab in (("gap_diff", "H1 간격 차이(코스닥 − 코스피 레버리지)"), ("vratio", "H1 vol5 ÷ 평소 폭"), ("pup_gb", "H1 pup_gb"), ("pup_lr", "H1 pup_lr")):
        aucs[v] = one_var(R, v, None, store, lab)
    # H2
    for v, lab in (("r1", "H2 직전 1일 ÷ vol5"), ("r3", "H2 직전 3일 ÷ vol5"), ("r5", "H2 직전 5일 ÷ vol5"), ("r10", "H2 직전 10일 ÷ vol5"), ("hi20", "H2 20일 고점과의 거리 ÷ vol5"),
                   ("clv1", "H2 전날 종가의 자리"), ("oc1", "H2 전날 낮 ÷ vol5"), ("kq_ma20", "H2 코스닥 지수 20일 평균 대비"), ("kq_ma60", "H2 코스닥 지수 60일 평균 대비")):
        aucs[v] = one_var(R, v, None, store, lab)
    one_var(R, "r3", (-1.0, 1.0), store, "H2 직전 3일 ÷ vol5 (등록한 경계 ±1)")
    show("H2 요일 — 본 기간", M, [("월화수목금"[k], [t for t in M if t["wd"] == k]) for k in range(5)], store=store)
    show("H2 요일 — 옛 기간", O, [("월화수목금"[k], [t for t in O if t["wd"] == k]) for k in range(5)])
    show("H2 연달아 산 날의 차례 — 본 기간", M, [("첫날", [t for t in M if t["seq"] == 0]), ("둘째", [t for t in M if t["seq"] == 1]), ("셋째 뒤", [t for t in M if t["seq"] >= 2])], store=store)
    show("H2 연달아 산 날의 차례 — 옛 기간", O, [("첫날", [t for t in O if t["seq"] == 0]), ("둘째", [t for t in O if t["seq"] == 1]), ("셋째 뒤", [t for t in O if t["seq"] >= 2])])
    L = [t for t in M if t["last_go_ret"] is not None]
    show("H2 앞의 산 날 결과 — 본 기간", L, [("앞이 이익", [t for t in L if t["last_go_ret"] > 0]), ("앞이 손실", [t for t in L if t["last_go_ret"] <= 0])], store=store)
    L2 = [t for t in O if t["last_go_ret"] is not None]
    show("H2 앞의 산 날 결과 — 옛 기간", L2, [("앞이 이익", [t for t in L2 if t["last_go_ret"] > 0]), ("앞이 손실", [t for t in L2 if t["last_go_ret"] <= 0])])
    # H3
    for v, lab in (("ndx1", "H3 간밤 나스닥100"), ("spx1", "H3 간밤 S&P500"), ("sox1", "H3 간밤 반도체"), ("ndx5", "H3 나스닥100 5일"), ("vix_chg", "H3 VIX 하루 변화"), ("vix_chg5", "H3 VIX 5일 변화"),
                   ("krw1", "H3 원 · 달러 전날 변화"), ("krw5", "H3 원 · 달러 5일 변화"), ("mis", "H3 어긋남(간격 − 미국이 준 몫) ÷ vol5")):
        aucs[v] = one_var(R, v, None, store, lab)
    aucs["vix"] = one_var(R, "vix", (15.0, 20.0, 25.0), store, "H3 VIX 수준")
    # H4
    for v, lab in (("f_foreign", "H4 코스닥 외국인(전날, z)"), ("f_inst", "H4 코스닥 기관"), ("f_person", "H4 코스닥 개인"), ("fut_foreign", "H4 선물 외국인"), ("prog_nonarb", "H4 프로그램 비차익"),
                   ("etf_person", "H4 233740 개인 순매수 ÷ 거래량(전날)"), ("etf_inst", "H4 233740 기관"), ("etf_foreign", "H4 233740 외국인"), ("etf_person5", "H4 233740 개인 5일")):
        aucs[v] = one_var(R, v, None, store, lab)
    print("\n## 변수마다 '이긴 날이 더 클 확률'(본 기간 산 날, 0.5 = 못 가름)")
    for k, v in sorted(aucs.items(), key=lambda kv: -abs((kv[1] or 0.5) - 0.5)):
        print("  %-12s %.3f" % (k, v if v is not None else float("nan")))
    print("\n칸 수(시험 수): %d" % NTEST[0])
    with open(os.path.join(OUT, "anatomy.json"), "w", encoding="utf-8") as f:
        json.dump({"cells": store, "auc": aucs, "ntest": NTEST[0]}, f, ensure_ascii=False, indent=1)


def miss(R):
    """H7 쉬는 날 가운데 크게 오른 날."""
    for per, name in ((MAIN, "본 기간 2021 ~ 2025-06"), (OLD, "옛 기간 2019 ~ 2020")):
        S = [t for t in R if not t["go"] and per[0] <= t["y"] <= per[1]]
        big = [t for t in S if t["ret"] > 3.0 and t["ret"] > t["v5"]]
        bad = [t for t in S if t["ret"] < -3.0 and t["ret"] < -t["v5"]]
        print("\n# %s — 쉬는 날 %d, 평균 %+.3f%%, 크게 오른 날(+3%% · vol5 넘게) %d, 크게 내린 날 %d" % (name, len(S), st.mean(t["ret"] for t in S), len(big), len(bad)))
        print("  %-12s %8s %8s %8s %6s %6s" % ("변수", "오른 날", "내린 날", "쉬는 날", "AUC오", "AUC내"))
        for v in ("pup2", "gz", "gap", "vratio", "v5", "r1", "r3", "r5", "hi20", "clv1", "ndx1", "sox1", "vix", "vix_chg", "krw1", "mis", "f_foreign", "f_person", "etf_person", "kq_ma20", "nb_prev"):
            rest = [t[v] for t in S if t[v] is not None]
            b = [t[v] for t in big if t[v] is not None]
            w = [t[v] for t in bad if t[v] is not None]
            oth_b = [t[v] for t in S if t[v] is not None and t not in big]
            oth_w = [t[v] for t in S if t[v] is not None and t not in bad]
            print("  %-12s %+8.2f %+8.2f %+8.2f %6.2f %6.2f" % (v, st.median(b), st.median(w), st.median(rest), auc(b, oth_b), auc(w, oth_w)))
    # 조건을 쉬는 날 전체에 건다(등록: 급락 뒤 · VIX 높음 · 크게 내려 시작)
    print("\n# 조건을 쉬는 날 전체에 걸었을 때(산 값 대비 %, 비용 뺌)")
    conds = [("r3 ≤ −1.5", lambda t: t["r3"] <= -1.5), ("r3 ≤ −1.0", lambda t: t["r3"] <= -1.0), ("r5 ≤ −1.5", lambda t: t["r5"] <= -1.5),
             ("VIX ≥ 25", lambda t: t["vix"] >= 25), ("VIX ≥ 20", lambda t: t["vix"] >= 20), ("gz ≤ −0.5", lambda t: t["gz"] <= -0.5), ("gz ≤ −1.0", lambda t: t["gz"] <= -1.0),
             ("r3 ≤ −1 · VIX ≥ 20", lambda t: t["r3"] <= -1.0 and t["vix"] >= 20), ("r3 ≤ −1 · gz ≤ −0.5", lambda t: t["r3"] <= -1.0 and t["gz"] <= -0.5),
             ("vratio ≥ 1.5", lambda t: t["vratio"] is not None and t["vratio"] >= 1.5), ("vratio ≥ 1.5 · r3 ≤ −1", lambda t: t["vratio"] is not None and t["vratio"] >= 1.5 and t["r3"] <= -1.0),
             ("nb_prev(밤 B 다음 아침)", lambda t: t["nb_prev"] == 1), ("hi20 ≤ −3", lambda t: t["hi20"] <= -3.0),
             ("pup2 0.52 ~ a", lambda t: 0.52 <= t["pup2"] < t["a"]), ("pup2 < 0.40", lambda t: t["pup2"] < 0.40), ("pup2 0.40 ~ 0.45", lambda t: 0.40 <= t["pup2"] < 0.45),
             ("pup2 0.45 ~ 0.52", lambda t: 0.45 <= t["pup2"] < 0.52), ("gz 0.3 ~ g", lambda t: 0.3 <= t["gz"] < t["g"])]
    for per, name in ((MAIN, "본"), (OLD, "옛")):
        S = [t for t in R if not t["go"] and per[0] <= t["y"] <= per[1]]
        print(" [%s 기간] 쉬는 날 %d 평균 %+.3f" % (name, len(S), st.mean(t["ret"] for t in S)))
        for nm, f in conds:
            G = [t for t in S if f(t)]
            if len(G) < 3:
                print("  %-26s %4d" % (nm, len(G)))
                continue
            NTEST[0] += 1
            x = [t["ret"] for t in G]
            ids = {id(t) for t in G}
            c = cell(G, [t for t in S if id(t) not in ids])
            print("  %-26s %4d 평균 %+6.2f 이김 %3.0f%% t(0) %+5.1f t(나머지) %+5.1f 해 %s 최악 %+6.2f 큰날 %d/%d" % (nm, len(G), c["mean"], c["win"], c["t0"], c["tr"], c["yrs"], c["worst"],
                  sum(1 for t in G if t["ret"] > 3.0 and t["ret"] > t["v5"]), sum(1 for t in G if t["ret"] < -3.0 and t["ret"] < -t["v5"])))
    print("\n칸 수(시험 수): %d" % NTEST[0])


if __name__ == "__main__":
    main()
