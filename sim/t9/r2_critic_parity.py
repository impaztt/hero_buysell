"""critic: 내 산 날 · 산 값 · 넣는 돈이 시험대(sim.day_eval + base_cal2, sim.exit_study.buy_days)와 날마다 같은지 맞댄다(잠근 날 앞에서만).

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.r2_critic_parity
"""
import os
import sys

from sim.t9 import r2_critic_lib as C


def main():
    if os.environ.get("DAY_EVAL_LOCK") != C.LOCK_D:
        sys.exit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % C.LOCK_D)
    from sim import exit_study as X
    for code, frac, acct in (("233740", 1.0, "gen"), ("229200", 0.7, "pen"), ("122630", 1.0, "gen"), ("091160", 1.0, "gen")):
        T = X.buy_days(code, frac, acct, a="20210101", b=C.LOCK_D)
        M = C.buy_days(C.Etf(code, C.LOCK_D), frac, "20210101", C.LOCK_D)
        td, md = {g["d"]: g for g in T}, {g["d"]: g for g in M}
        both = sorted(set(td) & set(md))
        dpx = max((abs(td[d]["px"] / md[d]["px"] - 1) * 100 for d in both), default=0)
        dw = max((abs(td[d]["w"] - md[d]["w"]) for d in both), default=0)
        db = max((abs(td[d]["base"] - md[d]["base"]) for d in both), default=0)
        print("%s %s %.1f: 시험대 %d일 · 내 계산 %d일 · 시험대에만 %d · 내 것에만 %d · 가장 큰 차이 px %.6f%% · w %.6f · base %.6f%%p · 합(w × base) 시험대 %+.3f / 내 것 %+.3f" % (
            code, acct, frac, len(T), len(M), len(set(td) - set(md)), len(set(md) - set(td)), dpx, dw, db,
            sum(g["w"] * g["base"] for g in T), sum(g["w"] * g["base"] for g in M)))
        if set(td) ^ set(md):
            print("   다른 날:", sorted(set(td) ^ set(md))[:10])


if __name__ == "__main__":
    main()
