#!/usr/bin/env python3
"""팀 9 · pick 첫 바퀴: 등록부(collect/data/team9/pick/registry.md)의 H1 ~ H7과 재료 표를 돈다. 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 sim/t9/pick_run1.py [check|mat|h1|h2|h3|h4|h5|h6|h7|all]
"""
import itertools
import json
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim.t9 import pick_lib as L  # noqa: E402

KQ2, KS2, KQ1, SEMI, BATT, IT200, BIO, TKQ1 = "233740", "122630", "229200", "091160", "305720", "139260", "244580", "232080"
G5 = (KQ2, KS2, SEMI, BATT, KQ1)
P5 = (KQ1, SEMI, BATT, IT200, BIO)
GLS = ("412570", "462330", "488080", "494310", "243880")
NAME = {KQ2: "코스닥150레버", KS2: "코스피200레버", KQ1: "코스닥150", SEMI: "반도체", BATT: "2차전지", IT200: "200IT", BIO: "바이오", TKQ1: "T코스닥150",
        "412570": "T2차전지TOP10레버", "462330": "K2차전지레버", "488080": "T반도체TOP10레버", "494310": "K반도체레버", "243880": "T200IT레버"}
TESTS = {"n": 0}


def cnt(k=1):
    TESTS["n"] += k


def base_gen(D):
    return L.series(D, lambda d, leg: [(KQ2, L.vw(D, KQ2, d))])


def base_pen(D):
    return L.series(D, lambda d, leg: [(KQ1, 0.7 * L.vw(D, KQ1, d))], cap=0.7)


def check(D):
    """내 계산 = 시험대(base_cal2)인가"""
    from sim import day_eval as DE
    m = DE.load_strat(os.path.join(L.ROOT, "sim", "day_strats", "base_cal2.py"))
    for acc, prm, S in (("gen", {}, base_gen(D)), ("pen", {"code": KQ1, "frac": 0.7}, base_pen(D))):
        rows, legs, _ = DE.run(m.make(dict(m.PARAMS, **prm)), D, acc)
        B = {r[0]: r[1] for r in rows if abs(r[1]) > 1e-12}
        mx = max(abs(S.get(d, 0) - B.get(d, 0)) for d in set(S) | set(B))
        print("맞대기 %s: 시험대 %d일 · 내 계산 %d일 · 가장 큰 차이 %.2e%%p · 합 %+.2f%% 대 %+.2f%%" % (acc, len(B), len(S), mx, L.stats(B)["ret"], L.stats(S)["ret"]))


def mat(D):
    """재료: 사는 날의 종목끼리 상관, 벌어진 폭, 미리 알았다면의 상한, 다리별 날 수, 거래대금"""
    days = L.buy_days(D)
    legs = {}
    for d, g in days:
        legs.setdefault(d[:4] if d < "20250101" else "2025H1", {}).setdefault(g, 0)
        legs[d[:4] if d < "20250101" else "2025H1"][g] += 1
    print("사는 날 %d일, 토막 · 다리별:" % len(days), json.dumps(legs, ensure_ascii=False))
    for nm, U in (("G5", G5), ("P5", P5 + (TKQ1,))):
        R = {c: [] for c in U}
        ok = []
        for d, _ in days:
            x = [L.net(D, c, d) for c in U]
            if all(v is not None for v in x):
                ok.append(d)
                for c, v in zip(U, x):
                    R[c].append(v)
        print("\n[%s] 모두 살 수 있던 사는 날 %d일 — 종목마다 날 평균 · 표준편차 · 평균÷표준편차 · 이익 비율 (넣은 돈 100%% 기준, vw 없음)" % (nm, len(ok)))
        for c in U:
            x = R[c]
            print("  %-14s 평균 %+.3f%% 표준편차 %.3f 비 %.3f 이익 %.0f%% 합 %+.1f%%" % (NAME[c], st.mean(x), st.stdev(x), st.mean(x) / st.stdev(x), sum(v > 0 for v in x) / len(x) * 100, sum(x)))
        print("  상관:")
        for a in U:
            print("   %-12s" % NAME[a] + " ".join("%5.2f" % L.corr(R[a], R[b]) for b in U))
        # 벌어진 폭과 상한(표준편차로 나눈 값으로: 종목마다 자기 표준편차로 나눠 같은 위험으로 본다)
        sd = {c: st.stdev(R[c]) for c in U}
        z = [[R[c][i] / sd[c] for c in U] for i in range(len(ok))]
        disp = st.mean(st.stdev(r) for r in z)
        best = st.mean(max(r) for r in z)
        mean_all = st.mean(st.mean(r) for r in z)
        first = st.mean(r[0] for r in z)
        print("  같은 위험 단위(÷자기 표준편차): 날마다 종목끼리 벌어진 폭 평균 %.2f · 첫 종목 평균 %+.3f · 똑같이 나눈 평균 %+.3f · 그날 가장 좋은 것(미리 알았다면) %+.3f" % (disp, first, mean_all, best))
    print("\n거래대금(억 원, 직전 20일 평균): 찾는 기간 사는 날의 가운데 값 · 아래 5% · 살 수 없던 날(10억 미만 · 자료 없음)")
    for c in sorted(set(G5 + P5 + (TKQ1,) + GLS + ("364980", "396500", "395160", "233160"))):
        a = [D.amt[c][D.pos[d]] for d, _ in days if c in D.amt]
        a2 = sorted(v for v in a if v == v)
        rej = sum(1 for d, _ in days if L.net(D, c, d) is None)
        if a2:
            print("  %s %-18s 가운데 %8.0f · 아래 5%% %7.0f · 못 산 날 %d/%d" % (c, NAME.get(c, D.meta[c]["name"])[:18], st.median(a2), a2[int(len(a2) * 0.05)], rej, len(days)))


