"""팀 9 · exit — 다리 × 그 시각의 손익 부호 → 남은 하루(X9), 높은 pup2 밤의 옛 기간 확인(X7 덧붙임). 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_legstate
"""
import json
import os

from sim import exit_study as X
from sim.t9 import exit_lib as L
from sim.t9 import exit_shape as SH
from sim.t9.exit_carry import old_nights


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    res, tests = {}, 0
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        G = SH.buy_days(code, frac)
        P, _ = SH.paths_for(code, G)
        G = [g for g in G if g["d"] in P]
        R = SH.rets(G, P)
        print("\n%s %.0f%% · 산 날 %d일(1시간봉 ~ %s)" % (code, frac * 100, len(G), L.LOCK_HOUR))
        res[code] = {}
        for lab, pick in (("P", lambda g: g["leg"] == "P"), ("G + PG", lambda g: g["leg"] in ("G", "PG"))):
            for t in ("1000", "1200"):
                for sg, ok in (("손실", lambda z: z < 0), ("이익", lambda z: z >= 0)):
                    rest, diff = [], []
                    for g in G:
                        if not pick(g):
                            continue
                        c = next((b[4] for b in P[g["d"]] if b[0] == t), None)
                        if c is None or not ok(c / g["px"] - 1):
                            continue
                        rest.append((g["c"] / c - 1) * 100)
                        diff.append(R[g["d"]][t] - R[g["d"]]["close"])
                    s, d = L.tstat(rest), L.tstat(diff)
                    tests += 1
                    print("  %-7s %s시에 %s  남은 하루 %s | 그때 팔면 종가 매도 대비 계좌 합 %+.2f%%p(t %+.1f)" % (lab, t[:2], sg, L.fmt(s), d["sum"], d["t"]))
                    res[code]["%s %s %s" % (lab, t, sg)] = {"rest": s, "diff": d}
        rows = []
        for g in G:
            c = next((b[4] for b in P[g["d"]] if b[0] == "1000"), None)
            hit = g["leg"] == "P" and c is not None and c < g["px"]
            rows.append((g["d"], R[g["d"]]["close"], R[g["d"]]["1000"] if hit else R[g["d"]]["close"]))
        L.write_csv("x9_p10loss_%s" % code, rows)
        O = old_nights(code)
        for nm, f in (("pup2 ≥ 0.62(a + 0.04)", lambda u: (L.D().pup[u["d"]]["pup2"]) >= 0.62), ("pup2 0.58 ~ 0.62", lambda u: (L.D().pup[u["d"]]["pup2"]) < 0.62)):
            xs = [(u["d"], u["night"]) for u in O if f(u)]
            s = L.tstat([r for _, r in xs])
            yy = L.by_year(xs)
            tests += 1
            print("  [옛 기간 2019 ~ 2020 밤] %-22s %s · %s" % (nm, L.fmt(s), " ".join("%s %+.2f(%d)" % (y, v["mean"], v["n"]) for y, v in yy.items())))
            res[code]["old " + nm] = dict(s, years={y: (v["n"], v["mean"]) for y, v in yy.items()})
    res["tests"] = tests
    print("\n돌린 시험 수: %d" % tests)
    with open(os.path.join(L.OUT, "legstate.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
