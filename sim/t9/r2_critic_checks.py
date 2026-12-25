"""팀 9 둘째 바퀴 · critic: 첫 바퀴의 주장 열두 가지를 원자료에서 다시 계산한다. 주문 없음 · 읽기만.

  python3 -m sim.t9.r2_critic_checks            → 화면 + collect/data/team9/r2_critic/checks.json
  python3 -m sim.t9.r2_critic_checks 1 6 9      → 그 주장만

찾는 기간만 읽는다(r2_critic_lib의 LOCK_D · LOCK_H · LOCK_M). 첫 바퀴의 스크립트 · 시험대를 부르지 않는다.
"""
import bisect
import csv
import json
import math
import os
import statistics as st
import sys

from sim.t9 import r2_critic_lib as C

RES = {}
mean, tstat, ms, ret = C.mean, C.tstat, C.ms, C.ret


def hour_days(code, frac=1.0, align=True, a="20231221"):
    """[(g, 봉들)] — 산 날의 1시간봉(여섯 봉이 다 있는 날만). align이면 그날 일봉 시가 ÷ 첫 봉 시가를 곱한다."""
    E = C.Etf(code, C.LOCK_H)
    G = C.buy_days(E, frac, a, C.LOCK_H)
    H = C.hour_bars(code, C.LOCK_H)
    out, miss = [], 0
    for g in G:
        B = H.get(g["d"])
        if not B or len(B) < 6 or B[0][0] != "0900":
            miss += 1
            continue
        k = g["o"] / B[0][1] if align else 1.0
        out.append((g, C.scale(B, k), g["o"] / B[0][1]))
    return out, miss, len(G)


def min_days(code, frac=1.0, align=True):
    """[(g, 정규장 봉들(첫 봉 ~ 15:19), 종가 단일가 봉 또는 None, 일봉 ÷ 첫 봉)] — 산 날의 1분봉."""
    E = C.Etf(code, C.LOCK_M)
    G = C.buy_days(E, frac, "20251201", C.LOCK_M)
    M = C.min_bars(code, C.LOCK_M)
    out = []
    for g in G:
        B = M.get(g["d"])
        if not B or len(B) < 300:
            continue
        late = any(b[0] == "1630" for b in B)
        reg = [b for b in B if b[0] < ("1620" if late else "1520")]
        k0 = g["o"] / reg[0][1]
        out.append((g, C.scale(reg, k0 if align else 1.0), k0))
    return out, len(G)


# ---------------------------------------------------------------- 1
def c1():
    H, miss, n = hour_days("233740")
    seg = [[] for _ in range(6)]
    for g, B, _ in H:
        p = [g["px"]] + [B[i][4] for i in range(5)] + [g["c"]]
        for i in range(6):
            seg[i].append((p[i + 1] / p[i] - 1) * 100)
    m = [mean(s) for s in seg]
    tot = sum(m)
    whole = [(g["c"] / g["px"] - 1) * 100 for g, _, _ in H]
    out = {"n": len(H), "miss": miss, "buy_days": n, "from": H[0][0]["d"], "to": H[-1][0]["d"], "seg_mean": m, "seg_t": [tstat(s) for s in seg],
           "share10": 100 * m[0] / tot, "share11": 100 * (m[0] + m[1]) / tot, "whole_mean": mean(whole)}
    print("[1] 233740 산 날 %d일(%s ~ %s, 산 날 %d 가운데 1시간봉 없는 날 %d): 9:01→10시 %+.3f%%(t %+.1f) · 10→11 %+.3f · 11→12 %+.3f · 12→13 %+.3f · 13→14 %+.3f · 14→종가 %+.3f | 하루 %+.3f%% | 10시까지 %.0f%% · 11시까지 %.0f%%" % (
        len(H), out["from"], out["to"], n, miss, m[0], out["seg_t"][0], m[1], m[2], m[3], m[4], m[5], out["whole_mean"], out["share10"], out["share11"]))
    for y in ("2024", "2025"):
        s = [x for (g, _, _), x in zip(H, seg[0]) if g["d"][:4] == y]
        w = [x for (g, _, _), x in zip(H, whole) if g["d"][:4] == y]
        print("     %s: %d일 9:01→10시 %+.3f · 하루 %+.3f (몫 %.0f%%)" % (y, len(s), mean(s), mean(w), 100 * mean(s) / mean(w) if mean(w) else 0))
        out["y" + y] = [len(s), mean(s), mean(w)]
    RES["1"] = out


