#!/usr/bin/env python3
"""팀 9 · scale: 산 날의 시간대별 수익과 '첫 한 시간만 깎지 않기'(S9, 결과를 본 뒤 더한 가설). 주문 없음.

  DAY_EVAL_LOCK=20251231 python3 -m sim.t9.scale_hours hour    시간대 표 + S9 (1시간봉 2023-12-21 ~ 2025-12-31)
  T9_ROLE=verify DAY_EVAL_LOCK=20260630 python3 -m sim.t9.scale_hours min     검증자용: 1분봉 2025-12 ~ 으로 S1 · S2 · S3 · S6 · S9를 다시(탐색자는 돌리지 않았다)

S9: 출렁임 때문에 w < 한도인 날, 9시 1분에 한도까지 사고 T시에 깎아 둔 몫(한도 − w)만 그 시각 값 − 한 칸에 판다.
    S9c는 10시에 산 값보다 0.25폭 넘게 아래면 그 몫을 종가까지 든다.
규칙 · 체결 · 견줌은 sim/t9/scale_legs.py와 같다. 결과: collect/data/team9/scale/res_hours_<mode>.json, all_hours_<mode>.csv, S9_*.csv
"""
import csv
import json
import os
import sys

from sim.t9 import scale_legs as L

SEG = ("0901→10", "10→11", "11→12", "12→13", "13→14", "14→종가")


def points(g, bars):
    """[px, 10시, 11시, 12시, 13시, 14시, 종가]. 빠진 시각이 있으면 None."""
    out = [g["px"]]
    for T in L.HOURS:
        c = next((b[4] for b in bars if b[0] == T), None)
        if c is None:
            return None
        out.append(c)
    return out + [g["c"]]


def s9_rows(H, frac, kind):
    rows = []
    for g, b in H:
        r0, w = L.ret(g["px"], g["c"]), g["w"]
        e = max(0.0, frac - w)
        pnl, inv = w * r0, w
        if e > 1e-9:
            if kind == "full":
                pnl, inv = pnl + e * r0, frac
            else:
                T = "1100" if kind == "T11" else "1000"
                c = next((x[4] for x in b if x[0] == T), None)
                if c is not None:
                    z = (c / g["px"] - 1) * 100 / g["v5"]
                    keep = kind == "c" and z <= -0.25
                    pnl, inv = pnl + e * (r0 if keep else L.ret(g["px"], c - g["tk"])), frac
        rows.append((g["d"], w * r0, pnl, w, inv))
    return rows


def run_hour():
    L._need_lock("hour")
    X, G = L.load("hour")
    split = "20241231"
    out = {"mode": "hour", "lock": os.environ["DAY_EVAL_LOCK"], "seg": {}, "res": {}, "first": {}}
    fa = open(os.path.join(L.OUT, "all_hours_hour.csv"), "w", newline="")
    W = csv.writer(fa)
    W.writerow(["id", "code", "d", "base", "cand", "inv_base", "inv_cand"])
    tests = 0
    for code, frac, acct in L.CODES:
        H, _ = L.hour_days(X, code, G[code])
        S = {k: {"all": [], "trim": [], "full": [], "y24": [], "y25": []} for k in SEG}
        for g, b in H:
            p = points(g, b)
            if not p:
                continue
            for k, nm in enumerate(SEG):
                r = (p[k + 1] / p[k] - 1) * 100
                S[nm]["all"].append(r)
                S[nm]["trim" if g["w"] < frac - 1e-9 else "full"].append(r)
                S[nm]["y24" if g["d"] <= split else "y25"].append(r)
        out["seg"][code] = {nm: {k: L.leg_stat(v) for k, v in d.items()} for nm, d in S.items()}
        fh = [(g["d"], L.ret(g["px"], next(x[4] for x in b if x[0] == "1000") - g["tk"]), g["w"] < frac - 1e-9) for g, b in H if any(x[0] == "1000" for x in b)]
        out["first"][code] = {"trim": L.leg_stat([r for _, r, t in fh if t]), "full": L.leg_stat([r for _, r, t in fh if not t]),
                              "trim24": L.leg_stat([r for d, r, t in fh if t and d <= split]), "trim25": L.leg_stat([r for d, r, t in fh if t and d > split])}
        for kind in ("T10", "T11", "c", "full"):
            cid = "S9_" + kind
            rows = s9_rows(H, frac, kind)
            out["res"].setdefault(cid, {})[code] = L.summarize(rows, split)
            L.write_rows(W, cid, code, rows, code in (L.MAIN, "229200"))
            tests += kind != "full"
    fa.close()
    out["tests"] = tests
    json.dump(out, open(os.path.join(L.OUT, "res_hours_hour.json"), "w"), ensure_ascii=False, indent=1)
    print("== 산 날의 시간대별 수익(%%, 비용 전. 0901은 모델의 산 값). 평균(t, 날 수) | 깎인 날 · 안 깎인 날 | 2024 · 2025   [잠금 %s, 시험 %d]" % (os.environ["DAY_EVAL_LOCK"], tests))
    for code, _, _ in L.CODES:
        print(" " + code)
        tot = sum(out["seg"][code][nm]["all"]["mean"] for nm in SEG)
        for nm in SEG:
            e = out["seg"][code][nm]
            print("   %-8s %+.3f (t %+.1f, %d일, 하루 합의 %2.0f%%) | 깎인 날 %+.3f(%d, t %+.1f) · 안 깎인 날 %+.3f(%d, t %+.1f) | 2024 %+.3f · 2025 %+.3f" % (
                nm, e["all"]["mean"], e["all"]["t"], e["all"]["n"], 100 * e["all"]["mean"] / tot if tot else 0, e["trim"]["mean"], e["trim"]["n"], e["trim"]["t"],
                e["full"]["mean"], e["full"]["n"], e["full"]["t"], e["y24"]["mean"], e["y25"]["mean"]))
        f = out["first"][code]
        print("   첫 한 시간을 사서 10시에 − 한 칸에 팔면(수수료 뺌): 깎인 날 %+.3f%% (%d일, t %+.1f, 이익 %d, 가장 나쁜 %+.2f, 2024 %+.2f · 2025 %+.2f) · 안 깎인 날 %+.3f%% (%d일, t %+.1f)" % (
            f["trim"]["mean"], f["trim"]["n"], f["trim"]["t"], f["trim"]["up"], f["trim"]["worst"], f["trim24"]["mean"], f["trim25"]["mean"], f["full"]["mean"], f["full"]["n"], f["full"]["t"]))
    print("\n== S9 첫 한 시간만 깎지 않기: 합 · base와의 차이(t) · 가장 나쁜 날(base) · 줄어든 폭(base) · 2024 / 2025 차이")
    for cid, by in out["res"].items():
        for code, _, _ in L.CODES:
            s = by[code]
            d = s["cand"] - s["base"]
            print("  %-8s %s 합 %+7.2f | base %+6.2f (t %+.1f) | 나쁜 날 %+.2f(%+.2f) 폭 %+.2f(%+.2f) | %+.2f / %+.2f" % (
                cid, code, s["cand"], d, s["t_base"], s["worst"], s["worst_base"], s["mdd"], s["mdd_base"],
                s["h1_cand"] - s["h1_base"], s["h2_cand"] - s["h2_base"]))


