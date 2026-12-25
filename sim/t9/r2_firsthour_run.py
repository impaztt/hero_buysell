#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · firsthour: 등록한 가설(FA0 ~ FA3 · FG · FB · FC-A · FC-D · FD · FE · FR · FS)을 찾는 기간에서 돌린다. 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.r2_firsthour_run            # 전부(약 1분)
  등록부 collect/data/team9/r2_firsthour/registry.md · 결과 res.json · out.txt · <id>_<종목>.csv(d,base,cand)

기간(잠금 안에서만): 일봉 2021-01-01 ~ 2025-06-30, 산 날의 1시간봉 2023-12-21 ~ 2025-12-31. 1분봉 · 2026년은 읽지 않는다.
"""
import json
import os
import sys

from sim.t9 import r2_firsthour_lib as L

HA, HB = "20231221", "20251231"
DA, DB = "20210101", "20250630"
YRS = 2.03          # 1시간봉 기간의 해 수
TESTS = [0]
F = lambda x, p=2: "%+.*f" % (p, x)


def line(name, s):
    return "  %-26s 합 %s | base %s (t %s, 바뀐 날 %d) | 같은 돈② %s (t %s) | 2024 %s · 2025 %s | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s) 폭 %s(%s) | 돈 %.3f(%.3f)" % (
        name, F(s["cand"]), F(s["diff"]), F(s["t"], 1), s["changed"], F(s["d_same"]), F(s["t_same"], 1), F(s.get("y2024", 0)), F(s.get("y2025", 0)), F(s["diff_cost2"]), F(s["diff_ex10"]),
        F(s["worst"]), F(s["worst_base"]), F(s["mdd"]), F(s["mdd_base"]), s["inv"], s["inv_base"])


def run_rules(tag, U, rules, res, code, save=()):
    for name, fn in rules:
        rows = L.rows_of(U, fn)
        s = L.summarize(rows)
        res.setdefault(tag, {}).setdefault(name, {})[code] = s
        TESTS[0] += 1
        if name in save:
            L.write_csv("%s_%s" % (name, code), rows)


def main():
    if os.environ.get("DAY_EVAL_LOCK") != "20250630":
        sys.exit("DAY_EVAL_LOCK=20250630 을 걸고 돌린다")
    res = {"claims": {}, "struct": {}}
    H, HALL = {}, {}
    for code, frac in L.CODES:
        A = L.load(code, frac, HA, HB)
        HALL[code] = A
        H[code] = [u for u in A if u["go"] and u["bars"] and L.at(u, "1000") is not None and L.at(u, "1100") is not None]
    print("== 1시간봉 산 날(맞춘 값) %s ~ %s: " % (HA, HB) + " · ".join("%s %d일(길 없는 산 날 %d)" % (c, len(H[c]), sum(1 for u in HALL[c] if u["go"]) - len(H[c])) for c, _ in L.CODES))
    U0 = H["233740"]
    print("   233740: 다리 P %d · G %d · PG %d | 깎인 날(e > 0) %d · e 평균(모든 산 날) %.3f · 깎인 날의 e 평균 %.3f | 칸 A(fz < −0.5) %d · 칸 D(nb_prev) %d" % (
        sum(u["leg"] == "P" for u in U0), sum(u["leg"] == "G" for u in U0), sum(u["leg"] == "PG" for u in U0), sum(u["e"] > 1e-9 for u in U0), sum(u["e"] for u in U0) / len(U0),
        sum(u["e"] for u in U0) / max(1, sum(u["e"] > 1e-9 for u in U0)), sum(1 for u in U0 if u["fz"] is not None and u["fz"] < -0.5), sum(u["nb_prev"] for u in U0)))

    # ---------------------------------------------------------- ① 네 주장을 가리는 표
    print("\n== ① 주장 가리기(맞춘 값, 비용: 10시 값 + 한 칸 · 수수료). 칸마다: 날 수 | 9시1분→종가(base 한 단위) 평균 · 합 | 9시1분→10시 | 10시→종가 몫 평균(t) | 2024 · 2025 몫 | e > 0인 날 · 그 날 e 평균")
    splits = {"눌림 k0.2": L.c_dip(0.2), "안 눌림 k0.2": L.c_nodip(0.2), "10시 산값 아래": L.c_below(0.0), "10시 산값 위": L.c_above(0.0),
              "10시 −0.25폭 아래": L.c_below(0.25), "눌림 k0.1": L.c_dip(0.1), "눌림 k0.3": L.c_dip(0.3)}
    pooled = {k: {} for k in splits}
    for code, _ in L.CODES:
        print(" " + code)
        res["claims"][code] = {}
        for nm, cond in splits.items():
            S = [u for u in H[code] if cond(u, 1)]
            if not S:
                continue
            bu = [L.base_unit(u) for u in S]
            m1 = [(L.at(u, "1000") / L.px_of(u) - 1) * 100 for u in S]
            lg = [L.leg_T(u, "1000") for u in S]
            for u, x in zip(S, lg):
                pooled[nm].setdefault(u["d"], []).append(x)
            y = {yy: L.stat([x for u, x in zip(S, lg) if u["d"][:4] == yy]) for yy in ("2024", "2025")}
            ee = [u["e"] for u in S if u["e"] > 1e-9]
            byleg = {k: L.stat([x for u, x in zip(S, lg) if (u["leg"] == "P") == (k == "P")]) for k in ("P", "G+PG")}
            res["claims"][code][nm] = {"n": len(S), "base": L.stat(bu), "m1": L.stat(m1), "leg": L.stat(lg), "y": y, "e_days": len(ee), "e_mean": sum(ee) / len(ee) if ee else 0.0, "byleg": byleg}
            TESTS[0] += 1
            print("   %-14s %2d일 | base %s%% · 합 %s (이익 %d) | →10시 %s | 10시→종가 %s%% (t %s, 오른 날 %d, 나쁜 %s) | 2024 %s(%d) · 2025 %s(%d) | P %s(%d) · G+PG %s(%d) | e>0 %d일 · e %.2f" % (
                nm, len(S), F(sum(bu) / len(S)), F(sum(bu)), sum(x > 0 for x in bu), F(sum(m1) / len(S)), F(sum(lg) / len(S)), F(L.tstat(lg), 1), sum(x > 0 for x in lg), F(min(lg)),
                F(y["2024"]["mean"]), y["2024"]["n"], F(y["2025"]["mean"]), y["2025"]["n"], F(byleg["P"]["mean"]), byleg["P"]["n"], F(byleg["G+PG"]["mean"]), byleg["G+PG"]["n"],
                len(ee), sum(ee) / len(ee) if ee else 0.0))
    print(" 다섯 종목을 날로 묶음(그날 종목 평균): " + " · ".join("%s %d일 %s%% (t %s)" % (nm, len(v), F(sum(sum(x) / len(x) for x in v.values()) / max(1, len(v))), F(L.tstat([sum(x) / len(x) for x in v.values()]), 1)) for nm, v in pooled.items()))
    res["claims"]["pooled"] = {nm: L.stat([sum(x) / len(x) for x in v.values()]) for nm, v in pooled.items()}
    # 11시 대조
    for code in ("233740", "229200"):
        S = [u for u in H[code] if L.at(u, "1100") < L.px_of(u)]
        lg = [L.leg_T(u, "1100") for u in S]
        S2 = [u for u in H[code] if L.at(u, "1100") >= L.px_of(u)]
        lg2 = [L.leg_T(u, "1100") for u in S2]
        print(" 대조 %s 11시 산값 아래 %d일 11시→종가 %s%% (t %s) · 위 %d일 %s%% (t %s)" % (code, len(S), F(sum(lg) / max(1, len(S))), F(L.tstat(lg), 1), len(S2), F(sum(lg2) / max(1, len(S2))), F(L.tstat(lg2), 1)))
        TESTS[0] += 2

    # ---------------------------------------------------------- ② FA · FG: 남는 돈 넣기
    FA = [("FA0_T10", L.mk_add(L.c_true)), ("FA0_T11", L.mk_add(L.c_true, "1100")), ("FULL_0901", L.r_full)]
    FA += [("FA1_dip_k%02d" % (k * 10), L.mk_add(L.c_dip(k))) for k in (0.1, 0.2, 0.3)]
    FA += [("FA1n_nodip_k%02d" % (k * 10), L.mk_add(L.c_nodip(k))) for k in (0.1, 0.2, 0.3)]
    FA += [("FA2_below_k%03d" % (k * 100), L.mk_add(L.c_below(k))) for k in (0.0, 0.25, 0.5)]
    FA += [("FA2_below_k%03d_T11" % (k * 100), L.mk_add(L.c_below(k, "1100"), "1100")) for k in (0.0, 0.25)]
    FA += [("FA3_above_k%03d" % (k * 100), L.mk_add(L.c_above(k))) for k in (0.0, 0.25)]
    FA += [("FA3_above_k000_T11", L.mk_add(L.c_above(0.0, "1100"), "1100"))]
    FA += [("FG_lim_k%02d_%s" % (k * 10, "U10" if U else "end"), L.mk_dip_limit(k, U)) for k in (0.2, 0.3) for U in ("1000", None)]
    save = {n for n, _ in FA}
    for code, _ in L.CODES:
        run_rules("FA", H[code], FA, res, code, save if code in ("233740", "229200") else ())
    for code in ("233740", "229200", "122630", "091160", "233160"):
        print("\n== ② 남는 돈 넣기 %s (산 날 %d, base 합 %s, 1시간봉 %s ~ %s)" % (code, len(H[code]), F(res["FA"]["FA0_T10"][code]["base"]), HA, HB))
        for name, _ in FA:
            print(line(name, res["FA"][name][code]))

    # ---------------------------------------------------------- 구조의 한계
    print("\n== 구조의 한계(233740 · 229200@0.7): 조건이 맞는 날 × 그 날의 남는 돈 × 몫 = 계좌 대비")
    for code in ("233740", "229200"):
        U = H[code]
        n = len(U)
        for nm, cond in (("눌림 k0.2", L.c_dip(0.2)), ("10시 산값 아래", L.c_below(0.0)), ("10시 산값 위", L.c_above(0.0)), ("조건 없음", L.c_true)):
            S = [u for u in U if cond(u, 1)]
            SE = [u for u in S if u["e"] > 1e-9]
            add = [u["e"] * L.leg_T(u, "1000") for u in SE]
            add2 = [u["e"] * L.leg_T(u, "1000", 2) for u in SE]
            lg = [L.leg_T(u, "1000") for u in SE]
            top = sorted(add, reverse=True)[:10]
            e_all = sum(u["e"] for u in S) / max(1, len(S))
            res["struct"].setdefault(code, {})[nm] = {"days": n, "cond": len(S), "cond_e": len(SE), "e_mean_cond": e_all, "e_mean_e": sum(u["e"] for u in SE) / max(1, len(SE)),
                                                      "leg_e": L.stat(lg), "add": sum(add), "add_yr": sum(add) / YRS, "add_cost2": sum(add2), "add_ex10": sum(add) - sum(top), "add_ex3": sum(add) - sum(top[:3])}
            print("  %s %-12s 산 날 %d 가운데 조건 %d일(%2.0f%%) · 그 가운데 돈이 남는 날 %d일(e 평균 %.3f, 조건 날 전체로는 %.3f) · 그 날의 몫 %s%% (t %s) → 계좌 %s%%p(%.2f년) = 1년 %s%%p | 비용 두 배 %s | 좋은 3일 빼면 %s · 10일 빼면 %s" % (
                code, nm, n, len(S), 100.0 * len(S) / n, len(SE), sum(u["e"] for u in SE) / max(1, len(SE)), e_all, F(sum(lg) / max(1, len(lg))), F(L.tstat(lg), 1),
                F(sum(add)), YRS, F(sum(add) / YRS), F(sum(add2)), F(sum(add) - sum(top[:3])), F(sum(add) - sum(top))))
            TESTS[0] += 1
    # 눌림과 깎임의 겹침
    U = H["233740"]
    dip = L.c_dip(0.2)
    a = sum(1 for u in U if dip(u) and u["e"] > 1e-9)
    b = sum(1 for u in U if dip(u))
    c = sum(1 for u in U if u["e"] > 1e-9)
    print("  233740 겹침: 눌린 날 %d · 깎인 날 %d · 둘 다 %d (독립이면 %.1f)" % (b, c, a, b * c / len(U)))

    # ---------------------------------------------------------- ③ FB 다리별 진입
    isG = lambda u: u["leg"] == "G"
    isP = lambda u: u["leg"] == "P"
    FB = [("FB_G_k%03d_%s" % (k * 100, fb), L.mk_entry(isG, k, fb)) for k in (0.15, 0.25, 0.35) for fb in ("1000", "1100", "skip")]
    FB += [("FBc_P_k025_%s" % fb, L.mk_entry(isP, 0.25, fb)) for fb in ("1000", "1100", "skip")]
    for code, _ in L.CODES:
        run_rules("FB", H[code], FB, res, code, {n for n, _ in FB} if code in ("233740", "229200") else ())
    for code in ("233740", "229200", "122630"):
        print("\n== ③ 다리별 진입 %s (1시간봉, G 다리 %d일 · P %d일)" % (code, sum(isG(u) for u in H[code]), sum(isP(u) for u in H[code])))
        for name, _ in FB:
            print(line(name, res["FB"][name][code]))
    # G 다리의 몫
    for code in ("233740", "229200", "122630"):
        Gd = [u for u in H[code] if isG(u)]
        for k in (0.15, 0.25, 0.35):
            hit = [u for u in Gd if L.limit_fill(u, L.fl(L.px_of(u) * (1 - k * u["v5"] / 100), u["tk"]))]
            miss = [u for u in Gd if u not in hit]
            lg = [L.ret(L.fl(L.px_of(u) * (1 - k * u["v5"] / 100), u["tk"]), u["c"]) for u in hit]
            print("   %s G 다리 k %.2f: 체결 %d/%d · 체결된 날 몫 %s%% (t %s) · 그 날 base %s%% · 못 산 날 base %s%%(%d일)" % (
                code, k, len(hit), len(Gd), F(sum(lg) / max(1, len(lg))), F(L.tstat(lg), 1), F(sum(L.base_unit(u) for u in hit) / max(1, len(hit))),
                F(sum(L.base_unit(u) for u in miss) / max(1, len(miss))), len(miss)))
            TESTS[0] += 1
    # 일봉
    Dd = {}
    for code, frac in L.CODES[:2] + [("122630", 1.0)]:
        Dd[code] = [u for u in L.load(code, frac, DA, DB, hours=False) if u["go"]]
    FBd = [("FBd_G_k%03d_skip" % (k * 100), L.mk_entry(isG, k, "skip", daily=True)) for k in (0.15, 0.25, 0.35)]
    for code in Dd:
        run_rules("FBd", Dd[code], FBd, res, code, {n for n, _ in FBd} if code == "233740" else ())
    print("\n== ③b 다리별 진입 · 일봉 %s ~ %s (끝까지 기다리고 포기). 233740 산 날 %d · G %d" % (DA, DB, len(Dd["233740"]), sum(isG(u) for u in Dd["233740"])))
    for code in Dd:
        for name, _ in FBd:
            s = res["FBd"][name][code]
            print("  %s %-18s base %s (t %s, 바뀐 날 %d) | 같은 돈 %s (t %s) | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s)" % (code, name, F(s["diff"]), F(s["t"], 1), s["changed"], F(s["d_same"]), F(s["t_same"], 1), F(s["diff_cost2"]), F(s["diff_ex10"]), F(s["worst"]), F(s["worst_base"])))

    # ---------------------------------------------------------- ④ FC 칸 A · 칸 D
    inA = lambda u: u["fz"] is not None and u["fz"] < -0.5
    notA = lambda u: not inA(u)
    inD = lambda u: u["nb_prev"]
    notD = lambda u: not inD(u)
    FC = []
    for tag, sel, ctl in (("A", inA, notA), ("D", inD, notD)):
        FC += [("FC%s_lim050_skip" % tag, L.mk_entry(sel, 0.5, "skip")), ("FC%s_T10" % tag, L.mk_entry(sel, None, "1000")), ("FC%s_lim025_T10" % tag, L.mk_entry(sel, 0.25, "1000")),
               ("FC%sc_lim050_skip" % tag, L.mk_entry(ctl, 0.5, "skip")), ("FC%sc_T10" % tag, L.mk_entry(ctl, None, "1000")), ("FC%sc_lim025_T10" % tag, L.mk_entry(ctl, 0.25, "1000"))]
    for code, _ in L.CODES:
        run_rules("FC", H[code], FC, res, code, {n for n, _ in FC} if code in ("233740", "229200") else ())
    for code in ("233740", "229200", "122630"):
        print("\n== ④ 칸 A · 칸 D에서만 늦게 · 낮게 사기 %s (1시간봉. 칸 A %d일 · 칸 D %d일. 'c'는 칸 밖에 같은 규칙)" % (code, sum(inA(u) for u in H[code]), sum(inD(u) for u in H[code])))
        for name, _ in FC:
            print(line(name, res["FC"][name][code]))
    FCd = [("FCAd_lim050_skip", L.mk_entry(inA, 0.5, "skip", daily=True)), ("FCAdc_lim050_skip", L.mk_entry(notA, 0.5, "skip", daily=True)),
           ("FCDd_lim050_skip", L.mk_entry(inD, 0.5, "skip", daily=True)), ("FCDdc_lim050_skip", L.mk_entry(notD, 0.5, "skip", daily=True))]
    for code in Dd:
        run_rules("FCd", Dd[code], FCd, res, code, {n for n, _ in FCd} if code == "233740" else ())
    print("\n== ④b 칸 A · D 지정가 · 포기 · 일봉 %s ~ %s (233740 칸 A %d일 · 칸 D %d일)" % (DA, DB, sum(inA(u) for u in Dd["233740"]), sum(inD(u) for u in Dd["233740"])))
    for code in Dd:
        for name, _ in FCd:
            s = res["FCd"][name][code]
            print("  %s %-18s base %s (t %s, 바뀐 날 %d) | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s) 폭 %s(%s)" % (code, name, F(s["diff"]), F(s["t"], 1), s["changed"], F(s["diff_cost2"]), F(s["diff_ex10"]), F(s["worst"]), F(s["worst_base"]), F(s["mdd"]), F(s["mdd_base"])))
    # FA1 · FA2의 몫을 칸 A / 그 밖으로
    for nm, cond in (("눌림 k0.2", L.c_dip(0.2)), ("10시 산값 아래", L.c_below(0.0))):
        for tag, sel in (("칸 A", inA), ("칸 A 밖", notA), ("칸 D", inD)):
            S = [u for u in H["233740"] if cond(u) and sel(u)]
            lg = [L.leg_T(u, "1000") for u in S]
            print("   233740 %s · %s: %d일 10시→종가 몫 %s%% (t %s)" % (nm, tag, len(S), F(sum(lg) / max(1, len(lg))), F(L.tstat(lg), 1)))
            TESTS[0] += 1

    # ---------------------------------------------------------- ⑤ FD 칸 B 불타기(일봉)
    inB = lambda u: u["fz"] is not None and u["fz"] >= -0.5 and (u["gap"] or 0.0) >= 0
    FD = [("FD_%s_k%03d" % (tag, k * 100), L.mk_pyramid(sel, k)) for tag, sel in (("B", inB), ("all", lambda u: True)) for k in (0.25, 0.5, 0.75)]
    for code in Dd:
        run_rules("FD", Dd[code], FD, res, code, {n for n, _ in FD} if code == "233740" else ())
    print("\n== ⑤ 칸 B에서만 남는 돈으로 불타기 · 일봉 %s ~ %s (233740 칸 B %d일, 그 가운데 e > 0 %d일)" % (DA, DB, sum(inB(u) for u in Dd["233740"]), sum(1 for u in Dd["233740"] if inB(u) and u["e"] > 1e-9)))
    for code in Dd:
        for name, _ in FD:
            s = res["FD"][name][code]
            print("  %s %-14s base %s (t %s, 바뀐 날 %d) | 같은 돈② %s (t %s) | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s) 폭 %s(%s)" % (
                code, name, F(s["diff"]), F(s["t"], 1), s["changed"], F(s["d_same"]), F(s["t_same"], 1), F(s["diff_cost2"]), F(s["diff_ex10"]), F(s["worst"]), F(s["worst_base"]), F(s["mdd"]), F(s["mdd_base"])))

    # ---------------------------------------------------------- ⑥ FE 기준 근처 날: 절반 + 10시 확인
    print("\n== ⑥ 기준 근처 날은 절반 + 10시에 시가 위면 나머지(1시간봉 %s ~ %s)" % (HA, HB))
    for code in ("233740", "229200"):
        A = [u for u in HALL[code] if u.get("pup2") is not None and u["bars"] and L.at(u, "1000") is not None]
        for band in (0.01, 0.02):
            up = lambda u: u["go"] and u["leg"] == "P" and u["pup2"] < u["a"] + band
            dn = lambda u: (not u["go"]) and u["a"] - band <= u["pup2"] < u["a"] and (u["gz"] or 0.0) < u["g"]

            def mk(use_up, use_dn, confirm):
                def f(u, cm=1):
                    hit = (use_up and up(u)) or (use_dn and dn(u))
                    if not hit:
                        return L.r_base(u, cm) if u["go"] else (0.0, 0.0)
                    w = u["w"]
                    p, inv = 0.5 * w * L.base_unit(u, cm), 0.5 * w
                    if confirm and L.at(u, "1000") > u["o"]:
                        p, inv = p + 0.5 * w * L.leg_T(u, "1000", cm), w
                    return p, inv
                return f
            basef = lambda u, cm=1: L.r_base(u, cm) if u["go"] else (0.0, 0.0)
            S = [u for u in A if u["go"] or dn(u)]
            for nm, fn in (("up_conf", mk(1, 0, 1)), ("dn_conf", mk(0, 1, 1)), ("both_conf", mk(1, 1, 1)), ("up_half", mk(1, 0, 0)), ("both_half", mk(1, 1, 0))):
                rows = L.rows_of(S, fn, basef)
                s = L.summarize(rows)
                name = "FE_b%03d_%s" % (band * 1000, nm)
                res.setdefault("FE", {}).setdefault(name, {})[code] = s
                TESTS[0] += 1
                if code == "233740":
                    L.write_csv("%s_%s" % (name, code), rows)
                print("  %s band %.2f %-10s 위쪽 %d일 · 아래쪽 %d일 | 합 %s (base %s) | 차이 %s (t %s) | 2024 %s · 2025 %s | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s) 폭 %s(%s)" % (
                    code, band, nm, sum(up(u) for u in S), sum(dn(u) for u in S), F(s["cand"]), F(s["base"]), F(s["diff"]), F(s["t"], 1), F(s["y2024"]), F(s["y2025"]), F(s["diff_cost2"]), F(s["diff_ex10"]),
                    F(s["worst"]), F(s["worst_base"]), F(s["mdd"]), F(s["mdd_base"])))

    # ---------------------------------------------------------- ⑦ FR 10시의 종목끼리 상대 세기
    print("\n== ⑦ 10시의 상대 세기로 남는 돈 둘 곳(233740 계좌의 e, 1시간봉)")
    trio = ("233740", "122630", "091160")
    by = {c: {u["d"]: u for u in H[c]} for c in trio}

    def mk_rs(pick):
        def f(u, cm=1):
            p, inv = L.r_base(u, cm)
            if u["e"] <= 1e-9:
                return p, inv
            zs = []
            for c in trio:
                v = by[c].get(u["d"])
                if v is None:
                    return p, inv
                zs.append(((L.at(v, "1000") / L.px_of(v, cm) - 1) * 100 / v["v5"], c, v))
            zs.sort()
            v = {"lead": zs[-1][2], "lag": zs[0][2], "122630": by["122630"][u["d"]], "091160": by["091160"][u["d"]]}[pick]
            return p + u["e"] * L.leg_T(v, "1000", cm), inv + u["e"]
        return f
    for pick in ("lead", "lag", "122630", "091160"):
        rows = L.rows_of(H["233740"], mk_rs(pick))
        s = L.summarize(rows)
        res.setdefault("FR", {})["FR_" + pick] = {"233740": s}
        TESTS[0] += 1
        L.write_csv("FR_%s_233740" % pick, rows)
        print(line("FR_" + pick, s) + " | 조건 없이 233740에(FA0) %s" % F(res["FA"]["FA0_T10"]["233740"]["diff"]))

    res["tests"] = TESTS[0]
    with open(os.path.join(L.OUT, "res.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("\n돌린 시험 %d가지 · 결과 %s" % (TESTS[0], os.path.join(L.OUT, "res.json")))


if __name__ == "__main__":
    main()
