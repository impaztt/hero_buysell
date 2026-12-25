#!/usr/bin/env python3
"""팀 9 · scale: S9(첫 한두 시간만 깎지 않기)를 흔들어 보기와 다른 역할에게 줄 표. 주문 없음. 1시간봉 2023-12-21 ~ 2025-12-31.

  DAY_EVAL_LOCK=20251231 python3 -m sim.t9.scale_extra

① 깎아 둔 돈을 쓰는 네 길을 같은 날들로: 눌림 지정가(S2) · 10시 상태(S6) · 오전만(S9, T = 10 ~ 13시) · 종가까지(출렁임 맞춤 끔)
② S9의 비용 두 배(9시 1분 비용 · 수수료 · 파는 칸 모두 두 배) · 좋았던 10일 빼기 · 깎아 둔 몫의 한 단위 수익
③ 깎인 날은 T시에 전부 팔기(파는 법 역할에게 줄 것) ④ 14시의 상태 → 종가(세 칸) ⑤ 연달아 두 번 이긴 뒤의 산 날(일봉은 scale_legs daily)
결과: collect/data/team9/scale/res_extra.json, S9x_*.csv
"""
import csv
import json
import os

from sim.t9 import scale_legs as L


def c_at(bars, T):
    return next((b[4] for b in bars if b[0] == T), None)


