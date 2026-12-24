#!/usr/bin/env python3
"""팀 5 · f1 후보 2: 금리를 더한 판단 값(t5_f1_rates.py)으로, 오를 가능성 기준을 0.58 → 0.55로 한 칸 낮춰 들어가는 날을 늘린다. 간격 기준 · 넣는 돈 · 비용은 지금 규칙 그대로.

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/day_strats/t5_f1_rates55.py                 찾은 기간
  T5_ROLE=verify PYTHONPATH=. uv run … python sim/day_strats/t5_f1_rates55.py                                               처음 보는 기간까지
daily(kind) → {날: 계좌 %}, extra(kind) → 지금 규칙 낮 층과의 차이(t5lib.add에 넣는다). kind: gen_day · pen
"""
import importlib.util
import os
import statistics as st

_s = importlib.util.spec_from_file_location("t5_f1_rates", os.path.join(os.path.dirname(os.path.abspath(__file__)), "t5_f1_rates.py"))
Z = importlib.util.module_from_spec(_s)
_s.loader.exec_module(Z)
A0 = 0.55


def daily(kind="gen_day", cost2=False, a="20220101"):
    return Z.daily(kind, True, "fixed", cost2, a, a0=A0)


def extra(kind="gen_day", cost2=False):
    return Z.extra(kind, "fixed", cost2, a0=A0)


if __name__ == "__main__":
    R, P = Z.trades(), Z.pups(True)
    for a, b in (("20220101", "20250630"),) + (() if Z.EXPLORE else (("20250701", "99999999"), ("20220101", "99999999"))):
        f = lambda o: {d: v for d, v in o.items() if a <= d <= b}
        n = sum(a <= d <= b for d in P)
        print("== %s ~ %s" % (a, b))
        Z.show("지금 규칙 0.58", f(Z.daily(added=False)), n)
        Z.show("지금 재료로 0.55", f(Z.daily(added=False, a0=A0)), n)
        Z.show("금리 0.58", f(Z.daily()), n)
        Z.show("금리 0.55(후보 2)", f(daily()), n)
        Z.show("  비용 두 배", f(daily(cost2=True)), n)
        Z.show("  퇴직연금 229200 70%", f(daily("pen")), n)
        new = [R[d][0] for d in f(daily()) if d not in Z.daily()]
        if len(new) > 2:
            print("  더 들어간 날(0.55 ~ 0.58) %d일 한 번 %+.2f%% t %+.1f" % (len(new), st.mean(new), st.mean(new) / st.stdev(new) * len(new) ** 0.5))
        Z.T.add("gen", extra(), a, b, name="추천에 바꿔 넣음")
        Z.T.add("pen", extra("pen"), a, b, name="퇴직연금에 바꿔 넣음")