def h1(D):
    B = base_gen(D)
    print(L.line("기준 233740 × vw", B, B))
    out = {}
    for f in (0.75, 0.5, 0.25, 0.0):
        S = L.series(D, lambda d, leg: [(KQ2, f * L.vw(D, KQ2, d)), (KS2, (1 - f) * L.vw(D, KS2, d))])
        cnt()
        out[f] = S
        print(L.line("H1 233740 %.2f + 122630 %.2f" % (f, 1 - f), S, B))
    cnt()
    L.save("h1_mix50", out[0.5], B)
    L.save("h1_mix75", out[0.75], B)
    x = [(L.net(D, KQ2, d), L.net(D, KS2, d)) for d, _ in L.buy_days(D)]
    print("  사는 날 두 종목 순수익 상관 %.2f" % L.corr([a for a, _ in x], [b for _, b in x]))


def h2(D):
    B = base_gen(D)
    days = L.buy_days(D)
    for leg in ("P", "G", "PG"):
        ds = [d for d, g in days if g == leg]
        if not ds:
            continue
        print("다리 %-2s %3d일: " % (leg, len(ds)) + " · ".join("%s 평균 %+.2f%%(t %.1f)" % (NAME[c], st.mean(v), st.mean(v) / (st.stdev(v) / math.sqrt(len(v))) if len(v) > 2 else 0)
              for c in (KQ2, KS2, SEMI, KQ1) for v in [[L.net(D, c, d) for d in ds]]))
    rules = {
        "h2_g_kospi": lambda d, leg: [(KS2, L.vw(D, KS2, d))] if leg == "G" else [(KQ2, L.vw(D, KQ2, d))],
        "h2_p_kospi": lambda d, leg: [(KS2, L.vw(D, KS2, d))] if leg == "P" else [(KQ2, L.vw(D, KQ2, d))],
        "h2_g_semi": lambda d, leg: [(SEMI, min(1.0, 2 * L.vw(D, SEMI, d)))] if leg == "G" else [(KQ2, L.vw(D, KQ2, d))],
    }
    for k, r in rules.items():
        S = L.series(D, r)
        cnt()
        print(L.line(k, S, B))
        leg = "P" if k == "h2_p_kospi" else "G"
        ds = [d for d, g in days if g == leg]
        df = [S[d] - B[d] for d in ds]
        by = {}
        for d in ds:
            by.setdefault(d[:4], []).append(S[d] - B[d])
        print("    바꾼 날 %d일 차이 합 %+.2f%%p · 평균 %+.3f · t %.2f · 해마다 %s" % (len(ds), sum(df), st.mean(df), st.mean(df) / (st.stdev(df) / math.sqrt(len(df))),
              {y: round(sum(v), 2) for y, v in by.items()}))
        L.save(k, S, B)


