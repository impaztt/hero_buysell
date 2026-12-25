"""팀 9 셋째 바퀴 · legs 반박 (다)의 덧붙임: 2026년의 '모든 거래일'(쉬는 날은 샀다면)에서 같은 수의 날을 아무렇게나 골라 같은 처리. 주문 없음 · 읽기만.
다리(판정)가 하는 일이 있는지 본다: 후보가 고른 날이 아무 날보다 나은 자리에 있어야 한다.

  python3 -m sim.t9.r3_legs_refute_pool
"""
import random

from sim.t9 import r3_legs_refute_core as C

N = 2000


def main():
    rnd = random.Random(9)
    for nm, a, b in (("잠근 2026", *C.LOCK), ("상반기", C.H1[0], C.H1[1]), ("하반기", C.H2[0], "20261224"), ("찾는 2024 ~ 2025", *C.FIND)):
        A = C.days("233740", 1.0, a, b)
        X = []
        for g in A:
            v = C.value_at("233740", g)
            if v:
                X.append((g, C.sell_at(g, v) - g["base"], v[0] >= g["px"]))
        P = [x for x in X if x[0]["leg"] == "P"]
        PG = [x for x in X if x[0]["leg"] == "PG"]
        ax = sum(x[1] for x in P if x[2])
        ap = sum(x[1] for x in PG)
        r1 = sorted(sum(x[1] for x in rnd.sample(X, len(P)) if x[2]) for _ in range(N))
        r2 = sorted(sum(x[1] for x in rnd.sample(X, len(PG))) for _ in range(N))
        q = lambda s, p: s[int(p * (len(s) - 1))]
        print("[%s] 거래일 %d(10시 봉 있음) · P %d · PG %d" % (nm, len(X), len(P), len(PG)))
        print("   x9b  실제 %+.2f | 아무 %d일에 '10시에 이익이면 판다': 평균 %+.2f · 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f → 우연이 실제 이상인 비율 %.0f%%" % (
            ax, len(P), sum(r1) / N, q(r1, 0.5), q(r1, 0.05), q(r1, 0.95), 100.0 * sum(v >= ax for v in r1) / N))
        print("   pg10 실제 %+.2f | 아무 %d일을 10시에 판다: 평균 %+.2f · 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f → 우연이 실제 이상인 비율 %.0f%%" % (
            ap, len(PG), sum(r2) / N, q(r2, 0.5), q(r2, 0.05), q(r2, 0.95), 100.0 * sum(v >= ap for v in r2) / N))


if __name__ == "__main__":
    main()
