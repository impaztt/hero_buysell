"""팀 9 둘째 바퀴 · legsexit — 1시간봉으로 재는 것(A · A2 · B · C · D). 주문 없음. 찾는 기간(산 날 2023-12-21 ~ 2025-12-31)만.

  python3 -m sim.t9.r2_legsexit_hour            # 등록부(collect/data/team9/r2_legsexit/registry.md)의 A · A2 · B · C2 · C3 · C1(1시간봉) · D

A   PG 날은 T시에 f만큼            A2  첫 한 시간에 안 눌린 날은 T시에 f만큼
B   14시에 산 값보다 k폭 위면 f만큼  C   칸 A(fz < −0.5)에서만 익절 · 14시 매도 · 본전 잠그기
D   9시 1분 → T시에 전부(위험 대비, 같은 줄어든 폭으로 돈을 키웠을 때)
"""
import json
import os
import sys

from sim.t9 import r2_legsexit_lib as R

A_, B_ = R.HOUR_FROM, R.LOCK_HOUR
TESTS = [0]


def load(code):
    G = R.buy_days(code, R.FRAC[code], A_, B_)
    P = R.hours(code, G)
    return [g for g in G if g["d"] in P], P


def apply(G, P, pick, fn):
    """→ rows [(d, 계좌 base, 계좌 cand)], hit [(d, 넣은 돈 대비 차이)]"""
    rows, hit = [], []
    for g in G:
        p = P[g["d"]]
        if pick(g, p):
            c = fn(g, p)
            hit.append((g["d"], c - g["base"]))
        else:
            c = g["base"]
        rows.append((g["d"], g["w"] * g["base"], g["w"] * c))
    return rows, hit


def summ(rows, hit):
    df = [(d, c - b) for d, b, c in rows]
    h = R.tstat([x for _, x in hit]) if hit else None
    hd = {d for d, _ in hit}
    acct = [x for d, x in df if d in hd]
    s = R.tstat(acct) if len(acct) > 1 else {"t": 0.0, "mean": 0.0}
    top = sorted((x for _, x in df), reverse=True)[:10 if len(hit) >= 20 else 3]
    return {"n": len(rows), "hit": len(hit), "base": sum(b for _, b, _ in rows), "cand": sum(c for _, _, c in rows), "diff": sum(x for _, x in df),
            "hit_mean_unit": h["mean"] if h else 0.0, "hit_t_unit": h["t"] if h else 0.0, "hit_t_acct": s["t"], "up": h["up"] if h else 0,
            "years": {y: round(v[1], 2) for y, v in R.by_year(df).items()}, "ex_top": sum(x for _, x in df) - sum(top),
            "worst_base": min(b for _, b, _ in rows), "worst_cand": min(c for _, _, c in rows),
            "mdd_base": R.mdd([b for _, b, _ in rows]), "mdd_cand": R.mdd([c for _, _, c in rows])}


def show(tag, s):
    TESTS[0] += 1
    print("  %-44s 걸린 날 %2d/%d(이긴 날 %2d) · 합 %+7.2f → %+7.2f (차이 %+6.2f%%p) · 걸린 날 평균 %+.3f%%(t %+.2f) · 해마다 %s · 좋은 날 빼면 %+.2f · 가장 나쁜 날 %.2f → %.2f · 폭 %.2f → %.2f" % (
        tag, s["hit"], s["n"], s["up"], s["base"], s["cand"], s["diff"], s["hit_mean_unit"], s["hit_t_unit"],
        " ".join("%s %+.2f" % kv for kv in s["years"].items()), s["ex_top"], s["worst_base"], s["worst_cand"], s["mdd_base"], s["mdd_cand"]))


def bundle(DATA, codes, pick, fn):
    """같은 지수의 종목들을 날마다 평균(넣은 돈 대비 차이)해 날 하나에 값 하나 → 날 단위 통계."""
    per = {}
    for c in codes:
        G, P = DATA[c]
        _, hit = apply(G, P, pick, fn)
        for d, x in hit:
            per.setdefault(d, []).append(x)
    xs = [sum(v) / len(v) for _, v in sorted(per.items())]
    TESTS[0] += 1
    return R.tstat(xs) if xs else {"n": 0, "mean": 0.0, "t": 0.0, "sum": 0.0, "up": 0, "worst": 0.0}