def h3(D):
    B = base_gen(D)
    days = L.buy_days(D)
    for nm, th in (("h3_w050", 0.5), ("h3_w035", 0.35), ("h3_always", 9.9)):
        def rule(d, leg, th=th):
            w = L.vw(D, KQ2, d)
            return [(KQ1, min(1.0, 2 * w))] if w <= th else [(KQ2, w)]
        S = L.series(D, rule)
        cnt()
        ds = [d for d, _ in days if L.vw(D, KQ2, d) <= th]
        df = [S[d] - B[d] for d in ds]
        capd = sum(1 for d in ds if 2 * L.vw(D, KQ2, d) > 1.0)
        print(L.line(nm, S, B))
        if len(df) > 2:
            print("    바꾼 날 %d일(2w가 1을 넘어 잘린 날 %d) 차이 합 %+.2f%%p · 평균 %+.4f%%/일 · t %.2f" % (len(ds), capd, sum(df), st.mean(df), st.mean(df) / (st.stdev(df) / math.sqrt(len(df)))))
        L.save(nm, S, B)
    # 노출 하나당 비용 모델 값(사는 날 평균)
    DE = L._S["DE"]
    c2 = [DE.SLIP_K * D.vol5[KQ2][D.pos[d]] + DE.half_tick(D.o[KQ2][D.pos[d]]) + 2 * DE.FEE for d, _ in days]
    c1 = [DE.SLIP_K * D.vol5[KQ1][D.pos[d]] + DE.half_tick(D.o[KQ1][D.pos[d]]) + 2 * DE.FEE for d, _ in days]
    print("  모델 비용(사는 값 불리함 + 왕복 수수료), 사는 날 평균: 233740 %.3f%%(노출 1배당 %.3f%%) · 229200 %.3f%%" % (st.mean(c2), st.mean(c2) / 2, st.mean(c1)))
    # 같은 날 233740 순수익 대 2 × 229200 순수익(노출 맞춤, vw 없이)
    x = [L.net(D, KQ2, d) - 2 * L.net(D, KQ1, d) for d, _ in days]
    print("  233740 − 2 × 229200 (넣은 돈 기준, 사는 날 %d일): 평균 %+.4f%% · t %.2f" % (len(x), st.mean(x), st.mean(x) / (st.stdev(x) / math.sqrt(len(x)))))


def h4(D):
    Bg, Bp = base_gen(D), base_pen(D)
    sox, nq = L.us_ret("SOX"), L.us_ret("NASDAQ")
    days = L.buy_days(D)
    sig = {}
    for d, _ in days:
        a, b = L.last_before(sox, d), L.last_before(nq, d)
        if a and b and a[0] == b[0]:
            sig[d] = a[1] - b[1]
    print("간밤 SOX − 나스닥(사는 날 %d일): 가운데 %+.2f · 범위 %+.2f ~ %+.2f" % (len(sig), st.median(sig.values()), min(sig.values()), max(sig.values())))
    for th in (0.5, 1.0, 1.5):
        for sign, lab in ((1, "강"), (-1, "약")):
            on = lambda d: d in sig and sign * sig[d] >= th
            ds = [d for d, _ in days if on(d)]
            # 같은 위험 차이: 반도체(1배)를 2 × vw 몫으로(상한 1) 대 233740 × vw
            df_g = [min(1.0, 2 * L.vw(D, SEMI, d)) * L.net(D, SEMI, d) - Bg[d] for d in ds]
            df_p = [0.7 * L.vw(D, SEMI, d) * L.net(D, SEMI, d) - Bp[d] for d in ds]
            t = lambda v: st.mean(v) / (st.stdev(v) / math.sqrt(len(v))) if len(v) > 2 and st.stdev(v) > 0 else 0.0
            print("  θ %.1f %s: %3d일 · 일반(반도체 2vw − 기준) 평균 %+.3f%% t %+.2f 합 %+.1f | 퇴직연금(반도체 0.7vw − 기준) 평균 %+.3f%% t %+.2f 합 %+.1f" % (
                th, lab, len(ds), st.mean(df_g) if df_g else 0, t(df_g), sum(df_g), st.mean(df_p) if df_p else 0, t(df_p), sum(df_p)))
            if sign == 1:
                S1 = L.series(D, lambda d, leg: [(SEMI, L.vw(D, SEMI, d))] if on(d) else [(KQ2, L.vw(D, KQ2, d))])
                S2 = L.series(D, lambda d, leg: [(KQ2, 0.5 * L.vw(D, KQ2, d)), (SEMI, 0.5 * L.vw(D, SEMI, d))] if on(d) else [(KQ2, L.vw(D, KQ2, d))])
                cnt(2)
                print("   " + L.line("h4 일반 반도체로 θ%.1f" % th, S1, Bg))
                print("   " + L.line("h4 일반 절반씩 θ%.1f" % th, S2, Bg))
            S3 = L.series(D, lambda d, leg: [(SEMI, 0.7 * L.vw(D, SEMI, d))] if on(d) else [(KQ1, 0.7 * L.vw(D, KQ1, d))], cap=0.7)
            cnt()
            print("   " + L.line("h4 퇴직연금 반도체 %s θ%.1f" % (lab, th), S3, Bp))
            if sign == 1 and th == 1.0:
                L.save("h4_pen_semi_t10", S3, Bp)
                L.save("h4_gen_semi_t10", S1, Bg)


def _rs(D, U, d, n):
    """직전 n일 수익 ÷ 자기 하루 폭(vol5). 계산 못 하면 뺀다."""
    out = []
    for c in U:
        h = L.hist_close(D, c, d, n)
        v5 = D.vol5[c][D.pos[d]]
        if h and v5 == v5 and v5 > 0 and L.net(D, c, d) is not None:
            out.append(((h[-1] / h[0] - 1) * 100 / v5, c))
    return sorted(out)


