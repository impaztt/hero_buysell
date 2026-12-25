"""팀 9 · exit — 종가에 팔지 않고 넘기기(X1 · X2 · X3 · X7, 일봉). 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_carry            # 233740 100% · 229200 70%, 2021-01 ~ 2025-06
  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_carry --half     # 비용 절반(넘기기는 비용이 클수록 좋아 보이므로 깎는 쪽은 절반이다)

X1  내일 '산다'를 오늘 장 끝에 아는 값으로 맞히는 힘(조건 여섯)
X2  낮 → 낮 넘기기: 조건이면 종가에 안 팔고, 다음 날 판정이 산다면 그대로(차이만 9시 1분에 사고팔고), 쉰다면 9시 1분에 판다
X3  손실로 끝난 산 날은 다음 날 시가 단일가에 판다(더 드는 비용 0)
X7  살 때 아는 값으로 나눈 칸마다 산 날의 밤(종가 → 다음 날 시가)
밤 B와 겹친 밤은 규칙에서 빼고 따로 센다. 손익은 계좌 대비 %, 복리.
"""
import csv
import json
import os
import sys

from sim.t9 import exit_lib as L

FEE = L.FEE
YEARS = ("2021", "2022", "2023", "2024", "2025")


# ---------------------------------------------------------------- 계좌 굴리기
def simulate(U, rule=None, costx=1.0, skip_nb=True, trim=True):
    """U: L.days()의 모든 날. rule(k, U, ctx) → None(종가에 판다) · "judge"(넘겨서 다음 날 판정 뒤 정한다) · "open"(다음 날 시가 단일가에 판다).
    → rows [(날, 계좌 %)], nights [넘긴 밤의 기록]"""
    fee = FEE * costx
    cash, qty, mode, E_prev = 1.0, 0.0, None, 1.0
    rows, nights, cur = [], [], None
    for k, u in enumerate(U):
        o, c = u["o"], u["c"]
        sl = costx * L.slip(o, u["v5"]) / 100
        if qty > 0 and mode == "open":                       # 시가 단일가
            cash += qty * o * (1 - fee)
            qty = 0.0
            cur["out"] = "open"
        E_open = cash + qty * o
        if u["go"]:
            T, H = u["w"] * E_open, qty * o
            if qty > 0:
                cur.update(out="keep", T=T / E_open, H1=H / E_open, sl=sl * 100)
            if T > H + 1e-12:
                add = min(T - H, cash)
                qty += add / (o * (1 + sl) * (1 + fee))
                cash -= add
            elif T < H - 1e-12 and trim:
                z = (H - T) / o
                cash += z * o * (1 - sl) * (1 - fee)
                qty -= z
        elif qty > 0:                                        # 넘겼는데 쉬는 날: 9시 1분에 판다
            cur.update(out="sell901", H1=qty * o / E_open, sl=sl * 100)
            cash += qty * o * (1 - sl) * (1 - fee)
            qty = 0.0
        if qty > 0:                                          # 장 끝
            m = None
            if rule is not None and not (skip_nb and u["nb"]) and k + 1 < len(U):
                m = rule(k, U)
            if m is None:
                cash += qty * c * (1 - fee)
                qty, mode = 0.0, None
            else:
                mode = m
                E = cash + qty * c
                cur = {"d": u["d"], "mode": m, "H": qty * c / E, "night": (U[k + 1]["o"] / c - 1) * 100, "next_go": U[k + 1]["go"], "nb": u["nb"],
                       "leg": u["leg"], "day": L.day_ret(u)}
                nights.append(cur)
        E = cash + qty * c
        rows.append((u["d"], (E / E_prev - 1) * 100))
        E_prev = E
    return rows, nights


def decompose(nights, costx=1.0):
    """넘긴 밤마다 계좌 %로: 밤의 값(종가 → 시가) / 비용에서 온 몫(아낀 것 − 틀린 날에 문 것)."""
    fee = FEE * costx * 100
    nv = cv = 0.0
    for n in nights:
        nv += n["H"] * n["night"]
        if n.get("out") == "keep":                           # 기준선: H를 종가에 팔고(수수료) T를 9시 1분에 산다(불리함 + 수수료)
            base = n["H"] * fee + n["T"] * (n["sl"] + fee)
            mine = abs(n["T"] - n["H1"]) * (n["sl"] + fee)
            n["cost"] = base - mine
        elif n.get("out") == "sell901":
            n["cost"] = -n["H1"] * n["sl"]
        else:
            n["cost"] = 0.0
        cv += n["cost"]
    return nv, cv


# ---------------------------------------------------------------- 조건
def pnl(u):
    return (u["c"] / u["px"] - 1) * 100


