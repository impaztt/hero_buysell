"""팀 9 · entry: 1시간봉(2023-12-21 ~ 2025-12-31)으로 '늦게 사기'(H8)와 다리별(H3)을 본다. 기준은 A(모델 값 px)뿐이다(1시간봉에는 9시 1분 값이 없다).

  python3 -m sim.t9.entry_hour

(a) T시에 한 번에 시장가(그 시각 값 + 한 칸)  (b) 9시 1분 절반 + T시 절반
(c) 10시부터 1시간봉 종가가 px × (1 − k × vol5%) 아래인 첫 시각에 사고, 14시까지 없으면 14시에 시장가 / 포기
덤(다른 역할에게): 다리별 시각별 평균 손익(산 값 대비 %).
"""
import json
import os
import sys

from sim.t9 import entry_lib as L

HOURS = ("1000", "1100", "1200", "1300", "1400")
CODES = tuple(c for c in L.PANEL if c != "494310")


def load(code, frac=1.0, account="gen"):
    X = L._x()
    G = X.buy_days(code, frac, account, a="20231221", b=L.LIMIT["hour"])
    HP = X.hour_paths(code)
    out = []
    for g in G:
        p = HP.get(g["d"])
        if not p or g["d"] > L.LIMIT["hour"] or len(p) < 5:
            continue
        f = g["o"] / p[0][1] if p[0][1] else 1.0
        if abs(f - 1) > 0.03:
            continue
        cl = lambda x: min(g["h"], max(g["l"], x * f))
        at = {b[0]: cl(b[4]) for b in p}
        out.append((g, at))
    return out


def r_late(g, at, p):
    x = at.get(p["T"])
    return None if x is None else [(1.0, x + g["tk"])]


def r_half(g, at, p):
    x = at.get(p["T"])
    return None if x is None else [(0.5, g["px"]), (0.5, x + g["tk"])]


def r_dip(g, at, p):
    lim = g["px"] * (1 - p["k"] * g["v5"] / 100)
    for T in HOURS:
        x = at.get(T)
        if x is not None and x <= lim:
            return [(1.0, x + g["tk"])]
    if p["fb"] == "skip":
        return []
    x = at.get("1400")
    return None if x is None else [(1.0, x + g["tk"])]


def rules():
    R = []
    for T in HOURS:
        R.append(("h8a_late_%s" % T, "%s시에 한 번에 시장가" % T[:2], r_late, {"T": T}))
    for T in HOURS:
        R.append(("h8b_half_%s" % T, "9:01 절반 + %s시 절반" % T[:2], r_half, {"T": T}))
    for k in (0.0, 0.25, 0.5):
        for fb in ("mkt", "skip"):
            R.append(("h8c_dip_k%03d_%s" % (round(k * 100), fb), "10시부터 px×(1−%.2f폭) 아래인 첫 시각, 없으면 %s" % (k, "14시 시장가" if fb == "mkt" else "포기"), r_dip, {"k": k, "fb": fb}))
    return R


