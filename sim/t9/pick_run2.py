#!/usr/bin/env python3
"""팀 9 · pick 첫 바퀴(둘째 묶음): H8 밤 B의 종목, H3의 1분봉 실제 값(시가 → 9시 1분), 첫 1분 거래대금. 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 sim/t9/pick_run2.py [h8|slip|cap|all]
  1분봉만 되는 것은 2026-06-30까지만 본다(MIN_LOCK). 검증자는 T9_MIN_LOCK=99999999.
"""
import csv
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim.t9 import pick_lib as L  # noqa: E402

MIN_LOCK = os.environ.get("T9_MIN_LOCK") or "20260630"
KQ2, KS2, KQ1 = "233740", "122630", "229200"
TESTS = {"n": 0}


def tstat(v):
    return st.mean(v) / (st.stdev(v) / math.sqrt(len(v))) if len(v) > 2 and st.stdev(v) > 0 else 0.0


def h8(D):
    """밤 B(e4_nbv: 코스닥 지수 < −0.8 × 직전 5일 폭, 앞날 VIX ≥ 20)인 날 장 끝 → 다음 날 시가 단일가. 시험대를 그대로 돌려 'nb' 매매만 뽑는다."""
    DE = L._S["DE"]
    m = DE.load_strat(os.path.join(L.ROOT, "sim", "day_strats", "e4_nbv.py"))
    R = {}
    for code in (KQ2, KS2, KQ1):
        rows, legs, cnt = DE.run(m.make(dict(m.PARAMS, nb_code=code, nb_vt=False, nb_frac=1.0)), D, "gen")
        R[code] = {g["d0"]: g["ret"] for g in legs if g["tag"] == "nb"}
        TESTS["n"] += 1
    ds = sorted(set(R[KQ2]) & set(R[KS2]) & set(R[KQ1]))
    print("밤 B %d밤(2022-01 ~ %s), 넣은 돈 대비 %% (종가 + 반 칸 + 0.05%%에 사서 다음 날 시가 단일가):" % (len(ds), L.LOCK))
    for code, k, nm in ((KQ2, 1, "233740"), (KS2, 1, "122630"), (KQ1, 2, "229200 × 2(노출 맞춤)")):
        v = [k * R[code][d] for d in ds]
        print("  %-22s 평균 %+.3f%% · t %.2f · 이익 %d/%d · 합 %+.1f%% · 가장 나쁜 밤 %+.2f%%" % (nm, st.mean(v), tstat(v), sum(x > 0 for x in v), len(v), sum(v), min(v)))
    for code, k, nm in ((KS2, 1, "122630 − 233740"), (KQ1, 2, "229200 × 2 − 233740")):
        v = [k * R[code][d] - R[KQ2][d] for d in ds]
        print("  차이 %-20s 평균 %+.3f%%p · t %.2f" % (nm, st.mean(v), tstat(v)))
    os.makedirs(L.OUT, exist_ok=True)
    with open(os.path.join(L.OUT, "h8_night_codes.csv"), "w", encoding="utf-8") as f:
        f.write("d,base,cand\n")                                   # base = 233740, cand = 122630 (넣은 돈 대비 %, 밤마다)
        for d in ds:
            f.write("%s,%.6f,%.6f\n" % (d, R[KQ2][d], R[KS2][d]))


def minute(code):
    """{날: [(HHMM, 시, 고, 저, 종, 량)]} — MIN_LOCK까지만"""
    p = os.path.join(L.ROOT, "collect", "data", "kiwoom_min_%s.csv" % code)
    R = {}
    if not os.path.exists(p):
        return R
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d <= MIN_LOCK:
                R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return R