def clv(u):
    return (u["c"] - u["l"]) / (u["h"] - u["l"]) if u["h"] > u["l"] else 0.5


COND = {
    "① 오늘 산 날": lambda k, U: U[k]["go"],
    "② 오늘 · 어제 모두 산 날": lambda k, U: U[k]["go"] and k > 0 and U[k - 1]["go"],
    "③ 오늘 pup2 ≥ a + 0.03": lambda k, U: U[k]["go"] and U[k]["pup2"] is not None and U[k]["pup2"] >= U[k]["a"] + 0.03,
    "④ 오늘 '크게 오른 시작' 다리": lambda k, U: U[k]["go"] and U[k]["leg"] in ("G", "PG"),
    "⑤ 산 날, 이익으로 끝남": lambda k, U: U[k]["go"] and pnl(U[k]) > 0,
    "⑥ 산 날, 손실로 끝남": lambda k, U: U[k]["go"] and pnl(U[k]) <= 0,
}
LOSS = {
    "L1 종가 < 산 값": lambda k, U: pnl(U[k]) < 0,
    "L2 종가 위치 ≤ 0.25": lambda k, U: clv(U[k]) <= 0.25,
    "L3 그날 손익 ≤ −0.5 × vol5": lambda k, U: pnl(U[k]) <= -0.5 * U[k]["v5"],
}


def x1(U, tag):
    print("\n[X1] 내일 '산다'일 확률 — %s (%s ~ %s)" % (tag, U[0]["d"], U[-1]["d"]))
    out = {}
    base = [(U[k]["d"], 1.0 if U[k + 1]["go"] else 0.0) for k in range(len(U) - 1) if U[k]["pup2"] is not None]
    S = [("기저율(아무 날)", base)] + [(nm, [(U[k]["d"], 1.0 if U[k + 1]["go"] else 0.0) for k in range(len(U) - 1) if f(k, U)]) for nm, f in COND.items()]
    for nm, rows in S:
        n = len(rows)
        p = sum(x for _, x in rows) / n * 100 if n else 0.0
        ys = {y: [x for d, x in rows if d[:4] == y] for y in YEARS}
        line = " · ".join("%s %s" % (y[2:], "%.0f%%(%d)" % (sum(v) / len(v) * 100, len(v)) if v else "-") for y, v in ys.items())
        print("  %-28s n %4d  P %.1f%%   %s" % (nm, n, p, line))
        out[nm] = {"n": n, "p": p, "years": {y: (len(v), sum(v) / len(v) * 100 if v else None) for y, v in ys.items()}}
    return out


def wf_cond(U_all):
    """해마다 그 앞의 해들에서(2019 ~ ) P(내일 산다)가 가장 높았던 조건(n ≥ 15)을 고른다 → {해: 조건 이름}"""
    pick = {}
    for y in YEARS:
        best = None
        for nm, f in COND.items():
            rows = [1.0 if U_all[k + 1]["go"] else 0.0 for k in range(len(U_all) - 1) if U_all[k]["d"][:4] < y and f(k, U_all)]
            if len(rows) >= 15:
                p = sum(rows) / len(rows)
                if best is None or p > best[0]:
                    best = (p, nm)
        pick[y] = best[1] if best else None
    return pick


