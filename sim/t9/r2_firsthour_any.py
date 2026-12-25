#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · firsthour: 닫은 규칙을 아무 기간에나 다시 내 보는 도구(얼린 후보가 아니다. 이 갈래의 얼린 후보는 0개). 주문 없음.

  python3 -m sim.t9.r2_firsthour_any --rule FA2_below_k000 --from 20231221 --to 20251231 --csv 파일 [--code 233740 --frac 1.0]
  run(a, b, rule, code, frac) → [(날, base, cand)] (계좌 대비 %)

규칙 이름(등록부와 같다): FA0_T10 · FA1_dip_k02 · FA2_below_k000 · FA3_above_k000 · FG_lim_k02_U10 (1시간봉, 맞춘 값)
                        FCAd_lim050_skip · FCDd_lim050_skip · FBd_G_k025_skip (일봉)
탐색자는 잠금(1시간봉 ~ 20251231, 일봉 ~ 20250630) 밖으로 돌리지 않았다. 잠근 기간에 대 보는 것은 검증자의 몫이다.
"""
import argparse
import csv

from sim.t9 import r2_firsthour_lib as L

inA = lambda u: u["fz"] is not None and u["fz"] < -0.5
inD = lambda u: u["nb_prev"]
RULES = {
    "FA0_T10": (True, L.mk_add(L.c_true)), "FA1_dip_k02": (True, L.mk_add(L.c_dip(0.2))), "FA2_below_k000": (True, L.mk_add(L.c_below(0.0))),
    "FA3_above_k000": (True, L.mk_add(L.c_above(0.0))), "FG_lim_k02_U10": (True, L.mk_dip_limit(0.2, "1000")),
    "FCAd_lim050_skip": (False, L.mk_entry(inA, 0.5, "skip", daily=True)), "FCDd_lim050_skip": (False, L.mk_entry(inD, 0.5, "skip", daily=True)),
    "FBd_G_k025_skip": (False, L.mk_entry(lambda u: u["leg"] == "G", 0.25, "skip", daily=True)),
}


def run(a, b, rule="FA2_below_k000", code="233740", frac=1.0):
    hours, fn = RULES[rule]
    U = [u for u in L.load(code, frac, a, b, hours=hours) if u["go"]]
    if hours:
        U = [u for u in U if u["bars"] and L.at(u, "1000") is not None]
    return [(r[0], r[1], r[2]) for r in L.rows_of(U, fn)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", default="FA2_below_k000", choices=sorted(RULES))
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--code", default="233740")
    ap.add_argument("--frac", type=float, default=1.0)
    ap.add_argument("--csv")
    p = ap.parse_args()
    rows = run(p.a, p.b, p.rule, p.code, p.frac)
    if p.csv:
        with open(p.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d, x, y in rows:
                w.writerow([d, "%.5f" % x, "%.5f" % y])
    print("%s %s %s ~ %s: %d일 · base %+.2f%% → cand %+.2f%% (차이 %+.2f%%p)" % (p.rule, p.code, p.a, p.b, len(rows), sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[2] - r[1] for r in rows)))


if __name__ == "__main__":
    main()