def main():
    L._need_lock("hour")
    X, G = L.load("hour")
    split = "20241231"
    out = {"lock": os.environ["DAY_EVAL_LOCK"], "ways": {}, "s9": {}, "exit_trim": {}, "state14": {}}
    tests = 0
    fa = open(os.path.join(L.OUT, "all_extra.csv"), "w", newline="")
    W = csv.writer(fa)
    W.writerow(["id", "code", "d", "base", "cand", "inv_base", "inv_cand"])
    for code, frac, acct in L.CODES:
        H, _ = L.hour_days(X, code, G[code])
        ways = {}

        def rows_of(fn):
            rows = []
            for g, b in H:
                r0, w = L.ret(g["px"], g["c"]), g["w"]
                e = max(0.0, frac - w)
                x = fn(g, b) if e > 1e-9 else None
                rows.append((g["d"], w * r0, w * r0 + (e * x if x is not None else 0.0), w, w + (e if x is not None else 0.0)))
            return rows
        for k in (0.5, 0.75):
            ways["S2_dip_k%03d" % (k * 100)] = rows_of(lambda g, b, k=k: L.dip_path(g, k, b)[0])
        for T in ("1000", "1100", "1200", "1300"):
            ways["S9_T%s" % T[:2]] = rows_of(lambda g, b, T=T: (L.ret(g["px"], c_at(b, T) - g["tk"]) if c_at(b, T) else None))
        ways["full"] = rows_of(lambda g, b: L.ret(g["px"], g["c"]))
        out["ways"][code] = {k: L.summarize(v, split) for k, v in ways.items()}
        tests += 6
        for k, v in ways.items():
            L.write_rows(W, "S9x_" + k, code, v, code in (L.MAIN, "229200") and k.startswith("S9_T"))
        # ② S9 T = 11시: 비용 두 배 · 좋았던 10일 빼기 · 몫의 한 단위
        S = {}
        for T in ("1000", "1100"):
            leg, extra, extra2, days = [], [], [], []
            for g, b in H:
                e = max(0.0, frac - g["w"])
                c = c_at(b, T)
                if e <= 1e-9 or c is None:
                    continue
                r = L.ret(g["px"], c - g["tk"])
                slip = g["px"] / g["o"] - 1
                r2 = L.ret(g["o"] * (1 + 2 * slip), c - 2 * g["tk"], fee=0.0003)
                leg.append(r)
                extra.append(e * r)
                extra2.append(e * r2)
                days.append(g["d"])
            top = sorted(extra, reverse=True)[:10]
            S[T] = {"leg": L.leg_stat(leg), "leg24": L.leg_stat([r for d, r in zip(days, leg) if d <= split]), "leg25": L.leg_stat([r for d, r in zip(days, leg) if d > split]),
                    "extra": sum(extra), "extra_cost2": sum(extra2), "extra_no_top10": sum(extra) - sum(top), "e_mean": sum(max(0.0, frac - g["w"]) for g, _ in H) / len(H),
                    "worst_extra": min(extra) if extra else 0.0}
        out["s9"][code] = S
        tests += 2
        # ③ 깎인 날은 T시에 전부 팔기
        ex = {}
        for T in ("1000", "1100", "1200"):
            rows = []
            for g, b in H:
                r0, w = L.ret(g["px"], g["c"]), g["w"]
                c = c_at(b, T)
                trim = w < frac - 1e-9
                rows.append((g["d"], w * r0, w * (L.ret(g["px"], c - g["tk"]) if trim and c else r0), w, w))
            ex[T] = L.summarize(rows, split)
            L.write_rows(W, "X_trim_sell_T%s" % T[:2], code, rows, False)
            tests += 1
        out["exit_trim"][code] = ex
        # ④ 14시의 상태 → 종가(비용 전)
        cells = {"dn": [], "mid": [], "up": []}
        for g, b in H:
            c = c_at(b, "1400")
            if c is None:
                continue
            z = (c / g["px"] - 1) * 100 / g["v5"]
            cells["dn" if z <= -0.25 else "up" if z >= 0.25 else "mid"].append((g["c"] / c - 1) * 100)
        out["state14"][code] = {k: L.leg_stat(v) for k, v in cells.items()}
    fa.close()
    out["tests"] = tests
    json.dump(out, open(os.path.join(L.OUT, "res_extra.json"), "w"), ensure_ascii=False, indent=1)
    print("== ① 깎아 둔 돈을 쓰는 길(같은 날들, 1시간봉 ~ %s): 합 | base와의 차이(t) | 가장 나쁜 날(base) | 줄어든 폭(base) | 2024 / 2025 차이   [시험 %d]" % (os.environ["DAY_EVAL_LOCK"], tests))
    for code, _, _ in L.CODES:
        print(" %s (산 날 %d, base 합 %+.2f)" % (code, out["ways"][code]["full"]["n"], out["ways"][code]["full"]["base"]))
        for k, s in out["ways"][code].items():
            print("   %-12s 합 %+7.2f | %+6.2f (t %+.1f) | %+.2f(%+.2f) | %+.2f(%+.2f) | %+.2f / %+.2f | 같은 돈 %+.2f(t %+.1f)" % (
                k, s["cand"], s["d_base"], s["t_base"], s["worst"], s["worst_base"], s["mdd"], s["mdd_base"], s["h1_cand"] - s["h1_base"], s["h2_cand"] - s["h2_base"], s["d_same"], s["t_same"]))
    print("\n== ② S9 깎아 둔 몫: 한 단위 수익(9시 1분에 사서 T시 − 한 칸에 팖) · 계좌에 더한 값 · 비용 두 배 · 좋았던 10일 빼면")
    for code, _, _ in L.CODES:
        for T, s in out["s9"][code].items():
            print("   %s T%s: 깎인 날 %d · 한 단위 %+.3f%% (t %+.1f, 이익 %d, 가장 나쁜 %+.2f) 2024 %+.2f(%d) 2025 %+.2f(%d) | 더한 값 %+.2f → 비용 두 배 %+.2f → 좋았던 10일 빼면 %+.2f | 가장 나쁜 더한 값 %+.2f" % (
                code, T[:2], s["leg"]["n"], s["leg"]["mean"], s["leg"]["t"], s["leg"]["up"], s["leg"]["worst"], s["leg24"]["mean"], s["leg24"]["n"], s["leg25"]["mean"], s["leg25"]["n"],
                s["extra"], s["extra_cost2"], s["extra_no_top10"], s["worst_extra"]))
    print("\n== ③ 깎인 날은 T시에 전부 팔기(안 깎인 날은 종가): base와의 차이(t) · 가장 나쁜 날 · 줄어든 폭 · 2024 / 2025")
    for code, _, _ in L.CODES:
        print("   %s " % code + " | ".join("T%s %+.2f (t %+.1f) 나쁜 날 %+.2f(%+.2f) 폭 %+.2f(%+.2f) %+.1f/%+.1f" % (
            T[:2], s["d_base"], s["t_base"], s["worst"], s["worst_base"], s["mdd"], s["mdd_base"], s["h1_cand"] - s["h1_base"], s["h2_cand"] - s["h2_base"]) for T, s in out["exit_trim"][code].items()))
    print("\n== ④ 14시의 상태(산 값 대비 폭 배수) → 종가까지(%, 비용 전)")
    for code, _, _ in L.CODES:
        e = out["state14"][code]
        print("   %s 아래(≤ −0.25) %+.2f(%d일, t %+.1f) · 가운데 %+.2f(%d일, t %+.1f) · 위(≥ +0.25) %+.2f(%d일, t %+.1f)" % (
            code, e["dn"]["mean"], e["dn"]["n"], e["dn"]["t"], e["mid"]["mean"], e["mid"]["n"], e["mid"]["t"], e["up"]["mean"], e["up"]["n"], e["up"]["t"]))


if __name__ == "__main__":
    main()