def report(tag, U, rule, cid, costx=1.0, mode_name="", save=True, quiet=False):
    base, _ = simulate(U, None, costx)
    rows, nights = simulate(U, rule, costx)
    nv, cv = decompose(nights, costx)
    diff = [(d, r - b) for (d, r), (_, b) in zip(rows, base)]
    tot_b, tot_c = L.compound([r for _, r in base]), L.compound([r for _, r in rows])
    yb = {y: L.compound([r for d, r in base if d[:4] == y]) for y in YEARS}
    yc = {y: L.compound([r for d, r in rows if d[:4] == y]) for y in YEARS}
    go_n = sum(1 for n in nights if n.get("out") == "keep")
    ns = L.tstat([n["night"] for n in nights]) if nights else None
    res = {"id": cid, "tag": tag, "name": mode_name, "base": tot_b, "cand": tot_c, "diff": tot_c - tot_b, "diff_sum": sum(x for _, x in diff),
           "nights": len(nights), "next_go": go_n, "night_part": nv, "cost_part": cv,
           "night_stat": ns, "years": {y: yc[y] - yb[y] for y in YEARS}, "mdd_base": L.mdd([r for _, r in base]), "mdd": L.mdd([r for _, r in rows]),
           "worst_base": min(r for _, r in base), "worst": min(r for _, r in rows)}
    if not quiet:
        print("  %-34s 합 %+7.2f → %+7.2f (차이 %+6.2f%%p) · 넘긴 밤 %3d(내일 산 날 %2d) · 밤의 값 %+6.2f · 비용 몫 %+5.2f · 해마다 %s · 줄어든 폭 %.1f → %.1f · 가장 나쁜 날 %.2f → %.2f%s" % (
            mode_name, tot_b, tot_c, tot_c - tot_b, len(nights), go_n, nv, cv, " ".join("%+.1f" % res["years"][y] for y in YEARS),
            res["mdd_base"], res["mdd"], res["worst_base"], res["worst"], ("  밤 평균 %+.3f%% t %+.2f" % (ns["mean"], ns["t"])) if ns else ""))
    if save:
        L.write_csv(cid, [(d, b, r) for (d, r), (_, b) in zip(rows, base)])
        with open(os.path.join(L.OUT, cid + "_nights.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "mode", "H", "night", "next_go", "out", "cost", "leg", "day"])
            for n in nights:
                w.writerow([n["d"], n["mode"], "%.4f" % n["H"], "%.4f" % n["night"], int(n["next_go"]), n.get("out", ""), "%.4f" % n.get("cost", 0.0), n["leg"], "%.4f" % n["day"]])
    return res


def x7(U, tag):
    """산 날의 밤(밤 B 아닌 밤)을 살 때 아는 값으로 나눈 칸마다."""
    print("\n[X7] 산 날의 밤, 칸마다 — %s (넣은 돈 대비 %%, 비용 0)" % tag)
    N = []
    for k in range(len(U) - 1):
        u = U[k]
        if u["go"]:
            N.append((u, (U[k + 1]["o"] / u["c"] - 1) * 100))
    cells = [("모든 산 날의 밤", lambda u: True), ("밤 B와 겹친 밤", lambda u: u["nb"]), ("밤 B 아닌 밤", lambda u: not u["nb"])]
    nb = lambda f: (lambda u: (not u["nb"]) and f(u))
    spx = lambda u: L.spx_chg_before(u["d"])
    cells += [("다리 P", nb(lambda u: u["leg"] == "P")), ("다리 G", nb(lambda u: u["leg"] == "G")), ("다리 PG", nb(lambda u: u["leg"] == "PG")),
              ("pup2 ≥ a + 0.04", nb(lambda u: u["pup2"] >= u["a"] + 0.04)), ("pup2 < a + 0.04", nb(lambda u: u["pup2"] < u["a"] + 0.04)),
              ("vw < 1(출렁이는 때)", nb(lambda u: u["vw"] < 1)), ("vw = 1", nb(lambda u: u["vw"] >= 1)),
              ("금요일(주말을 넘김)", nb(lambda u: u["wd"] == 4)), ("금요일 아님", nb(lambda u: u["wd"] != 4)),
              ("간밤 S&P500 하락", nb(lambda u: (spx(u) or 0) < 0)), ("간밤 S&P500 상승", nb(lambda u: (spx(u) or 0) >= 0)),
              ("앞날 VIX ≥ 20", nb(lambda u: (L.vix_before(u["d"]) or 0) >= 20)), ("앞날 VIX < 20", nb(lambda u: (L.vix_before(u["d"]) or 0) < 20)),
              ("손실로 끝난 날", nb(lambda u: pnl(u) < 0)), ("이익으로 끝난 날", nb(lambda u: pnl(u) >= 0))]
    out = {}
    for nm, f in cells:
        xs = [(u["d"], r) for u, r in N if f(u)]
        s = L.tstat([r for _, r in xs])
        yy = L.by_year(xs)
        pos = sum(1 for y in YEARS if y in yy and yy[y]["mean"] > 0)
        print("  %-22s %s · 해마다 %s (+인 해 %d)" % (nm, L.fmt(s), " ".join("%s %+.2f(%d)" % (y[2:], yy[y]["mean"], yy[y]["n"]) if y in yy else "%s -" % y[2:] for y in YEARS), pos))
        out[nm] = dict(s, years={y: (yy[y]["n"], yy[y]["mean"]) for y in yy}, pos_years=pos)
    return out


def old_nights(code):
    """옛 기간(2019 ~ 2020, a 0.58 · 간격 안 씀)의 산 날 밤. long/<종목>.csv로."""
    with open(os.path.join(L.DATA, "long", code + ".csv"), encoding="utf-8") as f:
        R = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f) if float(r["o"]) > 0]
    P = L.D().pup
    out = []
    for j in range(6, len(R) - 1):
        d, o, h, l, c = R[j]
        if not "20190101" <= d <= "20201231":
            continue
        p = P.get(d) or {}
        if p.get("pup2") is None or p["pup2"] < L.OLD["a"]:
            continue
        v5 = sum((x[2] - x[3]) / x[1] * 100 for x in R[j - 5:j]) / 5
        px = o * (1 + L.slip(o, v5) / 100)
        out.append({"d": d, "o": o, "h": h, "l": l, "c": c, "px": px, "v5": v5, "night": (R[j + 1][1] / c - 1) * 100, "nb": L.night_b(d) if d >= "20191101" else None})
    return out


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    costx = 0.5 if "--half" in sys.argv else 2.0 if "--double" in sys.argv else 1.0
    save = costx == 1.0
    R = {"costx": costx, "x1": {}, "x2": [], "x3": [], "x7": {}, "old": {}}
    tests = 0
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        U = L.days(code, frac, "20210101", L.LOCK_DAY)
        U_all = L.days(code, frac, "20191201", L.LOCK_DAY)          # 조건 고르기용(2020년부터)
        tag = "%s %.0f%%" % (code, frac * 100)
        chk, _ = simulate(U, None, 1.0)
        if code == "233740" and costx == 1.0:
            from sim import day_eval as DE
            m = DE.load_strat(os.path.join(os.path.dirname(DE.__file__), "day_strats", "base_cal2.py"))
            rows, _, _ = DE.run(m.make(dict(m.PARAMS)), L.D(), "gen", "20210101", L.LOCK_DAY)
            bad = sum(1 for (d, r), x in zip(chk, rows) if d != x[0] or abs(r - x[1]) > 1e-9)
            print("기준선 맞대기(시험대 낮 층 대 여기): 날 %d · 다른 날 %d · 합 %+.2f%% 대 %+.2f%%" % (len(rows), bad, L.compound([x[1] for x in rows]), L.compound([r for _, r in chk])))
        if code == "233740":
            R["x1"][code] = x1(U, tag)
            tests += len(COND)
        pick = wf_cond(U_all)
        print("\n[X2] 낮 → 낮 넘기기 — %s, 비용 × %.1f   (해마다 고른 조건: %s)" % (tag, costx, json.dumps(pick, ensure_ascii=False)))
        carry = [("C1 늘", lambda k, U: "judge"),
                 ("C2 오늘 pup2 ≥ a + 0.03", lambda k, U: "judge" if COND["③ 오늘 pup2 ≥ a + 0.03"](k, U) else None),
                 ("C3 '크게 오른 시작' 다리", lambda k, U: "judge" if U[k]["leg"] in ("G", "PG") else None),
                 ("C4 어제도 산 날", lambda k, U: "judge" if k > 0 and U[k - 1]["go"] else None),
                 ("C5 앞의 해에서 고른 조건", lambda k, U: "judge" if pick.get(U[k]["d"][:4]) and COND[pick[U[k]["d"][:4]]](k, U) else None)]
        for j, (nm, rule) in enumerate(carry, 1):
            R["x2"].append(report(tag, U, rule, "x2_c%d_%s" % (j, code), costx, nm, save))
            tests += 1
        print("\n[X3] 손실로 끝난 산 날은 다음 날 시가 단일가에 — %s" % tag)
        for j, (nm, f) in enumerate(LOSS.items(), 1):
            R["x3"].append(report(tag, U, (lambda f: lambda k, U: "open" if f(k, U) else None)(f), "x3_l%d_%s" % (j, code), costx, nm, save))
            tests += 1
        if costx == 1.0:
            R["x7"][code] = x7(U, tag)
            tests += 12
            O = old_nights(code)
            print("\n[옛 기간 2019 ~ 2020] 산 날(pup2 ≥ 0.58) %d일의 밤 — %s" % (len(O), tag))
            R["old"][code] = {}
            for nm, f in (("모든 산 날의 밤", lambda u: True), ("L1 종가 < 산 값", lambda u: u["c"] < u["px"]),
                          ("L2 종가 위치 ≤ 0.25", lambda u: clv(u) <= 0.25), ("L3 그날 손익 ≤ −0.5 × vol5", lambda u: (u["c"] / u["px"] - 1) * 100 <= -0.5 * u["v5"]),
                          ("이익으로 끝난 날", lambda u: u["c"] >= u["px"])):
                xs = [(u["d"], u["night"]) for u in O if f(u)]
                s = L.tstat([r for _, r in xs])
                yy = L.by_year(xs)
                print("  %-26s %s · %s" % (nm, L.fmt(s), " ".join("%s %+.2f(%d)" % (y, v["mean"], v["n"]) for y, v in yy.items())))
                R["old"][code][nm] = dict(s, years={y: (v["n"], v["mean"]) for y, v in yy.items()})
            tests += 3
    R["tests"] = tests
    print("\n돌린 시험 수(이번 실행): %d" % tests)
    with open(os.path.join(L.OUT, "carry%s.json" % ("" if costx == 1.0 else "_x%.1f" % costx)), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