def main():
    L.lock("hour")
    X = L._x()
    data = {c: load(c) for c in CODES}
    pen = load("229200", 0.7, "pen")
    all_d = sorted({g["d"] for c in CODES for g, _ in data[c]})
    leg = L.legs_of(all_d)
    print("찾는 기간 1시간봉: %s ~ %s · 산 날 %d일 · 다리 %s" % (all_d[0], all_d[-1], len(all_d), {k: sum(1 for d in all_d if leg[d] == k) for k in ("P", "G", "PG", "?")}))
    for c in CODES:
        print("  %s %d일 · 기준 A 합 %+.2f%%" % (c, len(data[c]), sum(g["w"] * g["base"] for g, _ in data[c])))
    res, n = {"rules": {}}, 0
    os.makedirs(os.path.join(L.OUT, "days"), exist_ok=True)
    print("\n  %-52s | 233740: 합 · A대비(t) · 산 날 · 포기한 날 A평균 · 좋은2일빼면 | 229200(70%%) A대비(t) | 패널7 A대비 합(t) 좋은2일빼면 앞/뒤 | 다리별 패널 A대비 합(날,t)" % "규칙")
    for rid, name, fn, p in rules():
        per, R = {}, {"name": name, "codes": {}}
        for c in CODES + ("229200pen",):
            DS = pen if c == "229200pen" else data[c]
            rows = []
            for g, at in DS:
                parts = fn(g, at, p)
                base = g["w"] * g["base"]
                if parts is None:
                    rows.append((g["d"], base, base, 1.0))
                    continue
                cand = g["w"] * sum(s * X.ret(px, g["c"]) for s, px in parts)
                rows.append((g["d"], base, cand, sum(s for s, _ in parts)))
            d = [r[2] - r[1] for r in rows]
            sk = [r[1] for r in rows if r[3] < 1e-9]
            R["codes"][c] = {"n": len(rows), "sum": sum(r[2] for r in rows), "base": sum(r[1] for r in rows), "dA": sum(d), "tA": L.tstat(d), "bought": sum(1 for r in rows if r[3] > 1e-9),
                             "skip_base_mean": sum(sk) / len(sk) if sk else None, "no2": sum(sorted(d, reverse=True)[2:]), "worst": min(r[2] for r in rows)}
            n += 1
            if c != "229200pen":
                for r, x in zip(rows, d):
                    per.setdefault(r[0], []).append(x)
            L.write_days("days/%s__%s" % (rid, c), [(r[0], r[1], r[2]) for r in rows])
        ds = sorted(per)
        pd = [sum(per[d]) / len(per[d]) for d in ds]
        half = ds[len(ds) // 2]
        R["panel"] = {"n": len(pd), "dA_sum": sum(pd), "dA_mean": sum(pd) / len(pd), "tA": L.tstat(pd), "no2": sum(sorted(pd, reverse=True)[2:]), "h1": sum(x for x, d in zip(pd, ds) if d < half), "h2": sum(x for x, d in zip(pd, ds) if d >= half),
                      "by_leg": {k: [sum(1 for d in ds if leg[d] == k), sum(x for x, d in zip(pd, ds) if leg[d] == k), L.tstat([x for x, d in zip(pd, ds) if leg[d] == k])] for k in ("P", "G", "PG")}}
        res["rules"][rid] = R
        a, q, P = R["codes"]["233740"], R["codes"]["229200pen"], R["panel"]
        print("  %-52s | %+7.2f %+7.2f(%+4.1f) %3d %s %+7.2f | %+6.2f(%+4.1f) | %+7.2f(%+4.1f) %+7.2f %+6.2f/%+6.2f | %s" % (
            (rid + " " + name)[:52], a["sum"], a["dA"], a["tA"], a["bought"], ("%+.2f" % a["skip_base_mean"]) if a["skip_base_mean"] is not None else "  -  ", a["no2"], q["dA"], q["tA"],
            P["dA_sum"], P["tA"], P["no2"], P["h1"], P["h2"], " ".join("%s %+.2f(%d,%+.1f)" % (k, v[1], v[0], v[2]) for k, v in P["by_leg"].items())))

    print("\n[덤] 다리별 시각별 평균 손익(산 값 px 대비 %, 비용 전) · 233740 / 229200 / 122630. 끝의 둘은 10시 → 종가, 12시 → 종가의 평균(t)")
    res["profile"] = {}
    for c in ("233740", "229200", "122630"):
        res["profile"][c] = {}
        for k in ("all", "P", "G", "PG"):
            sub = [(g, at) for g, at in data[c] if k == "all" or leg[g["d"]] == k]
            if not sub:
                continue
            row = {}
            for T in HOURS:
                xs = [(at[T] / g["px"] - 1) * 100 for g, at in sub if T in at]
                row[T] = [sum(xs) / len(xs), L.tstat(xs)]
            xs = [(g["c"] / g["px"] - 1) * 100 for g, at in sub]
            row["close"] = [sum(xs) / len(xs), L.tstat(xs)]
            r10 = [(g["c"] / at["1000"] - 1) * 100 for g, at in sub if "1000" in at]
            r12 = [(g["c"] / at["1200"] - 1) * 100 for g, at in sub if "1200" in at]
            row["10_close"] = [sum(r10) / len(r10), L.tstat(r10)]
            row["12_close"] = [sum(r12) / len(r12), L.tstat(r12)]
            row["n"] = len(sub)
            row["win"] = sum(1 for x in xs if x > 0)
            res["profile"][c][k] = row
            n += 1
            print("  %s %-3s %3d일(이익 %d) · " % (c, k, len(sub), row["win"]) + " ".join("%s %+.2f" % (T[:2], row[T][0]) for T in HOURS) + " · 종가 %+.2f(t%+.1f) · 10시→종가 %+.2f(t%+.1f) · 12시→종가 %+.2f(t%+.1f)" % (
                row["close"][0], row["close"][1], row["10_close"][0], row["10_close"][1], row["12_close"][0], row["12_close"][1]))
        # 해마다 다리별 종가(같은 방향인가)
        for y in sorted({g["d"][:4] for g, _ in data[c]}):
            print("     %s년: " % y + " · ".join("%s %d일 10시 %+.2f 종가 %+.2f" % (k, len(s), sum((at["1000"] / g["px"] - 1) * 100 for g, at in s if "1000" in at) / max(1, len(s)), sum((g["c"] / g["px"] - 1) * 100 for g, at in s) / max(1, len(s)))
                                                 for k in ("P", "G", "PG") for s in [[(g, at) for g, at in data[c] if leg[g["d"]] == k and g["d"][:4] == y]] if s))
    res["n_tests"] = n
    with open(os.path.join(L.OUT, "hour_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    print("\n돌린 시험: %d" % n)


if __name__ == "__main__":
    sys.exit(main())
