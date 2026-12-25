"""팀 9 셋째 바퀴 · legs 반박 (가): 검증자의 계산에 틀린 곳이 있는가. 주문 없음 · 읽기만.

  1 산 날 · 산 값 · 넣는 돈 · 기준선이 정말 지금 규칙인가 — 시험대(sim.exit_study.buy_days = base_cal2를 day_eval로 돌린 값)와 맞댄다
  2 검증자의 날마다 값(r3/r2_legsexit_*_lock.csv)과 내 계산을 맞댄다(잠근 기간 · 찾는 기간)
  3 손으로: 두 날을 원자료 숫자부터 한 줄씩 찍는다
  4 그 시각에 모르는 값: v5 · 평소 폭 · 판단 값 · 10시 값이 어느 줄에서 오는지 찍는다
  5 값 맞춤: 일봉 시가와 첫 1시간봉 · 첫 1분봉 시가가 다른 날(233740 · 122630은 같아야 한다), 9시 봉이 빠진 날
  6 잠근 기간의 범위: 2026년의 첫 · 마지막 산 날과 그 앞뒤 쉬는 날의 판단 값

  python3 -m sim.t9.r3_legs_refute_check
"""
import os
import sys

from sim.t9 import r3_legs_refute_core as C


def bench(code, frac, acct):
    """시험대의 산 날(잠금을 걸지 않고 끝까지)."""
    if os.environ.get("DAY_EVAL_LOCK"):
        raise SystemExit("DAY_EVAL_LOCK을 걸지 않고 돌린다")
    from sim import exit_study as X
    return X.buy_days(code, frac, acct, a="20240101", b="20261224")


def c1():
    print("== 1 기준선: 시험대(base_cal2 → day_eval)의 산 날과 내 계산 (2024-01 ~ 2026-12-24)")
    for code, frac, acct in (("233740", 1.0, "gen"), ("229200", 0.7, "pen"), ("233160", 1.0, "gen"), ("122630", 1.0, "gen")):
        B = {g["d"]: g for g in bench(code, frac, acct)}
        M = {g["d"]: g for g in C.days(code, frac, "20240101", "20261224") if g["go"]}
        both = sorted(set(B) & set(M))
        dpx = max(abs(B[d]["px"] - M[d]["px"]) for d in both)
        dw = max(abs(B[d]["w"] - M[d]["w"]) for d in both)
        db = max(abs(B[d]["base"] - M[d]["raw"]) for d in both)
        lk = [d for d in both if d >= "20260101"]
        print("  %s 시험대 %d일 · 나 %d일 · 한쪽에만 %s · 산 값 최대 차 %.6f원 · 넣는 돈 최대 차 %.6f · 종가 매도(넣은 돈 대비) 최대 차 %.6f%%p · 2026년 %d일 계좌 대비 합 시험대 %+.3f / 나 %+.3f" % (
            code, len(B), len(M), sorted(set(B) ^ set(M))[:6], dpx, dw, db, len(lk), sum(B[d]["w"] * B[d]["base"] for d in lk), sum(M[d]["base"] for d in lk)))


def c2():
    print("== 2 검증자의 날마다 값과 내 계산")
    for nm, kw, lo, hi, f in (("x9b 잠근", dict(legs=("P",), thr=0.0), *C.LOCK, "r2_legsexit_x9b_lock.csv"),
                              ("pg10 잠근", dict(legs=("PG",), thr=None), *C.LOCK, "r2_legsexit_pg10_lock.csv"),
                              ("x9b 찾는", dict(legs=("P",), thr=0.0), *C.FIND, "r2_legsexit_x9b_find.csv"),
                              ("pg10 찾는", dict(legs=("PG",), thr=None), *C.FIND, "r2_legsexit_pg10_find_233740.csv")):
        G = [g for g in C.days("233740", 1.0, lo, hi) if g["go"]]
        rows, hit = C.rule_rows(G, **kw)
        V = C.read(os.path.join(C.OUT, f))
        M = {d: (x, y) for (d, x, y) in rows}
        both = sorted(set(V) & set(M))
        worst = max(both, key=lambda d: max(abs(M[d][0] - V[d][0]), abs(M[d][1] - V[d][1])))
        print("  %-9s 나 %d일 · 검증자 %d일 · 한쪽에만 %s · base 최대 차 %.5f · cand 최대 차 %.5f%%p(가장 다른 날 %s 나 %+.4f 검증자 %+.4f) | 나: %s" % (
            nm, len(M), len(V), sorted(set(M) ^ set(V))[:5], max(abs(M[d][0] - V[d][0]) for d in both), max(abs(M[d][1] - V[d][1]) for d in both),
            worst, M[worst][1], V[worst][1], C.brief(rows)))
        # 맞춤 없이(233740은 일봉이 실제 값이라 맞출 까닭이 없다)
        r0, _ = C.rule_rows(G, align=False, **kw)
        print("            맞춤 없이(k = 1): %s" % C.brief(r0))
    # 얼린 쪽의 잠근 기간 값(검증자가 얼린 스크립트를 돌려 남긴 것)
    for nm, f, kw in (("x9b", "r2_legsexit_x9b_frozen_lock.csv", dict(legs=("P",), thr=0.0)), ("pg10", "r2_legsexit_pg10_frozen_lock.csv", dict(legs=("PG",), thr=None))):
        p = os.path.join(C.OUT, f)
        if not os.path.exists(p):
            continue
        V = C.read(p)
        G = [g for g in C.days("233740", 1.0, *C.LOCK) if g["go"]]
        M = {d: (x, y) for (d, x, y) in C.rule_rows(G, **kw)[0]}
        both = sorted(set(V) & set(M))
        print("  %-4s 얼린 스크립트의 잠근 기간 값과: 같이 %d일 · 한쪽에만 %s · base 최대 차 %.5f · cand 최대 차 %.5f%%p · 얼린 합 %+.2f → %+.2f" % (
            nm, len(both), sorted(set(M) ^ set(V))[:5], max(abs(M[d][0] - V[d][0]) for d in both), max(abs(M[d][1] - V[d][1]) for d in both),
            sum(v[0] for v in V.values()), sum(v[1] for v in V.values())))


