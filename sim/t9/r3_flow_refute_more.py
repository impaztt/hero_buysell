"""팀 9 셋째 바퀴 · flow 묶음 반박자 — 남은 확인(판단 파일의 간격이 일봉과 다른 날 · 수급이 0인 줄 · 다리별 사실 · 뽑힌 날이 몰려 있는가). 주문 없음 · 읽기만.

여기의 '다리별' 값은 잠근 기간을 연 뒤에 가른 것이다(반박자가 본 뒤의 갈래). 후보를 고쳐 되게 하려는 것이 아니고, 얼린 후보의 차이가 어디서 나왔는지를 적어 두려는 것이다.

  python3 -m sim.t9.r3_flow_refute_more
"""
import random
import statistics as st

from sim.t9 import r3_flow_refute_lib as L

A, B = L.LOCK_A, L.LOCK_B


def main():
    F = L.Flow(B)
    D = L.Day("233740", 1.0, B)
    ds = D.d
    f0 = lambda d: (F.fz(d) is not None and F.fz(d) < -0.5)

    print("[1] 판단 파일의 간격이 일봉에서 낸 간격과 0.05%p 넘게 다른 날(2021 ~ 2026)")
    bad = []
    for i, d in enumerate(ds):
        if d < "20210101" or d not in D.P or D.P[d].get("gap") is None:
            continue
        gap = (D.B[d][0] / D.B[ds[i - 1]][3] - 1) * 100.0
        if abs(gap - D.P[d]["gap"]) > 0.05:
            bad.append((d, gap, D.P[d]["gap"], D.B[d][0], D.B[ds[i - 1]][3], ds[i - 1]))
    print("  %d일" % len(bad))
    for x in bad[:12]:
        j = D.judge(x[0])
        q = D.plan.get(x[0][:4]) or {"a": 0.58, "g": 99.0}
        v5 = D.v5[x[0]]
        print("    %s: 일봉 %+.3f%%(시가 %.0f ÷ %s 종가 %.0f) · 판단 파일 %+.3f%% · 판정 %s(파일) / 일봉으로는 %s · 산 날인가 %s"
              % (x[0], x[1], x[3], x[5], x[4], x[2], j[1], "G 조건 %s" % (x[1] / v5 >= q["g"]), j[0]))

    print("[2] 수급이 0인 줄(2019 ~)과 그 줄을 '전날'로 쓴 날")
    for name in ("KOSDAQ", "FUT"):
        X, ks = F.series(name, "foreign")
        for k in ks:
            if k >= "20190101" and X[k] == 0:
                i = ds.index(k)
                nxt = ds[i + 1] if i + 1 < len(ds) else None
                j = D.judge(nxt) if nxt else None
                print("    %s %s = 0 → 다음 거래일 %s 산 날인가 %s" % (name, k, nxt, j[0] if j else None))

    print("[3] 다리별 사실(반박자가 잠근 기간을 연 뒤에 가른 것 — 근거가 아니라 기록)")
    for nm, a, b in (("옛 2019 ~ 2020", "20190101", "20201231"), ("찾는 2021-01 ~ 2025-06", L.FIND_A, L.FIND_B), ("잠근 2025-07 ~ 2026-12", A, B)):
        R = D.rows(a, b)
        for legs, tag in ((("P",), "P만 줄임"), (("G", "PG"), "G · PG만 줄임"), (("P", "G", "PG"), "얼린 후보(모두)")):
            T = L.apply(R, lambda d, legs=legs: f0(d) and D.judge(d)[1] in legs)
            s = L.summ(T)
            print("  %-22s %-14s 줄인 날 %2d · 차이 %+6.2f%%p (t %+.2f) · 폭 %.2f → %.2f · 가장 나쁜 날 %+.2f → %+.2f" % (nm, tag, s["cut"], s["diff"], s["t"], s["mdd_b"], s["mdd_c"], s["worst_b"], s["worst_c"]))

    print("[4] 줄인 날이 몰려 있는가 — 잠근 기간 16일의 달별 수와, 얼린 깃발이 켜진 날(모든 거래일)의 비율")
    R = D.rows(A, B)
    cut = [r["d"] for r in R if r["go"] and f0(r["d"])]
    by = {}
    for d in cut:
        by[d[:6]] = by.get(d[:6], 0) + 1
    print("  달별: " + " · ".join("%s %d" % (k, v) for k, v in sorted(by.items())))
    allf = [r["d"] for r in R if f0(r["d"])]
    buys = [r for r in R if r["go"]]
    print("  깃발이 켜진 날: 모든 거래일 %d/%d(%.0f%%) · 산 날 %d/%d(%.0f%%) · 쉰 날 %d/%d(%.0f%%)" % (len(allf), len(R), 100 * len(allf) / len(R), len(cut), len(buys), 100 * len(cut) / len(buys),
          len(allf) - len(cut), len(R) - len(buys), 100 * (len(allf) - len(cut)) / (len(R) - len(buys))))
    RF = D.rows(L.FIND_A, L.FIND_B)
    allf2 = sum(1 for r in RF if f0(r["d"])); b2 = [r for r in RF if r["go"]]; c2 = sum(1 for r in b2 if f0(r["d"]))
    print("  찾는 기간: 모든 거래일 %d/%d(%.0f%%) · 산 날 %d/%d(%.0f%%)" % (allf2, len(RF), 100 * allf2 / len(RF), c2, len(b2), 100 * c2 / len(b2)))

    print("[5] 넣는 돈이 이미 작았던 날 — 줄인 16일의 넣는 비율(w)과 계좌 대비 아낀 값")
    for r in R:
        if r["go"] and f0(r["d"]):
            print("    %s %-2s w %.3f 넣은 돈 대비 %+7.2f%% → 계좌 대비 %+6.2f → 절반이면 차이 %+.2f" % (r["d"], r["leg"], r["w"], r["ret"], r["base"], -0.5 * r["base"]))
    lose = [r for r in R if r["go"] and f0(r["d"]) and r["base"] < 0]
    win = [r for r in R if r["go"] and f0(r["d"]) and r["base"] > 0]
    print("  진 날 %d일: 넣은 돈 대비 합 %+.2f%% · 평균 w %.2f · 계좌 대비 아낀 것 %+.2f%%p | 이긴 날 %d일: 넣은 돈 대비 합 %+.2f%% · 평균 w %.2f · 놓친 것 %+.2f%%p"
          % (len(lose), sum(r["ret"] for r in lose), st.mean(r["w"] for r in lose), -0.5 * sum(r["base"] for r in lose), len(win), sum(r["ret"] for r in win), st.mean(r["w"] for r in win), -0.5 * sum(r["base"] for r in win)))

    print("[6] 덜 잃는 선의 크기를 같은 돈으로 견주기 — 후보가 줄인 노출만큼 모든 산 날을 한결같이 줄였을 때(잠근 기간)")
    T0 = L.apply(R, f0)
    S0 = L.summ(T0)
    expo_b = sum(r["w"] for r in R if r["go"])
    expo_c = sum(r["w"] * (0.5 if f0(r["d"]) else 1.0) for r in R if r["go"])
    k = expo_c / expo_b
    flat = [t[1] * k for t in T0]
    print("  넣은 돈의 합(비율의 합): 기준 %.2f → 후보 %.2f (× %.3f) · 한결같이 × %.3f: 합 %+.2f · 폭 %.2f · 가장 나쁜 날 %+.2f | 후보: 합 %+.2f · 폭 %.2f · 가장 나쁜 날 %+.2f"
          % (expo_b, expo_c, k, k, sum(flat), L.mdd(flat), min(flat), S0["cand"], S0["mdd_c"], S0["worst_c"]))
    df = [t[2] - f for t, f in zip(T0, flat)]
    print("  후보 − 한결같이 줄인 선: %+.2f%%p (t %+.2f)" % (sum(df), L.tstat(df)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
