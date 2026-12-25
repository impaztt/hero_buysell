"""팀 9 · exit — 살 때 아는 값으로 날을 나눠 파는 시각을 달리하기(X4 · X5, 1시간봉). 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_shape

산 날 2023-12-21 ~ 2025-12-31(탐색자가 볼 수 있는 1시간봉). 산 날 · 산 값 · 넣는 돈은 exit_lib(시험대와 같은 값), 파는 값은 sim/exit_study.py의
sim_exit(그 시각 값 − 한 칸, 종가는 단일가 그대로)를 그대로 부른다. 손익은 계좌 대비 %(넣은 비율 × 넣은 돈 대비 %).
X4  다리(P 오를 가능성만 / G 크게 오른 시작만 / PG 둘 다)마다 하루의 모양, 'G인 날만 T시에 판다'
X5  나눔 여섯 × 칸 둘 × (12시 · 14시)에 판다, 일봉(2021 ~ 2025-06)의 종가 위치
"""
import json
import os

from sim import exit_study as X
from sim.t9 import exit_lib as L

TIMES = ("1000", "1100", "1200", "1300", "1400")


def buy_days(code, frac):
    G = []
    for u in L.days(code, frac, "20231221", L.LOCK_HOUR):
        if u["go"]:
            g = dict(u)
            g["base"] = L.day_ret(u)
            G.append(g)
    return G


def paths_for(code, G):
    HP = X.hour_paths(code)
    out, off = {}, 0
    for g in G:
        p = HP.get(g["d"])
        if not p or g["d"] > L.LOCK_HOUR:
            continue
        k = g["o"] / p[0][1] if p[0][1] else 1.0              # 분배금으로 일봉(고친 값)과 단위가 다른 날은 그날 시가끼리의 비율로 맞춘다
        if abs(k - 1) > 0.001:
            off += 1
            p = [(b[0], b[1] * k, b[2] * k, b[3] * k, b[4] * k) for b in p]
        out[g["d"]] = X.clip(p, g["l"], g["h"])
    return out, off


def rets(G, P):
    """날마다 {시각: 계좌 %} (close 포함)."""
    R = {}
    for g in G:
        p = P.get(g["d"])
        if not p:
            continue
        r = {"close": g["w"] * X.day_ret({}, g, p)[0]}
        for t in TIMES:
            r[t] = g["w"] * X.day_ret({"at": t}, g, p)[0]
        R[g["d"]] = r
    return R


def shape_by(G, P, key, labels):
    out = {}
    for lab in labels:
        Gs = [g for g in G if key(g) == lab and g["d"] in P]
        if not Gs:
            continue
        sh = X.shape(Gs, P)
        prof = X.profile(Gs, P, TIMES)
        n = len(sh)
        late = []
        for g in Gs:
            c14 = next((b[4] for b in P[g["d"]] if b[0] == "1400"), None)
            if c14:
                late.append((g["c"] / c14 - 1) * 100)
        out[lab] = {"n": n, "mfe": sum(s["mfe"] for s in sh) / n, "mae": sum(s["mae"] for s in sh) / n, "fin": sum(s["fin"] for s in sh) / n,
                    "win": sum(s["fin"] > 0 for s in sh), "prof": {r["t"]: r["all"] for r in prof}, "late": L.tstat(late),
                    "hi_am": sum(1 for s in sh if s["t_hi"] != "close" and s["t_hi"] <= "1100"), "hi_close": sum(1 for s in sh if s["t_hi"] == "close")}
    return out


def print_shape(title, S):
    print("\n" + title)
    for lab, s in S.items():
        print("  %-18s n %3d · 이익 %2d · 가장 좋았던 때 %+.2f · 가장 나빴던 때 %+.2f · 종가 %+.2f | %s | 14시 → 종가 %+.2f%%(t %+.1f) · 고점이 11시 전 %d · 마지막 봉 %d" % (
            lab, s["n"], s["win"], s["mfe"], s["mae"], s["fin"], " ".join("%s %+.2f" % (t[:2], s["prof"][t]) for t in TIMES), s["late"]["mean"], s["late"]["t"], s["hi_am"], s["hi_close"]))


def cond_rule(R, G, pick, t):
    """pick인 날은 t시에, 나머지는 종가. → (rows[(d, base, cand)], 칸 안의 차이 통계)"""
    rows, d_in = [], []
    for g in G:
        r = R.get(g["d"])
        if r is None:
            continue
        c = r[t] if pick(g) else r["close"]
        rows.append((g["d"], r["close"], c))
        if pick(g):
            d_in.append(c - r["close"])
    return rows, L.tstat(d_in)


