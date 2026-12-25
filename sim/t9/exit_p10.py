"""팀 9 · exit — X9에서 나온 약한 자리 하나를 날마다 값으로 남긴다: '오를 가능성만으로 산 날(P)이 10시에 이익이면 10시에 판다'. 주문 없음.
X9의 여덟 칸을 본 뒤에 고른 것이다(뒤에 고름). 통과 선언이 아니라 검증자가 2026년에 대 볼 수 있게 파일을 남기는 것.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_p10
"""
import math
import os

from sim import exit_study as X
from sim.t9 import exit_lib as L
from sim.t9 import exit_shape as SH


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        G = SH.buy_days(code, frac)
        P, _ = SH.paths_for(code, G)
        G = [g for g in G if g["d"] in P]
        R = SH.rets(G, P)
        for nm, cid, pick in (("P · 10시 이익이면 10시에 판다", "x9_p10win", lambda g, z: g["leg"] == "P" and z >= 0),
                              ("모든 산 날 · 10시 이익이면 10시에 판다", "x9_all10win", lambda g, z: z >= 0),
                              ("P · 10시에 +0.25폭 넘게 이익이면 판다", "x9_p10win25", lambda g, z: g["leg"] == "P" and z >= 0.25 * g["v5"] / 100)):
            rows, hit = [], 0
            for g in G:
                c = next((b[4] for b in P[g["d"]] if b[0] == "1000"), None)
                h = c is not None and pick(g, c / g["px"] - 1)
                hit += h
                rows.append((g["d"], R[g["d"]]["close"], R[g["d"]]["1000"] if h else R[g["d"]]["close"]))
            L.write_csv("%s_%s" % (cid, code), rows)
            b, c = [r[1] for r in rows], [r[2] for r in rows]
            d = [y - x for x, y in zip(b, c)]
            m, t = X.paired(c, b)
            sd = lambda xs: math.sqrt(sum((x - sum(xs) / len(xs)) ** 2 for x in xs) / (len(xs) - 1))
            yy = {y: sum(v for (dd, _, _), v in zip(rows, d) if dd[:4] == y) for y in ("2024", "2025")}
            print("%s %-30s 걸린 날 %2d / %d · 합 %+.2f → %+.2f (차이 %+.2f%%p, t %+.2f) · 해마다 %s · 하루 흔들림 %.2f → %.2f · 가장 나쁜 날 %.2f → %.2f · 줄어든 폭 %.2f → %.2f" % (
                code, nm, hit, len(rows), sum(b), sum(c), sum(d), t, " ".join("%s %+.2f" % kv for kv in yy.items()), sd(b), sd(c), min(b), min(c), X.stat(b)["mdd"], X.stat(c)["mdd"]))


if __name__ == "__main__":
    main()