# ---------------------------------------------------------------- 2
def c2():
    out = {}
    for code in ("233740", "229200", "122630"):
        for al in (True, False):
            H, miss, n = hour_days(code, 1.0, al)
            for k in (0.2, 0.1):
                A, B_ = [], []
                for g, B, f in H:
                    lo, c10 = B[0][3], B[0][4]
                    r = (g["c"] / (c10 + g["tk"]) - 1) * 100
                    (B_ if lo < g["o"] * (1 - k * g["v5"] / 100) - 1e-9 else A).append((g["d"], r))
                key = "%s_%s_k%.1f" % (code, "맞춤" if al else "안맞춤", k)
                out[key] = {"press_n": len(B_), "press_mean": mean([x[1] for x in B_]), "press_t": tstat([x[1] for x in B_]), "press_up": sum(x[1] > 0 for x in B_),
                            "no_n": len(A), "no_mean": mean([x[1] for x in A]), "no_t": tstat([x[1] for x in A]),
                            "press_y": {y: [sum(1 for x in B_ if x[0][:4] == y), mean([x[1] for x in B_ if x[0][:4] == y])] for y in ("2024", "2025")}}
                e = out[key]
                print("[2] %s %s k %.1f: 눌린 %s(오른 날 %d · 2024 %d일 %+.2f · 2025 %d일 %+.2f) | 안 눌린 %s" % (
                    code, "맞춤 " if al else "안 맞춤", k, ms([x[1] for x in B_]), e["press_up"], e["press_y"]["2024"][0], e["press_y"]["2024"][1],
                    e["press_y"]["2025"][0], e["press_y"]["2025"][1], ms([x[1] for x in A])))
            if al:
                fs = [abs(f - 1) * 100 for _, _, f in H]
                out[code + "_어긋남"] = {"days": len(H), "off_days": sum(x > 0.05 for x in fs), "max": max(fs)}
                print("     %s: 1시간봉 첫 시가와 일봉 시가가 0.05%% 넘게 어긋난 날 %d/%d, 가장 큰 %.2f%%" % (code, sum(x > 0.05 for x in fs), len(H), max(fs)))
    RES["2"] = out


# ---------------------------------------------------------------- 3
def c3():
    out = {}
    for code in ("233740", "229200", "122630"):
        H, miss, n = hour_days(code)
        row = {}
        for leg in ("P", "G", "PG"):
            xs = [(g["c"] / B[0][4] - 1) * 100 for g, B, _ in H if g["leg"] == leg]
            at10 = [(B[0][4] / g["px"] - 1) * 100 for g, B, _ in H if g["leg"] == leg]
            cl = [(g["c"] / g["px"] - 1) * 100 for g, B, _ in H if g["leg"] == leg]
            yr = {y: [sum(1 for g, B, _ in H if g["leg"] == leg and g["d"][:4] == y), mean([(g["c"] / B[0][4] - 1) * 100 for g, B, _ in H if g["leg"] == leg and g["d"][:4] == y])] for y in ("2024", "2025")}
            row[leg] = {"n": len(xs), "mean": mean(xs), "t": tstat(xs), "at10": mean(at10), "close": mean(cl), "y": yr}
        out[code] = row
        print("[3] %s 10시→종가: " % code + " · ".join("%s %s (10시 %+.2f → 종가 %+.2f · 2024 %d일 %+.2f · 2025 %d일 %+.2f)" % (
            k, "%d일 %+.2f%%(t %+.1f)" % (v["n"], v["mean"], v["t"]), v["at10"], v["close"], v["y"]["2024"][0], v["y"]["2024"][1], v["y"]["2025"][0], v["y"]["2025"][1]) for k, v in row.items()))
    RES["3"] = out


# ---------------------------------------------------------------- 4
def c4():
    out = {}
    for code in ("233740", "233160", "229200", "122630"):
        M, n = min_days(code)
        row = {}
        for nm, legs in (("P", ("P",)), ("G", ("G",)), ("PG", ("PG",)), ("G+PG", ("G", "PG")), ("all", ("P", "G", "PG"))):
            xs = [(B[0][4] / g["o"] - 1) * 100 for g, B, _ in M if g["leg"] in legs]
            md = [C.SLIP_K * g["v5"] + C.half(g["o"]) for g, B, _ in M if g["leg"] in legs]
            row[nm] = {"n": len(xs), "mean": mean(xs), "t": tstat(xs), "model": mean(md)}
        out[code] = row
        print("[4] %s 시가→9시 1분(첫 1분봉 종가), 산 날 %d일(1분봉 있는 날 %d): " % (code, n, len(M)) + " · ".join(
            "%s %d일 %+.3f%%(t %+.1f, 모델 %+.3f)" % (k, v["n"], v["mean"], v["t"], v["model"]) for k, v in row.items()))
    RES["4"] = out