def slip(D):
    """시가 → 9시 1분의 실제 오름: 233740 대 229200(× 2 = 같은 노출). 09:01 봉의 시가(막 9시 1분이 된 때)와 그 봉의 고가(불리하게)."""
    M2, M1 = minute(KQ2), minute(KQ1)
    days = sorted(set(M2) & set(M1))
    rows = []
    for d in days:
        a = {t: (o, h) for t, o, h, _, _, _ in M2[d]}
        b = {t: (o, h) for t, o, h, _, _, _ in M1[d]}
        if "0900" not in a or "0901" not in a or "0900" not in b or "0901" not in b:
            continue                                                  # 늦게 여는 날(수능 · 새해 첫날)은 뺀다
        rows.append((d, L.go(D, d), (a["0901"][0] / a["0900"][0] - 1) * 100, (b["0901"][0] / b["0900"][0] - 1) * 100,
                     (a["0901"][1] / a["0900"][0] - 1) * 100, (b["0901"][1] / b["0900"][0] - 1) * 100))
    TESTS["n"] += 2
    DE = L._S["DE"]
    for lab, f in (("사는 날", lambda g: g is not None), ("쉬는 날", lambda g: g is None)):
        R = [r for r in rows if f(r[1])]
        if len(R) < 3:
            continue
        x2, x1 = [r[2] for r in R], [r[3] for r in R]
        h2, h1 = [r[4] for r in R], [r[5] for r in R]
        df = [r[2] - 2 * r[3] for r in R]
        dh = [r[4] - 2 * r[5] for r in R]
        mod2 = [DE.SLIP_K * D.vol5[KQ2][D.pos[r[0]]] + DE.half_tick(D.o[KQ2][D.pos[r[0]]]) for r in R]
        mod1 = [DE.SLIP_K * D.vol5[KQ1][D.pos[r[0]]] + DE.half_tick(D.o[KQ1][D.pos[r[0]]]) for r in R]
        print("%s %d일(%s ~ %s): 시가 → 09:01 봉의 시가  233740 %+.3f%% · 229200 %+.3f%%(× 2 = %+.3f%%) · 차이(233740 − 2 × 229200) %+.3f%%p t %.2f" % (
            lab, len(R), R[0][0], R[-1][0], st.mean(x2), st.mean(x1), 2 * st.mean(x1), st.mean(df), tstat(df)))
        print("     09:01 봉의 고가까지(불리하게)  233740 %+.3f%% · 229200 %+.3f%%(× 2 = %+.3f%%) · 차이 %+.3f%%p t %.2f | 모델 비용 233740 %.3f%% · 229200 %.3f%%(× 2 = %.3f%%)" % (
            st.mean(h2), st.mean(h1), 2 * st.mean(h1), st.mean(dh), tstat(dh), st.mean(mod2), st.mean(mod1), 2 * st.mean(mod1)))


def cap(D):
    """09:01 봉(산다면 이때)의 거래대금: 가운데 값 · 아래 10% 값(억 원). 넣을 돈 1,000만 · 1억 원이 그 몇 %인가(가운데 값 기준)."""
    print("09:01 한 봉의 거래대금(억 원, %s까지 받은 날):" % MIN_LOCK)
    for code in (KQ2, KS2, KQ1, "233160", "232080", "091160", "305720", "364980", "396500", "139260", "244580", "462330", "494310", "488080", "412570"):
        M = minute(code)
        v = sorted(c * q / 1e8 for d, B in M.items() for t, o, h, l, c, q in B if t == "0901")
        if len(v) < 20:
            print("  %s 자료 %d일 — 건너뜀" % (code, len(v)))
            continue
        med, lo = st.median(v), v[int(len(v) * 0.1)]
        nm = D.meta[code]["name"] if code in D.meta else code
        print("  %s %-22s %3d일 가운데 %7.2f · 아래 10%% %6.2f | 1,000만 원 = 가운데의 %5.1f%% · 1억 원 = %6.1f%% (아래 10%% 날에는 %6.1f%%)" % (
            code, nm[:22], len(v), med, lo, 0.1 / med * 100, 1.0 / med * 100, 1.0 / lo * 100 if lo > 0 else float("inf")))


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    D = L.load()
    F = {"h8": h8, "slip": slip, "cap": cap}
    for k in (F if what == "all" else what.split(",")):
        print("\n==== " + k)
        F[k](D)
    print("\n돌린 시험 수:", TESTS["n"])


if __name__ == "__main__":
    main()
