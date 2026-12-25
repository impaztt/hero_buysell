"""팀 9 · exit — 따로 짠 계산(sim/t9/exit_carry.py)과 시험대 전략(sim/day_strats/t9_exit_carry.py)을 날마다 맞댄다. 주문 없음.
같은 조건으로 맞추려고 여기서는 밤 B와 겹친 밤을 빼지 않고(skip_nb=False) 넘긴 것을 줄여 팔지 않는다(trim=False).
그리고 '밤 B와 겹친 밤을 넣으면 좋아 보인다'를 숫자로 적는다(그 차이는 새 자리가 아니라 이미 쓰는 밤 B의 크기다).

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_parity
"""
import os

from sim import day_eval as DE
from sim.t9 import exit_carry as C
from sim.t9 import exit_lib as L


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    U = L.days("233740", 1.0, "20210101", L.LOCK_DAY)
    m = DE.load_strat(os.path.join(os.path.dirname(DE.__file__), "day_strats", "t9_exit_carry.py"))
    rules = {"none": None, "always": lambda k, U: "judge",
             "gap": lambda k, U: "judge" if U[k]["leg"] in ("G", "PG") else None,
             "prev": lambda k, U: "judge" if k > 0 and U[k - 1]["go"] else None,
             "pup": lambda k, U: "judge" if U[k]["pup2"] >= U[k]["a"] + 0.03 else None}
    base, _ = C.simulate(U, None)
    tb = L.compound([r for _, r in base])
    for nm, rule in rules.items():
        rows, _, _ = DE.run(m.make(dict(m.PARAMS, rule=nm)), L.D(), "gen", "20210101", L.LOCK_DAY)
        mine, nights = C.simulate(U, rule, skip_nb=False, trim=False)
        skip, n2 = C.simulate(U, rule, skip_nb=True, trim=True)
        bad = sum(1 for (d, r), x in zip(mine, rows) if d != x[0] or abs(r - x[1]) > 1e-7)
        nb = [n for n in nights if n["nb"]]
        print("%-7s 시험대 %+8.2f%% · 여기(같은 조건) %+8.2f%% · 다른 날 %d / %d | 밤 B와 겹친 밤 %2d(넣은 돈 대비 평균 %+.2f%%, 계좌 합 %+.2f) → 그 밤을 빼면 %+8.2f%% (기준선 %+.2f%%)" % (
            nm, L.compound([x[1] for x in rows]), L.compound([r for _, r in mine]), bad, len(rows), len(nb),
            sum(n["night"] for n in nb) / len(nb) if nb else 0.0, sum(n["H"] * n["night"] for n in nb), L.compound([r for _, r in skip]), tb))


if __name__ == "__main__":
    main()