def main():
    DATA = {c: load(c) for c in R.FRAC}
    res = {}
    no_dip = lambda g, p: p[0][0] == "1000" and p[0][3] >= g["o"] * (1 - 0.2 * g["v5"] / 100)
    isA = lambda g, p: g["fz"] is not None and g["fz"] < -0.5
    notA = lambda g, p: g["fz"] is not None and g["fz"] >= -0.5

    def up14(k):
        return lambda g, p: (R.val(p, "1400") or 0) >= g["px"] * (1 + k * g["v5"] / 100)

    SPECS = []
    for T in ("1000", "1100"):
        for f in (1.0, 0.5):
            SPECS.append(("A_pg_%s_%s" % (T, "all" if f == 1 else "half"), "A  PG 날은 %s시에 %s" % (T[:2], "전부" if f == 1 else "절반"),
                          (lambda g, p: g["leg"] == "PG"), (lambda g, p, T=T, f=f: R.r_at(g, p, T, f))))
    for T in ("1000", "1100"):
        for f in (1.0, 0.5):
            SPECS.append(("A2_nodip_%s_%s" % (T, "all" if f == 1 else "half"), "A2 안 눌린 날은 %s시에 %s" % (T[:2], "전부" if f == 1 else "절반"),
                          no_dip, (lambda g, p, T=T, f=f: R.r_at(g, p, T, f))))
    for k in (0.0, 0.25, 0.5):
        for f in (1.0, 0.5):
            SPECS.append(("B_up14_k%03d_%s" % (int(k * 100), "all" if f == 1 else "half"), "B  14시에 +%.2f폭 위면 %s" % (k, "전부" if f == 1 else "절반"),
                          up14(k), (lambda g, p, f=f: R.r_at(g, p, "1400", f))))
    for k in (0.5, 0.75, 1.0):
        for f in (1.0, 0.5):
            SPECS.append(("C1_A_take%03d_%s" % (int(k * 100), "all" if f == 1 else "half"), "C1 칸 A만 익절 +%.2f폭 %s" % (k, "전부" if f == 1 else "절반"),
                          isA, (lambda g, p, k=k, f=f: R.r_rule(g, p, {"take": k}, f)[0])))
    for f in (1.0, 0.5):
        SPECS.append(("C2_A_1400_%s" % ("all" if f == 1 else "half"), "C2 칸 A만 14시에 %s" % ("전부" if f == 1 else "절반"), isA, (lambda g, p, f=f: R.r_at(g, p, "1400", f))))
    for k in (0.5, 1.0):
        SPECS.append(("C3_A_lock%03d" % int(k * 100), "C3 칸 A만 +%.2f폭 오르면 본전 잠그기" % k, isA, (lambda g, p, k=k: R.r_rule(g, p, {"lock": k})[0])))

    for code in ("233740", "229200", "233160", "122630", "091160"):
        G, P = DATA[code]
        legs = {}
        for g in G:
            legs[g["leg"]] = legs.get(g["leg"], 0) + 1
        nA = sum(1 for g in G if isA(g, None))
        print("\n%s %.0f%% · 산 날 %d일(%s ~ %s) · 다리 %s · 칸 A %d일 · 안 눌린 날 %d일 · 종가 매도 합 %+.2f%%" % (
            code, R.FRAC[code] * 100, len(G), G[0]["d"], G[-1]["d"], " ".join("%s %d" % kv for kv in sorted(legs.items())), nA,
            sum(1 for g in G if no_dip(g, P[g["d"]])), sum(g["w"] * g["base"] for g in G)))
        res[code] = {}
        for cid, nm, pick, fn in SPECS:
            rows, hit = apply(G, P, pick, fn)
            s = summ(rows, hit)
            show(nm, s)
            res[code][cid] = s
            if code in ("233740", "229200"):
                R.write_csv("%s_%s" % (cid, code), rows)
        # C의 견줌: 같은 규칙을 칸 A가 아닌 날에
        for cid, nm, fn in (("C1x_notA_take050", "C 견줌: 칸 A가 아닌 날에 익절 +0.50폭", lambda g, p: R.r_rule(g, p, {"take": 0.5})[0]),
                            ("C1x_notA_take100", "C 견줌: 칸 A가 아닌 날에 익절 +1.00폭", lambda g, p: R.r_rule(g, p, {"take": 1.0})[0]),
                            ("C2x_notA_1400", "C 견줌: 칸 A가 아닌 날에 14시 전부", lambda g, p: R.r_at(g, p, "1400"))):
            rows, hit = apply(G, P, notA, fn)
            s = summ(rows, hit)
            show(nm, s)
            res[code][cid] = s

    print("\n[묶음] 같은 지수의 종목을 날마다 평균한 차이(넣은 돈 대비 %, 날 단위)")
    res["bundle"] = {}
    for cid, nm, pick, fn in SPECS:
        kq, ks = bundle(DATA, R.KQ, pick, fn), bundle(DATA, R.KS, pick, fn)
        res["bundle"][cid] = {"kq": kq, "ks": ks}
        print("  %-44s 코스닥 셋 %2d일 평균 %+.3f%%(t %+.2f) | 코스피 쪽 둘 %2d일 평균 %+.3f%%(t %+.2f)" % (nm, kq["n"], kq["mean"], kq["t"], ks["n"], ks["mean"], ks["t"]))

    # 14시의 상태 → 종가(비용 전), 맞춘 값으로 다시
    print("\n[B 재료] 14:00 → 종가(비용 전 %), 14시에 산 값보다 0.25폭 넘게 위 / 가운데 / 아래")
    for code in R.FRAC:
        G, P = DATA[code]
        cells = {"위": [], "가운데": [], "아래": []}
        for g in G:
            c14 = R.val(P[g["d"]], "1400")
            if c14 is None:
                continue
            z = (c14 / g["px"] - 1) * 100 / g["v5"]
            cells["위" if z > 0.25 else "아래" if z < -0.25 else "가운데"].append((g["c"] / c14 - 1) * 100)
        print("  %s  " % code + " | ".join("%s %2d일 %+.2f%%(t %+.1f)" % (k, len(v), R.tstat(v)["mean"], R.tstat(v)["t"]) for k, v in cells.items()))

    # D: 첫 한두 시간만 들기
    print("\n[D] 9시 1분 → T시에 전부(1시간봉). 같은 줄어든 폭으로 돈을 키웠을 때")
    res["D"] = {}
    for code in ("233740", "229200", "233160", "122630", "091160"):
        G, P = DATA[code]
        cap = R.FRAC[code]
        base = [(g["d"], g["w"] * g["base"]) for g in G]
        mb = R.mdd([x for _, x in base])
        print("  %s 종가 매도: 합 %+.2f · 폭 %.2f · 가장 나쁜 날 %.2f · 하루 흔들림 %.2f · 합÷폭 %.1f" % (
            code, sum(x for _, x in base), mb, min(x for _, x in base), R.sd([x for _, x in base]), sum(x for _, x in base) / -mb))
        res["D"][code] = {"base": {"sum": sum(x for _, x in base), "mdd": mb, "worst": min(x for _, x in base)}}
        for T in ("1000", "1100", "1200"):
            unit = [(g, R.r_at(g, P[g["d"]], T)) for g in G]
            r = [g["w"] * u for g, u in unit]
            m0 = R.mdd(r)
            k_free = mb / m0 if m0 < 0 else 0.0
            best = None
            m = 1.0
            while m <= 6.0001:                                   # 한도 안: w' = min(cap, m × w)
                rr = [min(cap, m * g["w"]) * u for g, u in unit]
                if R.mdd(rr) >= mb - 1e-9:
                    best = (m, rr)
                m += 0.05
            TESTS[0] += 2
            yy = R.by_year([(g["d"], x) for (g, _), x in zip(unit, r)])
            line = "    T %s: 합 %+.2f · 폭 %.2f · 가장 나쁜 날 %.2f · 흔들림 %.2f · 합÷폭 %.1f · 해마다 %s | (가) 한도 없음 ×%.2f → 합 %+.2f" % (
                T[:2], sum(r), m0, min(r), R.sd(r), sum(r) / -m0 if m0 < 0 else 0.0, " ".join("%s %+.1f" % (y, v[1]) for y, v in yy.items()), k_free, sum(r) * k_free)
            out = {"sum": sum(r), "mdd": m0, "worst": min(r), "k_free": k_free, "sum_free": sum(r) * k_free}
            if best:
                rr = best[1]
                y2 = R.by_year([(g["d"], x) for (g, _), x in zip(unit, rr)])
                yb = R.by_year(base)
                line += " | (나) 한도 안 m %.2f → 합 %+.2f(폭 %.2f · 가장 나쁜 날 %.2f · 평균 넣은 돈 %.2f) 해마다 %s (종가 매도 %s)" % (
                    best[0], sum(rr), R.mdd(rr), min(rr), sum(min(cap, best[0] * g["w"]) for g in G) / len(G),
                    " ".join("%s %+.1f" % (y, v[1]) for y, v in y2.items()), " ".join("%s %+.1f" % (y, v[1]) for y, v in yb.items()))
                out.update(m_cap=best[0], sum_cap=sum(rr), mdd_cap=R.mdd(rr), worst_cap=min(rr), years_cap={y: v[1] for y, v in y2.items()})
                if code in ("233740", "229200"):
                    R.write_csv("D_%s_cap_%s" % (T, code), [(d, b, c) for (d, b), c in zip(base, rr)])
            if code in ("233740", "229200"):
                R.write_csv("D_%s_same_%s" % (T, code), [(d, b, c) for (d, b), c in zip(base, r)])
            print(line)
            res["D"][code][T] = out
    res["tests"] = TESTS[0]
    print("\n돌린 시험 수(이 스크립트): %d" % TESTS[0])
    with open(os.path.join(R.OUT, "hour.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main())