def hand(d, code="233740", sell10=True):
    """한 날을 원자료부터 한 줄씩."""
    D = C.daily(code)
    i = next(j for j, r in enumerate(D) if r[0] == d)
    pup, ag = C.judge_vals()
    P, Y = pup[d], ag[d[:4]]
    print("  [%s %s]" % (code, d))
    print("    판단 값(그날 9시 시가까지): pup2 %.4f · gap %+.3f · vol5 %.3f → gap ÷ vol5 %+.3f | 그해 기준 a %.2f · g %.2f → 다리 %r" % (
        P["pup2"], P["gap"], P["vol5"], P["gap"] / P["vol5"], Y["a"], Y["g"], C.leg(d)))
    prev = D[i - 5:i]
    rng = [(h - l) / o * 100 for (_, o, h, l, _) in prev]
    v5 = sum(rng) / 5
    print("    직전 5거래일(%s ~ %s)의 (고 − 저) ÷ 시가 %%: %s → v5 %.4f" % (prev[0][0], prev[-1][0], " ".join("%.3f" % x for x in rng), v5))
    y = d[:4]
    allr = [(D[j][0], sum((D[m][2] - D[m][3]) / D[m][1] * 100 for m in range(j - 5, j)) / 5) for j in range(5, len(D))]
    xs = sorted(v for (dd, v) in allr if str(int(y) - 2) <= dd[:4] < y)
    med = (xs[len(xs) // 2] + xs[(len(xs) - 1) // 2]) / 2
    w = min(1.0, med / v5)
    o, c = D[i][1], D[i][4]
    tk = C.tick(o)
    px = o * (1 + (0.027 * v5 + 0.5 * tk / o * 100) / 100)
    print("    평소 폭(%d ~ %d년의 v5 %d개의 가운데 값) %.4f → 넣는 돈 w = min(1, %.4f ÷ %.4f) = %.4f" % (int(y) - 2, int(y) - 1, len(xs), med, med, v5, w))
    print("    일봉 시가 %.0f · 종가 %.0f · 한 칸 %.0f → 산 값 px = %.0f × (1 + (0.027 × %.4f + %.4f)%%) = %.3f" % (o, c, tk, o, v5, 0.5 * tk / o * 100, px))
    fee = 0.00015
    base = (c * (1 - fee) / (px * (1 + fee)) - 1) * 100
    print("    종가 매도: (%.0f × 0.99985) ÷ (%.3f × 1.00015) − 1 = %+.4f%% → 계좌 대비 %+.4f%%" % (c, px, base, w * base))
    H = C.hour_raw(code).get(d, {})
    M = C.min_raw(code).get(d, {})
    print("    1시간봉: " + " · ".join("%s %.0f→%.0f" % (t, H[t][0], H[t][3]) for t in sorted(H)))
    if M:
        print("    1분봉: 0900 시가 %.0f · 0959 종가 %.0f · 1000 시 %.0f 고 %.0f 저 %.0f 종 %.0f · 1519 종가 %s · 1530 %s" % (
            M["0900"][0] if "0900" in M else float("nan"), M["0959"][3] if "0959" in M else float("nan"),
            *(M["1000"] if "1000" in M else (float("nan"),) * 4), M.get("1519", (0, 0, 0, float("nan")))[3], M.get("1530", (0, 0, 0, float("nan")))[3]))
    if sell10 and "0900" in H:
        v = H["0900"][3]
        k = o / H[min(H)][0]
        s = (v - C.tick(v)) * k
        cand = (s * (1 - fee) / (px * (1 + fee)) - 1) * 100
        print("    10시 값 %.0f(배율 %.5f) %s 산 값 %.3f → 10시 매도 값 %.3f: %+.4f%% → 계좌 대비 %+.4f%% (종가 매도와의 차 %+.4f%%p)" % (
            v, k, "≥" if v * k >= px else "<", px, s, cand, w * cand, w * (cand - base)))


def c3():
    print("== 3 손으로 두 날(+ 가장 나쁜 날)")
    hand("20260130")     # x9b가 걸린 날(상반기)
    hand("20261127")     # x9b가 가장 크게 진 날(하반기)
    hand("20260126")     # pg10이 걸린 날
    hand("20260402")     # 기준의 가장 나쁜 날


def c5():
    print("== 5 값 맞춤: 일봉 시가 ≠ 첫 장중 봉의 시가인 날(2024-01 ~ 2026-12-24), 9시 봉이 빠진 날")
    for code in ("233740", "122630", "229200", "233160"):
        G = C.days(code, 1.0, "20240101", "20261224")
        H, M = C.hour_raw(code), C.min_raw(code)
        badh, badm, noh, late = [], [], [], []
        for g in G:
            B = H.get(g["d"])
            if not B:
                noh.append(g["d"])
                continue
            if min(B) != "0900":
                late.append((g["d"], min(B), g["leg"]))
            k = g["o"] / B[min(B)][0]
            if abs(k - 1) > 2e-4:
                badh.append((g["d"], round((1 / k - 1) * 100, 2), g["leg"]))
            Bm = M.get(g["d"])
            if Bm and abs(g["o"] / Bm[min(Bm)][0] - 1) > 2e-4:
                badm.append((g["d"], round((Bm[min(Bm)][0] / g["o"] - 1) * 100, 2), g["leg"]))
        if code in ("233740", "122630"):
            print("  %s 1시간봉 첫 시가가 일봉 시가와 0.02%% 넘게 다른 날 %d: %s" % (code, len(badh), badh))
            print("  %s 1분봉 첫 시가가 일봉 시가와 다른 날 %d: %s" % (code, len(badm), badm[:10]))
        else:
            ks = sorted(x[1] for x in badh)
            print("  %s (분배금 종목) 1시간봉과 일봉 시가가 다른 날 %d · 차이 %% 범위 %s ~ %s" % (code, len(badh), ks[0] if ks else 0, ks[-1] if ks else 0))
        print("  %s 1시간봉이 없는 날 %d %s · 첫 봉이 9시가 아닌 날 %s" % (code, len(noh), noh[:5], late))


def c6():
    print("== 6 잠근 기간의 범위와 2026년 산 날")
    A = C.days("233740", 1.0, "20260101", "20261231")
    G = [g for g in A if g["go"]]
    pup, ag = C.judge_vals()
    print("  2026년 거래일 %d(%s ~ %s) · 판단 값 없는 날 %s · 산 날 %d(%s ~ %s) · 다리 %s · 상반기 %d · 하반기 %d" % (
        len(A), A[0]["d"], A[-1]["d"], [g["d"] for g in A if g["leg"] is None], len(G), G[0]["d"], G[-1]["d"],
        {k: sum(g["leg"] == k for g in G) for k in ("P", "PG", "G")}, sum(g["d"] <= "20260630" for g in G), sum(g["d"] > "20260630" for g in G)))
    near = [g for g in A if g["leg"] == "" and (abs(pup[g["d"]]["pup2"] - 0.58) < 0.01 or abs(pup[g["d"]]["gap"] / pup[g["d"]]["vol5"] - 0.5) < 0.05)]
    print("  기준에 아슬아슬하게 못 미친 쉬는 날(pup2 0.57 ~ 0.58 또는 간격 0.45 ~ 0.5) %d일: %s" % (len(near), [g["d"] for g in near][:20]))
    print("  1월 첫 산 날 앞(01-02 ~ 01-22)의 pup2 최고 %.4f · 간격 ÷ 폭 최고 %.3f" % (
        max(pup[g["d"]]["pup2"] for g in A if g["d"] < "20260123"), max(pup[g["d"]]["gap"] / pup[g["d"]]["vol5"] for g in A if g["d"] < "20260123")))


if __name__ == "__main__":
    which = sys.argv[1:] or ["1", "2", "3", "5", "6"]
    for k in which:
        {"1": c1, "2": c2, "3": c3, "5": c5, "6": c6}[k]()