def h5(D):
    for acc, U, share, cap, base in (("일반", (KQ2, KS2), 1.0, 1.0, base_gen), ("퇴직연금", P5, 0.7, 0.7, base_pen)):
        B = base(D)
        ALL = {}
        for n, dr in itertools.product((5, 20, 60), ("mom", "rev")):
            def rule(d, leg, n=n, dr=dr):
                r = _rs(D, U, d, n)
                if not r:
                    return [(U[0], share * L.vw(D, U[0], d))]
                c = r[-1][1] if dr == "mom" else r[0][1]
                return [(c, share * L.vw(D, c, d))]
            S = L.series(D, rule, a="20200101", cap=cap)
            cnt()
            ALL[(n, dr)] = S
            S22 = {d: v for d, v in S.items() if d >= "20220101"}
            print(L.line("h5 %s N%d %s" % (acc, n, dr), S22, B))
        # 해마다 앞의 해들(2020 ~)의 로그 수익 합으로 (N, 방향)을 고른다. 기준(묶음의 첫 종목)도 후보에 넣는다.
        B20 = L.series(D, lambda d, leg: [(U[0], share * L.vw(D, U[0], d))], a="20200101", cap=cap)
        ALL[("base", "")] = B20
        WF, pick = {}, {}
        for y, a, b in L.CHUNKS:
            yy = a[:4]
            sc = {k: sum(math.log(1 + v / 100) for d, v in S.items() if d[:4] < yy) for k, S in ALL.items()}
            k = max(sc, key=lambda q: sc[q])
            pick[y] = "%s%s" % k
            WF.update({d: v for d, v in ALL[k].items() if a <= d <= b})
        cnt()
        print(L.line("h5 %s 해마다 고름" % acc, WF, B), "고른 것", pick)
        L.save("h5_%s_wf" % ("gen" if acc == "일반" else "pen"), WF, B)


def h6(D):
    B = base_pen(D)
    print(L.line("기준 229200 × 0.7 × vw", B, B))
    for c in (SEMI, BATT, IT200, BIO, TKQ1):
        S = L.series(D, lambda d, leg, c=c: [(c, 0.7 * L.vw(D, c, d))], cap=0.7)
        cnt()
        print(L.line("h6 " + NAME[c], S, B))
        L.save("h6_one_" + c, S, B)
    for nm, U in (("h6_b2", (KQ1, SEMI)), ("h6_b3", (KQ1, SEMI, BATT)), ("h6_b5", P5)):
        S = L.series(D, lambda d, leg, U=U: [(c, 0.7 / len(U) * L.vw(D, c, d)) for c in U], cap=0.7)
        cnt()
        print(L.line(nm + " " + "+".join(NAME[c] for c in U), S, B))
        L.save(nm, S, B)
    for c in ("364980", "396500", "395160"):
        S = L.series(D, lambda d, leg, c=c: [(c, 0.7 * L.vw(D, c, d))], cap=0.7)
        n = sum(1 for v in S.values() if abs(v) > 1e-12)
        Bs = {d: v for d, v in B.items() if abs(S.get(d, 0)) > 1e-12}
        Ss = {d: v for d, v in S.items() if abs(v) > 1e-12}
        cnt()
        print(L.line("(참고) %s %d일만" % (D.meta[c]["name"][:14], n), Ss, Bs))


def h7(D):
    B = base_gen(D)
    for c in GLS:
        for half in (False, True):
            def rule(d, leg, c=c, half=half):
                if L.net(D, c, d) is None:
                    return None
                return [(KQ2, 0.5 * L.vw(D, KQ2, d)), (c, 0.5 * L.vw(D, c, d))] if half else [(c, L.vw(D, c, d))]
            S = L.series(D, rule)
            Ss = {d: v for d, v in S.items() if L.net(D, c, d) is not None}
            Bs = {d: B[d] for d in Ss}
            cnt()
            if len(Ss) < 3:
                print("h7 %s: 살 수 있던 사는 날 %d일 — 판단하지 않음" % (NAME[c], len(Ss)))
                continue
            print(L.line("h7 %s%s %d일" % (NAME[c], " 절반" if half else "", len(Ss)), Ss, Bs))
            if c == "412570":
                L.save("h7_412570" + ("_half" if half else ""), Ss, Bs)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    D = L.load()
    print("잠근 날: %s 뒤는 보지 않음" % L.LOCK)
    F = {"check": check, "mat": mat, "h1": h1, "h2": h2, "h3": h3, "h4": h4, "h5": h5, "h6": h6, "h7": h7}
    for k in (F if what == "all" else what.split(",")):
        print("\n==== " + k)
        F[k](D)
    print("\n돌린 시험 수:", TESTS["n"])


if __name__ == "__main__":
    main()