# ---------------------------------------------------------------- 5
def c5():
    E = C.Etf("233740", C.LOCK_D)
    G = C.buy_days(E, 1.0, "20210101", C.LOCK_D)
    out = {"n": len(G), "base": sum(g["w"] * g["base"] for g in G), "k": {}}
    for k in (0.1, 0.2, 0.3, 0.5, 0.75, 1.0):
        df, miss = [], []
        for g in G:
            L = math.floor(g["o"] * (1 - k * g["v5"] / 100) / g["tk"] + 1e-9) * g["tk"]
            if g["l"] <= L - g["tk"]:
                df.append(g["w"] * (ret(L, g["c"]) - g["base"]))
            else:
                df.append(-g["w"] * g["base"])
                miss.append(g["base"])
        yr = {y: sum(x for g, x in zip(G, df) if g["d"][:4] == y) for y in ("2021", "2022", "2023", "2024", "2025")}
        out["k"]["%.2f" % k] = {"diff": sum(df), "t": tstat(df), "miss_n": len(miss), "miss_base_mean": mean(miss), "years": yr}
        print("[5] 233740 일봉 %d일(기준 합 %+.2f): 지정가 시가×(1−%.2f폭), 안 오면 포기 → 차이 %+.2f%%p (t %+.1f) · 못 산 날 %d일(그날 기준 평균 %+.2f%%) · 해마다 %s" % (
            len(G), out["base"], k, sum(df), tstat(df), len(miss), mean(miss), " ".join("%s %+.1f" % (y, v) for y, v in yr.items())))
    RES["5"] = out


