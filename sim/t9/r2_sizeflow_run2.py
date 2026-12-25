#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · sizeflow — 장중 봉 · 기준 고르기로 재는 것. 주문 없음.

  python3 -m sim.t9.r2_sizeflow_run2 B     출렁임 맞춤을 T시 뒤에만(S9): 1시간봉, 산 날 ~ 2025-12-31
  python3 -m sim.t9.r2_sizeflow_run2 D     판정 기준 a · g를 다리별 비용으로 다시 고르기(sim/rethink.py의 고르기를 따로 짬, ~ 2025-06-30)
  python3 -m sim.t9.r2_sizeflow_run2 F3    쉬는 날 장중 급락 뒤의 밤(1분봉 2025-12 ~ 2026-06-30)
  python3 -m sim.t9.r2_sizeflow_run2 G2    G만인 날에 가장 크게 올라 시작한 업종 · 테마 ETF(일봉 ~ 2025-06-30)
  python3 -m sim.t9.r2_sizeflow_run2 G3    쌍둥이(233740 · 233160) 가운데 덜 비싸게 열린 쪽을 실제 9시 1분 값으로(1분봉 ~ 2026-06-30)
가설 · 값 · 선은 collect/data/team9/r2_sizeflow/registry.md.
"""
import json
import os
import statistics as st
import sys

from sim.t9 import r2_sizeflow_lib as L
from sim.t9.r2_sizeflow_run import P, show, halves

FEE = L.FEE / 100.0


def ret(px, sell, x=1.0):
    return (sell * (1 - x * FEE)) / (px * (1 + x * FEE)) * 100 - 100


# ---------------------------------------------------------------- B
def s9_table(code, frac, upto_kind="hour", a="20231201", b="99999999"):
    """산 날마다 {d, w, e(깎아 둔 몫), r0(종가까지 %), raw, rT{T: 9시 1분 → T시 − 한 칸 %}}. 장중 봉은 그날 일봉 시가에 맞춘다."""
    from sim import exit_study as X
    T, (E, J, F, N) = L.table(code, frac, a=a, b=b, kind=upto_kind)
    G = [t for t in T if t["go"]]
    H = X.align(X.hour_paths(code), [{"d": t["d"], "o": t["o"]} for t in G])
    out = []
    for t in G:
        bars = H.get(t["d"])
        if not bars:
            continue
        tk = L.tick(t["o"])
        rT = {b[0]: ret(t["px"], b[4] - tk) for b in bars if b[0] in ("1000", "1100", "1200", "1300")}
        rT2 = {b[0]: ret(E.px(t["d"], x=2.0), b[4] - 2 * tk, 2.0) for b in bars if b[0] in ("1000", "1100", "1200", "1300")}
        out.append({"d": t["d"], "w": t["w"], "e": max(0.0, frac - t["w"]), "r0": t["ret"], "r0x2": E.ret(t["d"], x=2.0), "raw": t["raw"], "frac": frac, "rT": rT, "rT2": rT2, "leg": t["leg"]})
    return out


def s9_rows(S, Tm, x2=False):
    rows = []
    for s in S:
        r0 = s["r0x2"] if x2 else s["r0"]
        base = s["w"] * r0
        rt = (s["rT2"] if x2 else s["rT"]).get(Tm)
        rows.append((s["d"], base, base + (s["e"] * rt if (s["e"] > 1e-9 and rt is not None) else 0.0)))
    return rows


def loosen(S, k):
    return [min(s["frac"], k * s["frac"] * s["raw"]) * s["r0"] if s["raw"] is not None else s["frac"] * s["r0"] for s in S]


def match_k(S, target, f):
    """f(loosen(S, k)) = target이 되는 k(1 ~ 50, 이분법). f는 k에 따라 커지는 값(표준편차 · |폭|)."""
    lo, hi = 1.0, 50.0
    if f(loosen(S, hi)) <= target:
        return hi
    for _ in range(60):
        mid = (lo + hi) / 2
        if f(loosen(S, mid)) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def part_B():
    P("\n#### B. 출렁임 맞춤을 T시 뒤에만(S9) — 본 뒤의 가설. 1시간봉, 산 날 2023-12-21 ~ %s" % L.cap("99999999", "hour"))
    tests = 0
    for code, frac in (("233740", 1.0), ("229200", 0.7), ("122630", 1.0), ("233160", 1.0), ("091160", 1.0)):
        S = s9_table(code, frac)
        if not S:
            P("  %s 1시간봉 없음" % code)
            continue
        trim = [s for s in S if s["e"] > 1e-9]
        P("\n  [%s × %.1f] 산 날 %d(%s ~ %s) · 깎인 날 %d · 평균 깎아 둔 몫 %.3f" % (code, frac, len(S), S[0]["d"], S[-1]["d"], len(trim), st.mean(s["e"] for s in S)))
        for Tm in ("1000", "1100", "1200"):
            rows = s9_rows(S, Tm)
            cand = [r[2] for r in rows]
            v = show("S9 T %s시" % Tm[:2], rows, ("s9_T%s_%s" % (Tm[:2], code)) if code in ("233740", "229200") else None)
            leg = [s["rT"][Tm] for s in trim if Tm in s["rT"]]
            ks = match_k(S, L.sd(cand), L.sd)
            km = match_k(S, -L.mdd(cand), lambda xs: -L.mdd(xs))
            out = []
            for k, nm in ((ks, "같은 표준편차"), (km, "같은 폭")):
                lk = loosen(S, k)
                df = [c - x for c, x in zip(cand, lk)]
                y24 = sum(x for x, s in zip(df, S) if s["d"] <= "20241231")
                out.append("%s가 되게 종일 덜 깎기(k %.2f, 합 %+.2f)와 %+.2f(t %+.1f, 2024 %+.2f · 2025 %+.2f)" % (nm, k, sum(lk), sum(df), L.tstat(df), y24, sum(df) - y24))
            r2 = s9_rows(S, Tm, True)
            d2 = sum(r[2] - r[1] for r in r2)
            dd = sorted((r[2] - r[1] for r in rows), reverse=True)
            P("      깎아 둔 몫의 한 단위(9시 1분 → %s시 − 한 칸): %d일 평균 %+.3f%%(t %+.1f, 오른 날 %d) | 비용 두 배면 차이 %+.2f | 좋았던 10일 빼면 %+.2f" % (
                Tm[:2], len(leg), st.mean(leg) if leg else 0, L.tstat(leg), sum(x > 0 for x in leg), d2, sum(dd[10:])))
            for o in out:
                P("      " + o)
            tests += 1
    P("\n시험 수: B %d" % tests)


# ---------------------------------------------------------------- D
def part_D():
    from sim import recal as RC
    up = L.cap("99999999")
    P("\n#### D. 판정 기준 a · g를 고를 때의 비용을 다리별로 — sim/rethink.py의 고르기를 따로 짬(읽는 자료 ~ %s)" % up)
    PU = {d: p for d, p in json.load(open(os.path.join(L.DATA, "pup_233740.json"), encoding="utf-8")).items() if d <= up}
    comp, have = {}, {}
    for c in RC.BASKET:
        D = {d: v for d, v in RC.load(c).items() if d <= up}
        ds = sorted(D)
        have[c] = set(ds)
        for j, d in enumerate(ds):
            o, _, _, cl = D[d]
            if o <= 0:
                continue
            prev = ds[max(0, j - 5):j]
            vol5 = st.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in prev) if prev else 3.0
            comp.setdefault(d, []).append(((cl / o - 1) * 100 - RC.FEE2 - 0.5 * (5 if o >= 2000 else 1) / o * 100, vol5))
    days = [d for d in sorted(PU) if PU[d].get("pup2") is not None and d in have["233740"] and d in have["229200"]]
    G0 = {d: st.mean(x[0] for x in comp[d]) for d in days}
    V = {d: st.mean(x[1] for x in comp[d]) for d in days}
    gz = {d: PU[d]["gap"] / PU[d]["vol5"] if PU[d].get("vol5") else 0.0 for d in days}
    GA, GG = RC.GRID + (1.01,), (0.4, 0.5, 0.6, 0.8, 1.0, 99.0)
    years = sorted({d[:4] for d in days})

    def pick(ks):
        kP, kG, kPG = ks
        out, marg = {}, {}
        for y in years + [str(int(years[-1]) + 1)]:
            prev = [q for q in years if q < y]
            if len(prev) < RC.MIN_YEARS:
                continue
            tr = [d for d in days if d[:4] in prev]
            S = {}
            for a in GA:
                for g in GG:
                    s = 0.0
                    for d in tr:
                        lp, lg = PU[d]["pup2"] >= a, gz[d] >= g
                        if lp or lg:
                            s += G0[d] - (kPG if lp and lg else kP if lp else kG) * V[d]
                    S[(a, g)] = s

            def smooth(i, j):
                v = [S[(GA[ii], GG[jj])] for ii in (i - 1, i, i + 1) for jj in (j - 1, j, j + 1) if 0 <= ii < len(GA) and 0 <= jj < len(GG)]
                return sum(v) / len(v)
            rank = sorted(((round(smooth(i, j), 9), -GA[i], -GG[j]) for i in range(len(GA)) for j in range(len(GG))), reverse=True)
            out[y] = (-rank[0][1], -rank[0][2])
            # a만 다른 가장 좋은 이웃과의 차이(a가 얼마나 아슬아슬하게 골라졌나)
            best_other_a = max((r for r in rank if -r[1] != -rank[0][1]), default=None)
            marg[y] = (rank[0][0], best_other_a[0] if best_other_a else None, -best_other_a[1] if best_other_a else None, {a: S[(a, out[y][1])] for a in (0.52, 0.55, 0.58, 0.60)})
        return out, marg

    variants = [("지금(0.027 · 0.027 · 0.027)", (0.027, 0.027, 0.027)), ("entry가 잰 비(0.036 · 0.008 · 0.0)", (0.036, 0.008, 0.0)), ("더 세게(0.045 · 0.0 · 0.0)", (0.045, 0.0, 0.0)),
                ("P만 비싸게(0.036 · 0.027 · 0.027)", (0.036, 0.027, 0.027)), ("G만 싸게(0.027 · 0.008 · 0.0)", (0.027, 0.008, 0.0))]
    plan = json.load(open(os.path.join(L.DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    last = str(int(years[-1]) + 1)
    res = {}
    for nm, ks in variants:
        pk, mg = pick(ks)
        res[nm] = pk
        P("  %-34s " % nm + " · ".join("%s%s a%.2f %s" % (y, "(참고: %s까지만 봄)" % up if y == last else "", a, "g 없음" if g >= 99 else "g%.1f" % g) for y, (a, g) in pk.items()))
        P("      고른 g에서 a별 앞의 해 합(바구니 평균): " + " | ".join("%s %s" % (y, " ".join("a%.2f %+.0f" % (a, s) for a, s in m[3].items())) for y, m in mg.items()))
        P("      꼭대기(이웃 평균) − a가 다른 가장 좋은 칸: " + " · ".join("%s %+.1f(a%.2f)" % (y, m[0] - m[1], m[2]) for y, m in mg.items() if m[1] is not None))
    base = res[variants[0][0]]
    same = all(abs(base[y][0] - plan[y]["a"]) < 1e-9 and abs(base[y][1] - plan[y]["g"]) < 1e-9 for y in base if y in plan and y < last)
    P("  확인: 지금 비용으로 고른 2021 ~ %s년 값이 rethink.json과 %s" % (years[-1], "같다" if same else "다르다 !!"))
    # 지금 규칙의 산 날을 다리별 비용으로 다시 매기면(233740, 계좌 대비)
    T, (E, J, F, N) = L.table()
    G = [t for t in T if t["go"] and t["d"] >= "20210101"]
    P("  지금 규칙의 산 날 %d일(2021 ~ %s)을 다리별 비용으로 다시 매기면(233740 계좌 합): " % (len(G), G[-1]["d"]) + " · ".join(
        "%s %+.2f" % (nm.split("(")[0], sum(t["w"] * E.ret(t["d"], k=(ks[2] if t["leg"] == "PG" else ks[0] if t["leg"] == "P" else ks[1])) for t in G)) for nm, ks in variants))
    for nm, ks in variants[1:]:
        pk = res[nm]
        if all(pk[y] == base[y] for y in pk if y < last):
            P("  %s: 2021 ~ %s년의 고른 값이 지금과 모두 같다" % (nm.split("(")[0], years[-1]))
            continue
        rows = []
        for t in T:
            if t["d"] < "20210101":
                continue
            a, g = pk[t["y"]]
            j = J.at(t["d"], {"a": a, "g": g})
            rows.append((t["d"], t["base"], t["w"] * t["ret"] if j["go"] else 0.0))
        P("  %s: 고른 값이 달라진 해 %s" % (nm.split("(")[0], " ".join("%s(a%.2f g%s → a%.2f g%s)" % (y, base[y][0], base[y][1], pk[y][0], pk[y][1]) for y in pk if y < last and pk[y] != base[y])))
        show("   그 판으로 2021 ~ %s(지금 비용으로 매김)" % G[-1]["d"], rows)
    P("\n시험 수: D %d" % len(variants))


# ---------------------------------------------------------------- F3
def part_F3():
    from sim import exit_study as X
    T, (E, J, F, N) = L.table("233740", 1.0, a="20251201", kind="min")
    M = X.min_paths("233740")
    P("\n#### F3. 쉬는 날 장중 급락 뒤의 밤 — 1분봉 %s ~ %s, 쉬는 날 %d" % (T[0]["d"], T[-1]["d"], sum(1 for t in T if not t["go"] and t["d"] in M)))
    f = lambda X_: "%3d밤 %+.3f%%(t %+.2f, 오른 밤 %d)" % (len(X_), st.mean(X_) if X_ else 0, L.tstat(X_), sum(x > 0 for x in X_))
    rest = [t for t in T if not t["go"] and t["d"] in M and t["night"] is not None]
    P("   쉬는 날의 모든 밤 " + f([t["night"] for t in rest]) + " · 그 가운데 밤 B " + f([t["night"] for t in rest if t["nb"]]))
    for k in (0.3, 0.4, 0.5):
        hit = []
        for t in rest:
            bars = M[t["d"]][1]
            ok = False
            for i in range(30, len(bars)):
                hi = max(b[2] for b in bars[i - 30:i])
                if (bars[i][4] / hi - 1) * 100 <= -k * t["v5"]:
                    ok = True
                    break
            if ok:
                hit.append(t)
        P("   30분 낙폭 ≥ %.1f × vol5가 있었던 쉬는 날 %d일: 밤 B와 겹침 %d · 겹친 밤 %s · 안 겹친 밤 %s · 급락 없던 쉬는 날의 밤 %s" % (
            k, len(hit), sum(t["nb"] for t in hit), f([t["night"] for t in hit if t["nb"]]), f([t["night"] for t in hit if not t["nb"]]),
            f([t["night"] for t in rest if t not in hit and not t["nb"]])))
    P("\n시험 수: F3 3")


# ---------------------------------------------------------------- G2
def part_G2():
    from sim import day_eval as DE
    T, (E, J, F, N) = L.table()
    Gd = [t for t in T if t["go"] and t["leg"] == "G" and t["d"] >= "20210101"]
    D = DE.load_data()
    P("\n#### G2. G만인 날 %d일(%s ~ %s)에 가장 크게 올라 시작한 국내 업종 · 테마 ETF(구분 2)" % (len(Gd), Gd[0]["d"] if Gd else "-", Gd[-1]["d"] if Gd else "-"))
    if len(Gd) < 20:
        P("   G만인 날이 20일 미만이다 → 등록한 대로 판단하지 않는다(표만).")
    for thr in (10.0, 100.0):
        for topn in (1, 3):
            rows, names = [], []
            for t in Gd:
                i = D.pos.get(t["d"])
                cs = []
                for c, m in D.meta.items():
                    if m["tab"] != 2 or c not in D.o:
                        continue
                    o, pc, am, v5 = D.o[c][i], D.c[c][i - 1], D.amt[c][i], D.vol5[c][i]
                    if o != o or pc != pc or am != am or am < thr or v5 != v5 or D.c[c][i] != D.c[c][i]:
                        continue
                    cs.append((o / pc - 1, c, o, v5))
                cs.sort(reverse=True)
                val = []
                for gp, c, o, v5 in cs[:topn]:
                    px = o * (1 + (DE.SLIP_K * v5 + DE.half_tick(o)) / 100)
                    ref = D.vw_ref(c, t["y"])
                    w = 1.0 if not ref else min(1.0, ref / v5)
                    val.append(w * ret(px, D.c[c][i]))
                    names.append(D.meta[c]["name"])
                rows.append((t["d"], t["base"], st.mean(val) if val else 0.0))
            show("G2 거래대금 ≥ %d억 · 위 %d개" % (thr, topn), rows, "gsector_a%d_n%d" % (thr, topn))
            top = sorted({n for n in names}, key=lambda n: -names.count(n))[:5]
            P("      자주 고른 것: " + ", ".join("%s(%d)" % (n, names.count(n)) for n in top))
    P("\n시험 수: G2 4")


# ---------------------------------------------------------------- G3 (1분봉)
def part_G3():
    from sim import exit_study as X
    T, (E, J, F, N) = L.table("233740", 1.0, a="20251201", kind="min")
    up = L.cap("99999999", "min")
    Tw = L.Etf("233160", up)
    M1, M2 = X.min_paths("233740"), X.min_paths("233160")
    G = [t for t in T if t["go"] and t["d"] in M1 and t["d"] in M2 and t["d"] in Tw.v5]
    P("\n#### G3(1분봉). 쌍둥이 가운데 덜 비싸게 열린 쪽을 '실제 9시 1분 값'으로 — 산 날 %d(%s ~ %s). 산 값 = 첫 1분봉 종가 + 한 칸" % (len(G), G[0]["d"], G[-1]["d"]))
    rec = []
    for t in G:
        d = t["d"]
        out = {}
        for nm, Et, M in (("A", E, M1), ("B", Tw, M2)):
            first = M[d][0]
            k = Et.B[d][0] / first[1]                                  # 실제 값 → 일봉(고친 값) 높이
            buy = (first[4] + L.tick(first[4])) * k
            gap = (Et.B[d][0] / Et.B[Et.d[Et.pos[d] - 1]][3] - 1) * 100
            out[nm] = {"gap": gap, "m1": (first[4] / first[1] - 1) * 100, "real": Et.vw(d) * ret(buy, Et.B[d][3]), "model": Et.vw(d) * Et.ret(d)}
        rec.append((d, out))
    gd = [o["B"]["gap"] - o["A"]["gap"] for _, o in rec]
    md = [o["B"]["m1"] - o["A"]["m1"] for _, o in rec]
    P("   간격의 차(233160 − 233740) 표준편차 %.3f%%p · 첫 1분 움직임의 차와의 상관 %+.2f · 회귀 기울기 %+.2f (−1이면 시가의 어긋남이 첫 1분에 다 메워진다)" % (
        st.pstdev(gd), st.correlation(gd, md) if len(gd) > 2 else 0, (st.covariance(gd, md) / st.variance(gd)) if len(gd) > 2 and st.variance(gd) > 0 else 0))
    for m in (0.0, 0.1):
        for key, nm in (("model", "일봉 모델 값(시가 × (1 + 비용))"), ("real", "실제 9시 1분 값")):
            rows = [(d, o["A"][key], o["B"][key] if o["B"]["gap"] < o["A"]["gap"] - m else o["A"][key]) for d, o in rec]
            show("G3 %.1f%%p · %s" % (m, nm), rows, ("twin_min_m%02d" % (m * 10)) if key == "real" else None)
    rows = [(d, o["A"]["real"], o["B"]["real"]) for d, o in rec]
    show("우연의 자: 늘 233160(실제 값)", rows)
    P("\n시험 수: G3(1분봉) 2")


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    parts = {"B": part_B, "D": part_D, "F3": part_F3, "G2": part_G2, "G3": part_G3}
    if which not in parts:
        sys.exit(__doc__)
    parts[which]()


if __name__ == "__main__":
    main()
