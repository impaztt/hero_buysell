"""팀 9 셋째 바퀴 · legs 반박의 덧붙임: '덜 잃는 쪽' 선의 속(줄어든 폭의 구간 · 하루 흔들림), 아슬아슬한 날, 가르려면 필요한 날 수. 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_legs_refute_extra
"""
import math
import statistics as st

from sim.t9 import r3_legs_refute_core as C


def dd_window(xs, ds):
    peak = cum = worst = 0.0
    pk_d = lo_d = st_d = ds[0]
    for d, x in zip(ds, xs):
        cum += x
        if cum > peak:
            peak, pk_d = cum, d
        if cum - peak < worst:
            worst, st_d, lo_d = cum - peak, pk_d, d
    return worst, st_d, lo_d


def main():
    G = [g for g in C.days("233740", 1.0, *C.LOCK) if g["go"]]
    for cid, legs, thr in (("x9b", ("P",), 0.0), ("pg10", ("PG",), None)):
        rows, hit = C.rule_rows(G, legs=legs, thr=thr)
        ds = [r[0] for r in rows]
        b, c = [r[1] for r in rows], [r[2] for r in rows]
        wb, wc = dd_window(b, ds), dd_window(c, ds)
        inwin = [h["d"] for h in hit if wb[1] < h["d"] <= wb[2]]
        print("[%s] 줄어든 폭: 기준 %+.2f(%s 뒤 ~ %s) → 후보 %+.2f(%s 뒤 ~ %s) · 기준의 폭 구간 안에서 걸린 날 %d %s" % (cid, wb[0], wb[1], wb[2], wc[0], wc[1], wc[2], len(inwin), inwin))
        print("     하루 흔들림(표준편차) %.3f → %.3f · 손실 난 날의 합 %+.2f → %+.2f · 손실 난 날 수 %d → %d · 가장 나쁜 5일의 합 %+.2f → %+.2f" % (
            st.stdev(b), st.stdev(c), sum(x for x in b if x < 0), sum(x for x in c if x < 0), sum(x < 0 for x in b), sum(x < 0 for x in c), sum(sorted(b)[:5]), sum(sorted(c)[:5])))
        wd = min(rows, key=lambda r: r[1])
        g = next(g for g in G if g["d"] == wd[0])
        v = C.value_at("233740", g)
        print("     기준의 가장 나쁜 날 %s(다리 %s) %+.2f → %+.2f · 10시 값 %.0f %s 산 값 %.1f" % (wd[0], g["leg"], wd[1], wd[2], v[0], "≥" if v[0] >= g["px"] else "<", g["px"]))
        df = [h["cand"] - h["base"] for h in hit]
        m, sd = st.mean(df), st.stdev(df)
        need2 = (2.0 * sd / abs(m)) ** 2 if m else float("inf")
        need3 = (3.63 * sd / abs(m)) ** 2 if m else float("inf")
        print("     걸린 날 %d일의 차이: 평균 %+.3f · 표준편차 %.3f → 이 크기가 진짜라 해도 t 2.0에 걸린 날 %.0f일(한 해 %d일씩 %.0f해), 시험 355번 문턱 t 3.63에 %.0f일" % (
            len(df), m, sd, need2, len(df), need2 / len(df), need3))
        top = sorted(hit, key=lambda h: -(h["cand"] - h["base"]))
        print("     가장 크게 이긴 3일 " + " · ".join("%s %+.2f" % (h["d"], h["cand"] - h["base"]) for h in top[:3]) + " | 가장 크게 진 3일 " + " · ".join("%s %+.2f" % (h["d"], h["cand"] - h["base"]) for h in top[-3:]))
    # x9b: 조건(10시 값 ≥ 산 값)이 아슬아슬한 날
    P = [g for g in G if g["leg"] == "P"]
    near = []
    for g in P:
        v = C.value_at("233740", g)
        if v:
            z = (v[0] / g["px"] - 1) * 100
            if abs(z) < 0.5:
                near.append((g["d"], round(z, 2), round(z / g["v5"], 3)))
    print("[x9b] 10시 값이 산 값의 ±0.5%% 안인 P 날(산 값이 호가 몇 칸만 달라도 판정이 바뀐다) %d / %d일: %s" % (len(near), len(P), near))


if __name__ == "__main__":
    main()