def run_min():
    if os.environ.get("T9_ROLE") != "verify":                    # S1 · S3 · S6 · S9는 1시간봉으로 볼 수 있는 것이라 2026년은 검증자의 몫이다
        sys.exit("검증자용(T9_ROLE=verify). 탐색자는 돌리지 않는다")
    L._need_lock("min")
    X, G = L.load("min")
    out = {"mode": "min", "lock": os.environ["DAY_EVAL_LOCK"], "res": {}}
    fa = open(os.path.join(L.OUT, "all_hours_min.csv"), "w", newline="")
    W = csv.writer(fa)
    W.writerow(["id", "code", "d", "base", "cand", "inv_base", "inv_cand"])
    for code, frac in (("233740", 1.0), ("122630", 1.0), ("233160", 1.0)):
        M = X.min_paths(code)
        H = [(g, X.clip(M[g["d"]][1], g["l"], g["h"])) for g in G[code] if g["d"] in M and g["d"] >= "20251201"]
        C = {}

        def leg_rows(f0, k, fn, reserve=False):
            rows = []
            for g, b in H:
                r0, w = L.ret(g["px"], g["c"]), g["w"]
                x = fn(g, k, b)[0]
                if reserve:
                    e = max(0.0, frac - w)
                    rows.append((g["d"], w * r0, w * r0 + (e * x if x is not None and e > 1e-9 else 0.0), w, w + (e if x is not None and e > 1e-9 else 0.0)))
                else:
                    rows.append((g["d"], w * r0, f0 * w * r0 + ((1 - f0) * w * x if x is not None else 0.0), w, f0 * w + ((1 - f0) * w if x is not None else 0.0)))
            return rows
        C["S1_f50_k050"] = leg_rows(0.5, 0.5, L.dip_path)
        C["S1_f50_k075"] = leg_rows(0.5, 0.75, L.dip_path)
        C["S2_r100_k050"] = leg_rows(0, 0.5, L.dip_path, True)
        C["S3_f50_k050"] = leg_rows(0.5, 0.5, L.up_path)
        for kind in ("T10", "c", "full"):
            C["S9_" + kind] = s9_rows(H, frac, kind)
        st10 = [L.at_time(g, "1000", b) for g, b in H]
        C["S6_10_dip_k025_same"] = [(g["d"], g["w"] * L.ret(g["px"], g["c"]), 0.5 * g["w"] * L.ret(g["px"], g["c"]) + (0.5 * g["w"] * y if z is not None and z <= -0.25 else 0.0),
                                     g["w"], 0.5 * g["w"] + (0.5 * g["w"] if z is not None and z <= -0.25 else 0.0)) for (g, b), (z, y) in zip(H, st10)]
        dip10 = [y for z, y in st10 if z is not None and z <= -0.25]
        out["res"][code] = {cid: L.summarize(rows, "20260331") for cid, rows in C.items()}
        out["res"][code]["leg_10_dip_025"] = L.leg_stat(dip10)
        for cid, rows in C.items():
            L.write_rows(W, cid + "_min", code, rows, False)
        print("%s 1분봉 산 날 %d(2025-12 ~ %s): base 합 %+.2f" % (code, len(H), os.environ["DAY_EVAL_LOCK"], sum(r[1] for r in C["S9_T10"])))
        for cid, rows in C.items():
            s = out["res"][code][cid]
            print("   %-22s 합 %+7.2f 돈 %.2f | base %+6.2f (t %+.1f) | 같은 돈 %+6.2f (t %+.1f) | 나쁜 날 %+.2f(%+.2f)" % (
                cid, s["cand"], s["inv_cand"], s["d_base"], s["t_base"], s["d_same"], s["t_same"], s["worst"], s["worst_base"]))
        e = out["res"][code]["leg_10_dip_025"]
        print("   10시에 0.25폭 넘게 아래 → 그때 사서 종가까지: %d일 %+.2f%% (t %+.1f)" % (e["n"], e["mean"], e["t"]))
    fa.close()
    json.dump(out, open(os.path.join(L.OUT, "res_hours_min.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("hour", "min"):
        sys.exit(__doc__)
    {"hour": run_hour, "min": run_min}[mode]()