CELLS = [("vw < 1(출렁이는 때)", lambda g: g["vw"] < 1), ("vw = 1", lambda g: g["vw"] >= 1),
         ("pup2 ≥ a + 0.04", lambda g: g["pup2"] >= g["a"] + 0.04), ("pup2 < a + 0.04", lambda g: g["pup2"] < g["a"] + 0.04),
         ("간격 < 0(내려 시작)", lambda g: g["gap"] < 0), ("간격 ≥ 0", lambda g: g["gap"] >= 0),
         ("금요일", lambda g: g["wd"] == 4), ("금요일 아님", lambda g: g["wd"] != 4),
         ("간밤 S&P500 하락", lambda g: (L.spx_chg_before(g["d"]) or 0) < 0), ("간밤 S&P500 상승", lambda g: (L.spx_chg_before(g["d"]) or 0) >= 0),
         ("앞날 VIX ≥ 20", lambda g: (L.vix_before(g["d"]) or 0) >= 20), ("앞날 VIX < 20", lambda g: (L.vix_before(g["d"]) or 0) < 20)]


def clv(u):
    return (u["c"] - u["l"]) / (u["h"] - u["l"]) if u["h"] > u["l"] else 0.5


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    res, tests = {}, 0
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        G = buy_days(code, frac)
        P, off = paths_for(code, G)
        G = [g for g in G if g["d"] in P]
        R = rets(G, P)
        base = sum(r["close"] for r in R.values())
        print("\n" + "=" * 100)
        print("%s %.0f%% · 1시간봉이 있는 산 날 %d일(%s ~ %s) · 종가 매도 합 %+.2f%% · 단위를 맞춘 날 %d" % (code, frac * 100, len(G), G[0]["d"], G[-1]["d"], base, off))
        legs = {lab: sum(1 for g in G if g["leg"] == lab) for lab in ("P", "G", "PG")}
        print("다리: %s · 해마다 %s" % (legs, {y: sum(1 for g in G if g["d"][:4] == y) for y in ("2023", "2024", "2025")}))
        S = shape_by(G, P, lambda g: g["leg"], ("P", "G", "PG"))
        S["G + PG"] = shape_by(G, P, lambda g: "x" if g["leg"] in ("G", "PG") else None, ("x",)).get("x")
        S["모든 산 날"] = shape_by(G, P, lambda g: "x", ("x",))["x"]
        S = {k: v for k, v in S.items() if v}
        print_shape("[X4] 다리마다 하루의 모양(산 값 대비 %, 비용 전. 시각별은 그 시각의 평균 손익)", S)
        res[code] = {"n": len(G), "base": base, "legs": legs, "shape": S, "x4": [], "x5": []}
        print("\n[X4] 그 다리인 날만 T시에 판다(나머지는 종가). 차이 = 계좌 %p")
        for lab, pick in (("G", lambda g: g["leg"] == "G"), ("G + PG", lambda g: g["leg"] in ("G", "PG")), ("P", lambda g: g["leg"] == "P")):
            line = []
            for t in TIMES:
                rows, s = cond_rule(R, G, pick, t)
                tests += 1
                res[code]["x4"].append({"leg": lab, "t": t, "n": s["n"], "d_sum": s["sum"], "d_t": s["t"], "up": s["up"], "worst": s["worst"]})
                line.append("%s시 %+.2f(t %+.1f)" % (t[:2], s["sum"], s["t"]))
                if lab != "P":
                    L.write_csv("x4_%s_%s_%s" % ("g" if lab == "G" else "gpg", t[:2], code), rows)
            print("  %-7s n %2d  %s" % (lab, s["n"], " · ".join(line)))
        if code != "233740":
            continue
        print("\n[X5] 칸 X인 날만 12시 · 14시에 판다(나머지는 종가). 차이 = 계좌 %p. 옆은 그 칸의 하루 모양")
        U = [u for u in L.days(code, frac, "20210101", L.LOCK_DAY) if u["go"]]
        for nm, f in CELLS:
            Gs = [g for g in G if f(g)]
            sh = shape_by(Gs, P, lambda g: "x", ("x",)).get("x")
            out = {}
            for t in ("1200", "1400"):
                rows, s = cond_rule(R, G, f, t)
                tests += 1
                out[t] = s
                L.write_csv("x5_%02d_%s_%s" % (CELLS.index((nm, f)), t[:2], code), rows)
            cin = [clv(u) for u in U if f(u)]
            cout = [clv(u) for u in U if not f(u)]
            ci, co = (sum(cin) / len(cin) if cin else 0.0), (sum(cout) / len(cout) if cout else 0.0)
            print("  %-20s n %2d · 12시 %+6.2f(t %+.1f) · 14시 %+6.2f(t %+.1f) | 종가 %+.2f · 14시 → 종가 %+.2f%% | 일봉(2021 ~ 2025-06) 종가 위치 %.2f(n %d) 대 나머지 %.2f" % (
                nm, out["1200"]["n"], out["1200"]["sum"], out["1200"]["t"], out["1400"]["sum"], out["1400"]["t"], sh["fin"] if sh else 0, sh["late"]["mean"] if sh else 0, ci, len(cin), co))
            res[code]["x5"].append({"cell": nm, "n": out["1200"]["n"], "d12": out["1200"]["sum"], "t12": out["1200"]["t"], "d14": out["1400"]["sum"], "t14": out["1400"]["t"],
                                    "clv_in": ci, "clv_out": co, "n_daily": len(cin), "late": sh["late"]["mean"] if sh else None})
    res["tests"] = tests
    print("\n돌린 시험 수: %d" % tests)
    with open(os.path.join(L.OUT, "shape.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
