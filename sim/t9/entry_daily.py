"""팀 9 · entry: 일봉(2021-01 ~ 2025-06-30)으로 '지정가 눌림을 기다렸다가 안 오면 포기'(H2 · H5의 포기 판)를 긴 기간으로 본다.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.entry_daily

일봉으로는 '안 채워지면 몇 시에 시장가'를 볼 수 없다(그 시각의 값이 없다). 그래서 포기 판만:
  H2d  지정가 L = 시가 × (1 − k × vol5%), 그날 저가 ≤ L − 한 칸이면 L에 산 것으로, 아니면 그날은 안 산다
  H5d  절반은 9시 1분(px), 절반은 지정가 px × (1 − k × vol5%) — 안 채워지면 그 절반은 안 산다
한계: 그날 저가가 9시 1분 전(첫 1분)에 났을 수 있다. 1분봉 37일에서 k ≥ 0.1이면 그런 날이 몇 일인지 entry_min이 따로 센다.
"""
import json
import os
import sys

from sim.t9 import entry_lib as L


def main():
    lk = L.lock("day")
    X = L._x()
    res, n = {"lock": lk, "rules": {}}, 0
    data = {}
    for c in L.PANEL:
        G = [g for g in X.buy_days(c, 1.0, "gen", a="20210101", b=L.LIMIT["day"]) if g["d"] <= L.LIMIT["day"]]
        if len(G) >= 30:
            data[c] = G
    pen = [g for g in X.buy_days("229200", 0.7, "pen", a="20210101", b=L.LIMIT["day"]) if g["d"] <= L.LIMIT["day"]]
    all_d = sorted({g["d"] for c in data for g in data[c]})
    leg = L.legs_of(all_d)
    print("일봉 찾는 기간 %s ~ %s · 산 날 %d일 · 잠금 %s · 종목 %s" % (all_d[0], all_d[-1], len(all_d), lk, {c: len(v) for c, v in data.items()}))
    print("  다리: %s" % {k: sum(1 for d in all_d if leg[d] == k) for k in ("P", "G", "PG", "?")})

    def h2(g, k):
        Lm = L.floor_tk(g["o"] * (1 - k * g["v5"] / 100), g["tk"])
        return [(1.0, Lm)] if g["l"] <= Lm - g["tk"] else []

    def h5(g, k):
        Lm = L.floor_tk(g["px"] * (1 - k * g["v5"] / 100), g["tk"])
        return [(0.5, g["px"])] + ([(0.5, Lm)] if g["l"] <= Lm - g["tk"] else [])

    RL = [("h2d_lim_o_k%03d_skip" % round(k * 100), "지정가 시가×(1−%.2f폭), 안 오면 포기" % k, h2, k) for k in (0.1, 0.2, 0.3, 0.5, 0.75, 1.0)]
    RL += [("h5d_lad_k%03d_skip" % round(k * 100), "9:01 절반 + 지정가 px×(1−%.2f폭) 절반(안 오면 포기)" % k, h5, k) for k in (0.1, 0.2, 0.3, 0.5)]
    os.makedirs(os.path.join(L.OUT, "days"), exist_ok=True)
    print("\n  %-56s | 233740: 기준 합 · 후보 합 · A대비(t) · 채워진 날/전체 · 못 산 날의 기준 평균 · 가장 나쁜 날(기준→후보) | 229200(70%%) A대비(t) | 패널 A대비 합(t) · 해마다" % "규칙")
    for rid, name, fn, k in RL:
        per, R = {}, {"name": name, "codes": {}}
        for c in list(data) + ["229200pen"]:
            G = pen if c == "229200pen" else data[c]
            rows = []
            for g in G:
                parts = fn(g, k)
                rows.append((g["d"], g["w"] * g["base"], g["w"] * sum(s * X.ret(px, g["c"]) for s, px in parts), sum(s for s, _ in parts)))
            d = [r[2] - r[1] for r in rows]
            full = sum(1 for r in rows if r[3] > 0.99)
            miss = [r[1] for r in rows if r[3] < 0.99]
            R["codes"][c] = {"n": len(rows), "base": sum(r[1] for r in rows), "sum": sum(r[2] for r in rows), "dA": sum(d), "tA": L.tstat(d), "filled": full, "miss_base_mean": sum(miss) / len(miss) if miss else None,
                             "worst_base": min(r[1] for r in rows), "worst": min(r[2] for r in rows),
                             "by_year": {y: sum(x for x, r in zip(d, rows) if r[0][:4] == y) for y in sorted({r[0][:4] for r in rows})}}
            n += 1
            if c != "229200pen":
                for r, x in zip(rows, d):
                    per.setdefault(r[0], []).append(x)
            L.write_days("days/%s__%s" % (rid, c), [(r[0], r[1], r[2]) for r in rows])
        ds = sorted(per)
        pd = [sum(per[d]) / len(per[d]) for d in ds]
        R["panel"] = {"n": len(pd), "dA_sum": sum(pd), "tA": L.tstat(pd), "by_year": {y: sum(x for x, d in zip(pd, ds) if d[:4] == y) for y in sorted({d[:4] for d in ds})},
                      "by_leg": {g_: [sum(1 for d in ds if leg[d] == g_), sum(x for x, d in zip(pd, ds) if leg[d] == g_)] for g_ in ("P", "G", "PG")}}
        res["rules"][rid] = R
        a, q, P = R["codes"]["233740"], R["codes"]["229200pen"], R["panel"]
        print("  %-56s | %+7.2f %+7.2f %+7.2f(%+4.1f) %3d/%3d %s %+.2f→%+.2f | %+6.2f(%+4.1f) | %+7.2f(%+4.1f) %s" % (
            (rid + " " + name)[:56], a["base"], a["sum"], a["dA"], a["tA"], a["filled"], a["n"], ("%+.2f" % a["miss_base_mean"]) if a["miss_base_mean"] is not None else "-", a["worst_base"], a["worst"],
            q["dA"], q["tA"], P["dA_sum"], P["tA"], " ".join("%s %+.1f" % (y, v) for y, v in P["by_year"].items())))
    res["n_tests"] = n
    with open(os.path.join(L.OUT, "daily_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    print("\n돌린 시험: %d" % n)


if __name__ == "__main__":
    sys.exit(main())