# ---------------------------------------------------------------- 6
def flow(name, lock):
    R = {}
    with open(os.path.join(C.DATA, "newinfo", "flow", name + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] <= lock:
                try:
                    R[r["date"]] = float(r["foreign"])
                except ValueError:
                    pass
    ks = sorted(R)
    return ks, [R[k] for k in ks]


def zprev(F, d, n=60, shift=0):
    """d보다 앞선 마지막 값 ÷ 그 값을 넣은 앞 n개의 표준편차. shift=−1이면 일부러 그날 값까지 넣는다(미래를 보면 얼마나 달라지나)."""
    ks, vs = F
    j = bisect.bisect_left(ks, d) - 1 - shift
    if j < n or j >= len(ks):
        return None
    w = vs[j - n + 1:j + 1]
    sd = st.pstdev(w)
    return (vs[j] / sd if sd else None), ks[j]


def c6():
    E = C.Etf("233740", C.LOCK_D)
    # 2019 ~ 2020의 넣는 돈 · vol5는 etf 일봉(2019-11 ~)으로 모자라므로 long/233740.csv로 따로 낸다
    EL = C.Etf.__new__(C.Etf)
    EL.code, EL.lock = "233740", C.LOCK_D
    R = C.read_daily("233740", C.LOCK_D, "long")
    EL.d = [r[0] for r in R]
    EL.B = {r[0]: r[1:] for r in R}
    EL.pos = {d: i for i, d in enumerate(EL.d)}
    rng, val, EL.v5, EL.amt, EL._ref = [], [], {}, {}, {}
    for (d, o, h, l, c, v) in R:
        if len(rng) >= 3:
            EL.v5[d] = mean(rng[-5:])
        if len(val) >= 5:
            EL.amt[d] = mean(val[-20:])
        rng.append((h - l) / o * 100)
        val.append(c * v / 1e8)
    FK, FU = flow("KOSDAQ", C.LOCK_D), flow("FUT", C.LOCK_D)
    out = {}
    # 두 일봉(etf · long)이 2021 ~ 에서 같은 값인지
    dif = [abs(E.B[d][0] / EL.B[d][0] - 1) + abs(E.B[d][3] / EL.B[d][3] - 1) for d in E.d if d in EL.B and d >= "20210101"]
    out["etf_vs_long_max"] = max(dif) if dif else None
    for nm, EE, a, b, old in (("2021-01 ~ 2025-06", E, "20210101", C.LOCK_D, False), ("2019 ~ 2020", EL, "20190101", "20201231", True)):
        G = C.buy_days(EE, 1.0, a, b, old_ok=old)
        for shift, tag in ((0, "전날 값"), (-1, "(일부러) 그날 값")):
            lo, hi, used = [], [], []
            for g in G:
                zk, zu = zprev(FK, g["d"], shift=shift), zprev(FU, g["d"], shift=shift)
                if not zk or not zu or zk[0] is None or zu[0] is None:
                    continue
                fz = (zk[0] + zu[0]) / 2
                used.append((g["d"], zk[1], zu[1]))
                (lo if fz < -0.5 else hi).append(g)
            x, y = [g["base"] for g in lo], [g["base"] for g in hi]
            se = math.sqrt(st.variance(x) / len(x) + st.variance(y) / len(y)) if len(x) > 2 and len(y) > 2 else 0
            key = nm + " · " + tag
            out[key] = {"n": len(G), "lo_n": len(x), "lo_mean": mean(x), "lo_win": 100 * sum(v > 0 for v in x) / max(1, len(x)), "hi_n": len(y), "hi_mean": mean(y),
                        "hi_win": 100 * sum(v > 0 for v in y) / max(1, len(y)), "t_diff": (mean(x) - mean(y)) / se if se else 0,
                        "lo_acct": sum(g["w"] * g["base"] for g in lo), "hi_acct": sum(g["w"] * g["base"] for g in hi),
                        "max_key_is_before": all(k1 < d and k2 < d for d, k1, k2 in used) if shift == 0 else None}
            e = out[key]
            print("[6] %s · %s: 산 날 %d일 · fz < −0.5 %d일 %+.2f%%(이김 %.0f%%) 대 그 밖 %d일 %+.2f%%(이김 %.0f%%) · 차이 t %+.1f%s" % (
                nm, tag, len(G), e["lo_n"], e["lo_mean"], e["lo_win"], e["hi_n"], e["hi_mean"], e["hi_win"], e["t_diff"],
                " · 쓴 수급 날이 모두 그날 앞: %s" % e["max_key_is_before"] if shift == 0 else ""))
            if shift == 0:
                yr = {}
                for g in lo + hi:
                    yr.setdefault(g["d"][:4], [[], []])[0 if g in lo else 1].append(g["base"])
                e["years"] = {y: [len(v[0]), mean(v[0]), len(v[1]), mean(v[1])] for y, v in sorted(yr.items())}
                print("     해마다(fz 낮음 / 그 밖): " + " · ".join("%s %d일 %+.2f / %d일 %+.2f" % (y, v[0], v[1], v[2], v[3]) for y, v in e["years"].items()))
                for cut in (-1.0, -0.75, -0.25, 0.0):
                    xa = [g["base"] for g in G for z in [fzof(FK, FU, g["d"])] if z is not None and z < cut]
                    xb = [g["base"] for g in G for z in [fzof(FK, FU, g["d"])] if z is not None and z >= cut]
                    e["cut%+.2f" % cut] = [len(xa), mean(xa), len(xb), mean(xb)]
                print("     경계를 옮기면: " + " · ".join("%s: %d일 %+.2f / %d일 %+.2f" % (k[3:], v[0], v[1], v[2], v[3]) for k, v in e.items() if k.startswith("cut")))
    # 수급 파일의 날짜가 한 칸 밀려 있지 않은지: 코스닥 외국인 순매수와 같은 날 · 다음 날 코스닥 지수 등락의 상관
    K = {r[0]: r for r in C.read_daily("KOSDAQ", C.LOCK_D, "long")}
    kd = sorted(d for d in K if d >= "20160101")
    chg = {kd[i]: (K[kd[i]][4] / K[kd[i - 1]][4] - 1) * 100 for i in range(1, len(kd))}
    ks, vs = FK
    fv = dict(zip(ks, vs))
    same = [(fv[d], chg[d]) for d in kd[1:] if d in fv]
    nxt = [(fv[kd[i]], chg[kd[i + 1]]) for i in range(1, len(kd) - 1) if kd[i] in fv]
    prv = [(fv[kd[i]], chg[kd[i - 1]]) for i in range(2, len(kd)) if kd[i] in fv]
    out["corr_same"], out["corr_next"], out["corr_prev"] = corr(same), corr(nxt), corr(prv)
    print("     수급 날짜 확인(코스닥 외국인 순매수 대 코스닥 지수 등락, 2016 ~ 2025-06): 같은 날 상관 %+.2f · 다음 날 %+.2f · 앞 날 %+.2f" % (out["corr_same"], out["corr_next"], out["corr_prev"]))
    fu_first = next((k for k, v in zip(*FU) if v != 0), None)
    out["fut_first_nonzero"] = fu_first
    print("     FUT.csv의 첫 0 아닌 날: %s" % fu_first)
    RES["6"] = out


def fzof(FK, FU, d):
    a, b = zprev(FK, d), zprev(FU, d)
    if not a or not b or a[0] is None or b[0] is None:
        return None
    return (a[0] + b[0]) / 2


def corr(P):
    x, y = [p[0] for p in P], [p[1] for p in P]
    mx, my = mean(x), mean(y)
    sx, sy = math.sqrt(sum((v - mx) ** 2 for v in x)), math.sqrt(sum((v - my) ** 2 for v in y))
    return sum((a - mx) * (b - my) for a, b in P) / (sx * sy) if sx and sy else 0.0


# ---------------------------------------------------------------- 7
def c7():
    out = {}
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        H, miss, n = hour_days(code, frac)
        for T, idx in (("10시", 0), ("11시", 1), ("12시", 2)):
            rows, same = [], []
            for g, B, _ in H:
                e = max(0.0, frac - g["w"])
                x = e * ret(g["px"], B[idx][4] - g["tk"]) if e > 1e-9 else 0.0
                rows.append((g["d"], g["w"] * g["base"], g["w"] * g["base"] + x))
                same.append(x - e * g["base"] * 0.0)
            df = [r[2] - r[1] for r in rows]
            top = sorted(df, reverse=True)[:10]
            # 같은 돈 기준선: 같은 날의 평균 넣은 돈만큼 처음부터 고르게 더 넣은 것(base × 넣은 돈 비)
            inv_c = sum((frac if frac - g["w"] > 1e-9 else g["w"]) for g, _, _ in H)
            inv_b = sum(g["w"] for g, _, _ in H)
            sm = [r[2] - r[1] * inv_c / inv_b for r in rows]
            key = "%s_%s" % (code, T)
            out[key] = {"n": len(rows), "trim_days": sum(1 for g, _, _ in H if frac - g["w"] > 1e-9), "base": sum(r[1] for r in rows), "diff": sum(df), "t": tstat(df),
                        "ex10": sum(df) - sum(top), "worst_base": min(r[1] for r in rows), "worst_cand": min(r[2] for r in rows),
                        "y": {y: sum(x for (g, _, _), x in zip(H, df) if g["d"][:4] == y) for y in ("2024", "2025")}, "same_money_diff": sum(sm), "same_money_t": tstat(sm)}
            e = out[key]
            print("[7] %s S9 %s에 깎을 몫만 팔기: %d일(깎인 날 %d) 기준 %+.2f → 차이 %+.2f%%p (t %+.1f) · 좋은 10일 빼면 %+.2f · 2024 %+.2f / 2025 %+.2f · 가장 나쁜 날 %+.2f → %+.2f · 같은 돈 기준선과 %+.2f(t %+.1f)" % (
                code, T, e["n"], e["trim_days"], e["base"], e["diff"], e["t"], e["ex10"], e["y"]["2024"], e["y"]["2025"], e["worst_base"], e["worst_cand"], e["same_money_diff"], e["same_money_t"]))
            if T == "11시":
                C.write_csv("s9_T11_%s" % code, rows)
        tr = [(g, B) for g, B, _ in H if frac - g["w"] > 1e-9]
        am, pm = [(B[1][4] / g["px"] - 1) * 100 for g, B in tr], [(g["c"] / B[1][4] - 1) * 100 for g, B in tr]
        out[code + "_trim_am_pm"] = [len(tr), mean(am), mean(pm)]
        print("     %s 깎인 %d일: 9:01→11시 %+.2f%% · 11시→종가 %+.2f%%" % (code, len(tr), mean(am), mean(pm)))
    RES["7"] = out


# ---------------------------------------------------------------- 8
def c8():
    E = C.Etf("233740", C.LOCK_D)
    ds = [d for d in E.d if "20210101" <= d <= C.LOCK_D and C.judge(d)]
    go = [bool(C.judge(d)[0]) for d in ds]
    nx = [go[i + 1] for i in range(len(ds) - 1) if go[i]]
    yr = {}
    for i in range(len(ds) - 1):
        if go[i]:
            yr.setdefault(ds[i][:4], []).append(go[i + 1])
    out = {"days": len(ds), "base_rate": 100 * mean([1.0 * g for g in go]), "after_go_n": len(nx), "after_go": 100 * mean([1.0 * g for g in nx]),
           "years": {y: 100 * mean([1.0 * g for g in v]) for y, v in yr.items()}}
    # 넘겨서 본전이 되려면 필요한 확률: 넘기면 아끼는 것(내일도 사면 9시 1분 비용 + 수수료 한 번씩) 대 잃는 것(내일 쉬면 9시 1분에 파는 비용)
    print("[8] 2021-01 ~ 2025-06 %d일: 기저율 %.1f%% · 오늘 산 날(%d일) 뒤 내일도 산다 %.1f%% · 해마다 %s" % (
        out["days"], out["base_rate"], out["after_go_n"], out["after_go"], " ".join("%s %.0f%%" % (y, v) for y, v in sorted(out["years"].items()))))
    RES["8"] = out


# ---------------------------------------------------------------- 9
def night_b_table(lock):
    K = C.read_daily("KOSDAQ", lock, "long")
    kd = [r[0] for r in K]
    with open(os.path.join(C.DATA, "long", "VIX.csv"), encoding="utf-8") as f:
        V = sorted((r["date"], float(r["c"])) for r in csv.DictReader(f) if r["date"] <= lock and r["c"])
    vk, vv = [x[0] for x in V], [x[1] for x in V]
    out = {}
    for i in range(6, len(K)):
        rng = [(K[i - j][2] - K[i - j][3]) / K[i - j][1] * 100 for j in range(1, 6) if K[i - j][1]]
        if len(rng) < 3 or mean(rng) <= 0:
            continue
        z = (K[i][4] / K[i - 1][4] - 1) * 100 / mean(rng)
        j = bisect.bisect_left(vk, kd[i]) - 1
        out[kd[i]] = z < -0.8 and j >= 0 and vv[j] >= 20.0
    return out


def c9():
    out = {}
    NB = night_b_table(C.LOCK_D)
    for code in ("233740", "229200"):
        E = C.Etf(code, C.LOCK_D)
        G = C.buy_days(E, 1.0, "20210101", C.LOCK_D)
        N = []
        for g in G:
            i = E.pos[g["d"]]
            if i + 1 >= len(E.d):
                continue
            N.append((g, (E.B[E.d[i + 1]][0] / g["c"] - 1) * 100, NB.get(g["d"], False)))
        loss = [x for x in N if x[0]["base"] < 0]
        row = {"all": [len(N), mean([x[1] for x in N]), tstat([x[1] for x in N])]}
        for nm, S in (("손실 마감 전체", loss), ("손실 마감 · 밤 B 아님", [x for x in loss if not x[2]]), ("손실 마감 · 밤 B", [x for x in loss if x[2]]),
                      ("산 날 · 밤 B(이익 · 손실 모두)", [x for x in N if x[2]]), ("산 날 · 밤 B 아님", [x for x in N if not x[2]]),
                      ("이익 마감", [x for x in N if x[0]["base"] >= 0])):
            xs = [x[1] for x in S]
            row[nm] = [len(xs), mean(xs), tstat(xs), sum(v > 0 for v in xs)]
        out[code] = row
        print("[9] %s 산 날의 밤(종가 → 다음 날 시가, 2021-01 ~ 2025-06, %d밤 %+.3f%%): " % (code, len(N), row["all"][1]) + " · ".join(
            "%s %d밤 %+.3f%%(t %+.2f, 오른 밤 %d)" % (k, v[0], v[1], v[2], v[3]) for k, v in row.items() if k != "all"))
    RES["9"] = out


# ---------------------------------------------------------------- 10
def c10():
    out = {}
    for code in ("233740", "233160", "229200"):
        E = C.Etf(code, C.LOCK_M)
        M = C.min_bars(code, C.LOCK_M)
        G = {g["d"]: g for g in C.buy_days(E, 1.0, "20251201", C.LOCK_M)}
        rows = []
        for d in sorted(M):
            B = M[d]
            reg = [b for b in B if b[0] <= "1519"]
            auc = [b for b in B if b[0] == "1530"]
            if len(reg) < 300 or not auc or any(b[0] == "1630" for b in B) or d not in E.pos or E.pos[d] == 0:
                continue
            k = E.B[d][0] / reg[0][1]                      # 일봉(고친 값)에 맞춤 — 전날 종가와 견주려고
            pc = E.B[E.d[E.pos[d] - 1]][3]
            v5 = E.v5.get(d)
            c1518 = next((b[4] for b in reg if b[0] == "1518"), None)
            c1519 = reg[-1][4] if reg[-1][0] == "1519" else None
            if not v5 or c1518 is None or c1519 is None:
                continue
            z = (c1518 * k / pc - 1) * 100 / v5
            rows.append((d, (auc[0][4] / c1519 - 1) * 100, z, d in G, abs(auc[0][4] * k / E.B[d][3] - 1) * 100))
        al = [r[1] for r in rows]
        dn = [r[1] for r in rows if r[2] <= -0.25]
        up = [r[1] for r in rows if r[2] >= 0.25]
        mid = [r[1] for r in rows if -0.25 < r[2] < 0.25]
        go = [r[1] for r in rows if r[3]]
        h = len(rows) // 2
        # 미리 팔기(가장 단순한 꼴): 15:19 봉 종가 − 한 칸에 전부 판 것 대 종가 단일가
        early = []
        for d in sorted(M):
            B = M[d]
            reg = [b for b in B if b[0] <= "1519"]
            auc = [b for b in B if b[0] == "1530"]
            if len(reg) < 300 or not auc or any(b[0] == "1630" for b in B) or reg[-1][0] != "1519":
                continue
            early.append(((reg[-1][4] - C.tick(reg[-1][4])) / auc[0][4] - 1) * 100)
        out[code] = {"n": len(rows), "all": [mean(al), tstat(al)], "down": [len(dn), mean(dn), tstat(dn)], "mid": [len(mid), mean(mid), tstat(mid)], "up": [len(up), mean(up), tstat(up)],
                     "go": [len(go), mean(go), tstat(go)], "half": [mean(al[:h]), mean(al[h:])], "early_mkt_1519": [mean(early), tstat(early)],
                     "auc_vs_daily_close_max": max(r[4] for r in rows)}
        e = out[code]
        print("[10] %s 15:19 봉 종가 → 종가 단일가(1분봉 %d일, 2025-12 ~ 2026-06): 모든 날 %+.3f%%(t %+.2f, 앞 절반 %+.3f · 뒤 %+.3f) · 내린 날(15:18 값이 전날 종가보다 −0.25폭 아래) %d일 %+.3f%%(t %+.1f) · 가운데 %d일 %+.3f · 오른 날 %d일 %+.3f%%(t %+.1f) · 산 날 %d일 %+.3f | 15:19에 한 칸 아래로 다 팔면 종가 단일가보다 %+.3f%%/일(t %+.1f) | 단일가 봉 ÷ 일봉 종가 가장 큰 차 %.3f%%" % (
            code, e["n"], e["all"][0], e["all"][1], e["half"][0], e["half"][1], e["down"][0], e["down"][1], e["down"][2], e["mid"][0], e["mid"][1], e["up"][0], e["up"][1], e["up"][2],
            e["go"][0], e["go"][1], e["early_mkt_1519"][0], e["early_mkt_1519"][1], e["auc_vs_daily_close_max"]))
        # 지정가로 나눠 팔기(첫 바퀴 X6의 정의 그대로 내 코드로): S부터 15:19까지 매 분 남은 것을 고르게, 직전 분 종가 + k칸, 고가 ≥ 지정가 + 한 칸이면 체결
        for S in ("1500", "1510", "1515"):
            for kk in (1, 2):
                xs = []
                for d in sorted(M):
                    B = M[d]
                    reg = [b for b in B if b[0] <= "1519"]
                    auc = [b for b in B if b[0] == "1530"]
                    if len(reg) < 300 or not auc or any(b[0] == "1630" for b in B):
                        continue
                    idx = [j for j, b in enumerate(reg) if S <= b[0] <= "1519"]
                    left, got = 1.0, 0.0
                    for n_, j in enumerate(idx):
                        tk = C.tick(reg[j - 1][4])
                        lim = reg[j - 1][4] + kk * tk
                        q = left / (len(idx) - n_)
                        if reg[j][2] >= lim + tk:
                            got += q * (lim / auc[0][4] - 1) * 100
                            left -= q
                    xs.append(got)
                e.setdefault("split", {})["%s_k%d" % (S, kk)] = [mean(xs), tstat(xs)]
        print("     %s 지정가로 나눠 팔기 대 종가 단일가(하루 %%): " % code + " · ".join("%s %+.3f(t %+.1f)" % (k, v[0], v[1]) for k, v in e["split"].items()))
    RES["10"] = out


# ---------------------------------------------------------------- 11
def c11():
    out = {}
    for code in ("229200", "232080"):
        M, n = min_days(code, 0.7)
        base = sum(g["w"] * g["base"] for g, _, _ in M)
        row = {"n": len(M), "base": base, "t": {}}
        for T in ("0901", "0902", "0905", "0910", "0920", "0930", "0940", "0950", "1000", "1100"):
            # T분에 끝난 봉 = 시작 시각이 T − 1분인 봉
            hh, mm = int(T[:2]), int(T[2:])
            st_ = "%02d%02d" % divmod(hh * 60 + mm - 1, 60)
            rows = []
            for g, B, _ in M:
                c = next((b[4] for b in B if b[0] == st_), None)
                if c is None:
                    continue
                rows.append((g["d"], g["w"] * g["base"], g["w"] * ret(c + g["tk"], g["c"])))
            df = [r[2] - r[1] for r in rows]
            row["t"][T] = {"n": len(rows), "sum": sum(r[2] for r in rows), "share": 100 * sum(r[2] for r in rows) / sum(r[1] for r in rows), "diff": sum(df), "tt": tstat(df)}
        out[code + "_min"] = row
        print("[11] %s 70%% 1분봉 산 날 %d일 기준(모델 값) 합 %+.2f: " % (code, len(M), base) + " · ".join("%s:%s %+.2f(%.0f%%, t %+.1f)" % (T[:2], T[2:], v["sum"], v["share"], v["tt"]) for T, v in row["t"].items()))
        for al in (True, False):
            H, miss, n = hour_days(code, 0.7, al)
            b = sum(g["w"] * g["base"] for g, _, _ in H)
            r = {}
            for T, idx in (("1000", 0), ("1100", 1), ("1200", 2), ("1300", 3), ("1400", 4)):
                xs = [g["w"] * ret(B[idx][4] + g["tk"], g["c"]) for g, B, _ in H]
                df = [x - g["w"] * g["base"] for x, (g, _, _) in zip(xs, H)]
                r[T] = {"sum": sum(xs), "share": 100 * sum(xs) / b, "tt": tstat(df)}
            out[code + "_hour_" + ("맞춤" if al else "안맞춤")] = {"n": len(H), "base": b, "t": r}
            print("     %s 70%% 1시간봉 %s %d일 기준 합 %+.2f: " % (code, "맞춤 " if al else "안 맞춤", len(H), b) + " · ".join("%s시 %+.2f(%.0f%%, t %+.1f)" % (T[:2], v["sum"], v["share"], v["tt"]) for T, v in r.items()))
    RES["11"] = out


# ---------------------------------------------------------------- 12
def c12():
    codes = ("233740", "229200", "091160", "122630", "305720", "233160")
    ES = {c: C.Etf(c, C.LOCK_D) for c in codes}
    G = {c: {g["d"]: g for g in C.buy_days(ES[c], 1.0, "20220101", C.LOCK_D)} for c in codes}
    main4 = ("233740", "229200", "091160", "122630")
    ok = sorted(d for d in G["233740"] if all(d in G[c] for c in main4))
    out = {"days": len(ok), "from": ok[0], "to": ok[-1], "codes": {}}
    for c in codes:
        ds = [d for d in ok if d in G[c]]
        x = [G[c][d]["base"] for d in ds]
        out["codes"][c] = {"n": len(x), "mean": mean(x), "sd": st.stdev(x), "ratio": mean(x) / st.stdev(x), "win": 100 * sum(v > 0 for v in x) / len(x)}
    print("[12] 사는 날 %d일(%s ~ %s), 넣은 돈 100%% 기준 9시 1분 → 종가: " % (len(ok), ok[0], ok[-1]) + " · ".join(
        "%s 평균 %+.3f ÷ 표준편차 %.3f = %.3f" % (c, v["mean"], v["sd"], v["ratio"]) for c, v in out["codes"].items()))
    # 비의 차이가 우연인가: 날을 다시 뽑아(1만 번) 233740의 비 − 다른 종목의 비
    import random
    rnd = random.Random(0)
    X = {c: [G[c][d]["base"] for d in ok] for c in main4}
    n = len(ok)
    cnt = {c: 0 for c in main4[1:]}
    for _ in range(4000):
        idx = [rnd.randrange(n) for _ in range(n)]
        r = {}
        for c in main4:
            v = [X[c][i] for i in idx]
            r[c] = mean(v) / st.stdev(v)
        for c in main4[1:]:
            cnt[c] += r["233740"] > r[c]
    out["p_233740_higher"] = {c: cnt[c] / 4000 for c in cnt}
    print("     날을 다시 뽑아도 233740의 비가 더 높은 비율: " + " · ".join("%s보다 %.0f%%" % (c, 100 * v) for c, v in out["p_233740_higher"].items()))
    RES["12"] = out


ALL = {"1": c1, "2": c2, "3": c3, "4": c4, "5": c5, "6": c6, "7": c7, "8": c8, "9": c9, "10": c10, "11": c11, "12": c12}


def main():
    want = sys.argv[1:] or list(ALL)
    for k in want:
        ALL[k]()
        print()
    os.makedirs(C.OUT, exist_ok=True)
    p = os.path.join(C.OUT, "checks.json")
    old = {}
    if os.path.exists(p) and sys.argv[1:]:
        old = json.load(open(p, encoding="utf-8"))
    old.update(RES)
    json.dump(old, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
