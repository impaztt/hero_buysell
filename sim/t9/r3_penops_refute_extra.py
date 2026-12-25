"""팀 9 셋째 바퀴 · penops 반박 — 덧셈: 가릴 수 있으려면 얼마나 쌓여야 하는가, 9:30 → 9:31의 한 분 차이, 산 날 대 쉬는 날. 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_penops_refute_extra
"""
import math
import statistics as st
import sys

from sim.t9 import r3_penops_refute_lib as L
from sim.t9.r3_penops_refute_ops1 import table, FIND, LOCK


def main():
    A, _ = table("229200", *LOCK, Ts=["0905", "0930", "0931", "1000"])
    F, _ = table("229200", *FIND, Ts=["0905", "0930", "0931", "1000"])
    G = [r for r in A if r["go"] and "0931" in r["c"]]
    print("## ops1 — 한 분 차이(9:30 → 9:31)가 합을 얼마나 흔드는가(잠근 기간 산 날)")
    dd = sorted(((r["c"]["0931"] - r["c"]["0930"], r["d"], r["pT"]["0930"], r["pT"]["0931"]) for r in G))
    print("  9:31 매수 − 9:30 매수의 합 %+.2f%%p · 가장 큰 세 날: %s" % (sum(x[0] for x in dd), " · ".join("%s %+.2f(%.0f → %.0f)" % (x[1], x[0], x[2], x[3]) for x in dd[:3])))
    for name, S in (("잠근", A), ("찾는", F), ("합쳐", F + A)):
        g = [r for r in S if r["go"] and "0930" in r["c"]]
        df = [r["c"]["0930"] - r["base"] for r in g]
        sd, m, bm = st.stdev(df), L.mean(df), L.mean([r["base"] for r in g])
        need_t2 = (2 * sd / abs(m)) ** 2 if m else float("inf")
        need80 = (2 * sd / (0.2 * bm)) ** 2 if bm > 0 else float("inf")
        print("  %s 산 날 %d: 하루 차이 평균 %+.4f · 표준편차 %.3f · 기준 하루 평균 %+.4f → 이 평균이 참이라면 t 2에 필요한 산 날 %.0f일 · '기준의 80%%'(하루 %.4f)를 t 2로 가르려면 %.0f일" % (
            name, len(g), m, sd, bm, need_t2, 0.2 * bm, need80))
    print("## ops1 — 9시 1분(실제) → 9:30의 움직임: 산 날 대 쉬는 날(둘 합쳐, 넣는 비율 없이 %)")
    S = [r for r in F + A if "0930" in r["pT"]]
    a = [(r["pT"]["0930"] / r["p901"] - 1) * 100 for r in S if r["go"]]
    b = [(r["pT"]["0930"] / r["p901"] - 1) * 100 for r in S if not r["go"]]
    se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
    print("  산 날 %d일 %+.3f%% · 쉬는 날 %d일 %+.3f%% · 차이 %+.3f%%p(웰치 t %+.2f)" % (len(a), L.mean(a), len(b), L.mean(b), L.mean(a) - L.mean(b), (L.mean(a) - L.mean(b)) / se))
    for T in ("0905", "1000"):
        a = [(r["pT"][T] / r["p901"] - 1) * 100 for r in S if r["go"] and T in r["pT"]]
        b = [(r["pT"][T] / r["p901"] - 1) * 100 for r in S if not r["go"] and T in r["pT"]]
        se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
        print("  9시 1분 → %s: 산 날 %+.3f%% · 쉬는 날 %+.3f%% · 차이 %+.3f%%p(웰치 t %+.2f)" % (T, L.mean(a), L.mean(b), L.mean(a) - L.mean(b), (L.mean(a) - L.mean(b)) / se))
    print("## ops1 — 9:30의 한 분(9:30:00 ~ 9:30:59)에 무슨 일이 있는가: 9:29 봉 종가 → 9:30 봉 시가 / 9:30 봉 시가 → 종가 / 거래량 9:30 봉 ÷ 9:29 봉")
    M = L.minute("229200", FIND[0], LOCK[1])
    for name, S in (("잠근 산 날", [d for d in sorted(M) if d >= LOCK[0] and L.go(d)]), ("잠근 쉬는 날", [d for d in sorted(M) if d >= LOCK[0] and not L.go(d)]),
                    ("찾는 산 날", [d for d in sorted(M) if d < LOCK[0] and L.go(d)]), ("찾는 쉬는 날", [d for d in sorted(M) if d < LOCK[0] and not L.go(d)])):
        S = [d for d in S if "0929" in M[d] and "0930" in M[d]]
        g = [(M[d]["0930"][0] / M[d]["0929"][3] - 1) * 100 for d in S]
        w = [(M[d]["0930"][3] / M[d]["0930"][0] - 1) * 100 for d in S]
        v = [M[d]["0930"][4] / max(1.0, M[d]["0929"][4]) for d in S]
        print("  %s %d일: 틈 %+.3f%%(t %+.1f) · 봉 안 %+.3f%%(t %+.1f, 오른 날 %d) · 거래량 %.2f배" % (name, len(S), L.mean(g), L.tstat(g), L.mean(w), L.tstat(w), sum(z > 0 for z in w), L.mean(v)))
    print("## ops2 — 일치 비율의 아래 끝이 80%를 넘으려면(모두 같다고 할 때 필요한 밤 수)")
    for n in (3, 11, 14, 29):
        print("  %d/%d → 아래 끝 %.0f%%" % (n, n, 100 * L.cp_lower(n, n)))
    print("  23/26 → %.0f%% · 41/44 → %.0f%% · 122/128 → %.0f%%" % (100 * L.cp_lower(23, 26), 100 * L.cp_lower(41, 44), 100 * L.cp_lower(122, 128)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
