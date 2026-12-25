#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · firsthour: 칸 A(전날 외국인 매도) · 칸 D(밤 B를 들고 온 아침)의 '지정가 · 안 되면 쉼'을 해마다 · 옛 기간(2019 ~ 2020)으로 · 그냥 쉼과 견줘 본다. 일봉, 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.r2_firsthour_cells
등록부의 FC-A · FC-D(일봉)의 덧붙임: 이웃 값(k 0.25 · 0.75), 대조(그 칸을 그냥 쉼 · 절반), 옛 기간. 잠금 ~ 2025-06-30.
"""
import os
import sys

from sim.t9 import r2_firsthour_lib as L

F = lambda x, p=2: "%+.*f" % (p, x)


def main():
    if os.environ.get("DAY_EVAL_LOCK") != "20250630":
        sys.exit("DAY_EVAL_LOCK=20250630 을 걸고 돌린다")
    inA = lambda u: u["fz"] is not None and u["fz"] < -0.5
    inD = lambda u: u["nb_prev"]
    skip = lambda sel: (lambda u, cm=1: (0.0, 0.0) if sel(u) else L.r_base(u, cm))
    half = lambda sel: (lambda u, cm=1: (0.5 * u["w"] * L.base_unit(u, cm), 0.5 * u["w"]) if sel(u) else L.r_base(u, cm))
    n = 0
    for tag, sel in (("A", inA), ("D", inD)):
        rules = [("lim025_skip", L.mk_entry(sel, 0.25, "skip", daily=True)), ("lim050_skip", L.mk_entry(sel, 0.5, "skip", daily=True)), ("lim075_skip", L.mk_entry(sel, 0.75, "skip", daily=True)),
                 ("skip", skip(sel)), ("half", half(sel))]
        for code, frac in (("233740", 1.0), ("229200", 0.7), ("122630", 1.0)):
            for nm, a, b in (("옛 2019 ~ 2020", "20190101", "20201231"), ("본 2021 ~ 2025-06", "20210101", "20250630")):
                U = [u for u in L.load(code, frac, a, b, hours=False) if u["go"]]
                S = [u for u in U if sel(u)]
                print("\n칸 %s · %s · %s: 산 날 %d · 칸 %d일 · 칸의 base 한 단위 %s%% (t %s) · 저가가 px − 0.5폭 − 한 칸 아래로 간 날 %d" % (
                    tag, code, nm, len(U), len(S), F(sum(L.base_unit(u) for u in S) / max(1, len(S))), F(L.tstat([L.base_unit(u) for u in S]), 1),
                    sum(1 for u in S if u["l"] <= L.fl(L.px_of(u) * (1 - 0.5 * u["v5"] / 100), u["tk"]) - u["tk"])))
                for rn, fn in rules:
                    rows = L.rows_of(U, fn)
                    s = L.summarize(rows, years=())
                    n += 1
                    yrs = {}
                    for r in rows:
                        yrs[r[0][:4]] = yrs.get(r[0][:4], 0.0) + r[2] - r[1]
                    if code == "233740":
                        L.write_csv("FC%sd_%s_%s_%s" % (tag, rn, code, a[:4]), rows)
                    print("   %-12s base %s (t %s, 바뀐 날 %d) | 비용 두 배 %s | 좋은 10일 빼면 %s | 나쁜 날 %s(%s) 폭 %s(%s) | 해마다 %s" % (
                        rn, F(s["diff"]), F(s["t"], 1), s["changed"], F(s["diff_cost2"]), F(s["diff_ex10"]), F(s["worst"]), F(s["worst_base"]), F(s["mdd"]), F(s["mdd_base"]),
                        " ".join("%s %s" % (y[2:], F(v, 1)) for y, v in sorted(yrs.items()))))
    print("\n돌린 시험 %d가지" % n)


if __name__ == "__main__":
    main()
