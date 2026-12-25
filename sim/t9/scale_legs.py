#!/usr/bin/env python3
"""팀 9 · scale(더 사기 · 줄이기): 산 날 안에서, 그리고 산 날들 사이에서 넣는 돈을 바꾸는 규칙을 잰다. 주문 없음.

가설과 올리는 선은 collect/data/team9/scale/registry.md(자료를 보기 전에 적음). 사는 날 · 9시 1분의 산 값 px · 넣는 비율 w는
sim.exit_study.buy_days(지금 규칙 base_cal2)에서 그대로 받는다. 파는 것은 모두 종가 단일가.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.scale_legs daily     일봉 2021-01 ~ 2025-06: S1 눌림 지정가 · S2 깎아 둔 돈 · S3 불타기 · S4 사다리 · S7 연달아 손익
  DAY_EVAL_LOCK=20251231 python3 -m sim.t9.scale_legs hour      1시간봉 2023-12-21 ~ 2025-12-31: S5 안 내려오면 T시에 · S6 그 시각의 상태 (+ S1 · S3을 1시간봉 길로 다시)
  DAY_EVAL_LOCK=20260630 python3 -m sim.t9.scale_legs min       1분봉 2025-12 ~ 2026-06-30: S8 일봉 근사의 어긋남(확인만)

체결(불리하게)
  눌림 지정가  선 L = px × (1 − k × vol5%)를 호가로 내림. 저가 ≤ L − 한 칸일 때만 L에 체결
  따라 사기    선 L = px × (1 + k × vol5%)를 호가로 올림. 고가 ≥ L이면 max(L, 그 봉 시가) + 한 칸
  시각에 사기  그 시각 값 + 한 칸
  수수료 한쪽 0.015%
견줌: base(한 번에 사서 종가) · 같은 돈 기준선(base × 후보의 평균 넣은 돈 ÷ base의 평균 넣은 돈).
결과: collect/data/team9/scale/res_<mode>.json, 날마다 값 all_<mode>.csv(id,code,d,base,cand,inv_base,inv_cand), 후보별 <id>.csv(d,base,cand).
"""
import csv
import json
import math
import os
import sys

BOUND = {"daily": "20250630", "hour": "20251231", "min": "20260630"}
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "collect", "data", "team9", "scale")
CODES = [("233740", 1.0, "gen"), ("229200", 0.7, "pen"), ("122630", 1.0, "gen"), ("233160", 1.0, "gen"), ("091160", 1.0, "gen")]
MAIN = "233740"
DIPS = (0.25, 0.35, 0.5, 0.7, 0.75, 1.0, 1.5)
UPS = (0.25, 0.5, 0.75, 1.0)
HOURS = ("1000", "1100", "1200", "1300", "1400")


def _need_lock(mode):
    cur = os.environ.get("DAY_EVAL_LOCK")
    if not cur or cur > BOUND[mode]:
        sys.exit("DAY_EVAL_LOCK=%s 를 걸고 돌린다(%s)" % (BOUND[mode], mode))
    return cur


def fl(p, tk):
    return math.floor(p / tk + 1e-9) * tk


def ce(p, tk):
    return math.ceil(p / tk - 1e-9) * tk


def ret(px, sell, fee=0.00015):
    return (sell * (1 - fee)) / (px * (1 + fee)) * 100 - 100


# ---------------------------------------------------------------- 몫(leg): 한 단위를 그 값에 사서 종가에 팔았을 때의 %
def dip_line(g, k):
    return fl(g["px"] * (1 - k * g["v5"] / 100), g["tk"])


def up_line(g, k):
    return ce(g["px"] * (1 + k * g["v5"] / 100), g["tk"])


def dip_daily(g, k):
    L = dip_line(g, k)
    return ret(L, g["c"]) if g["l"] <= L - g["tk"] else None


def up_daily(g, k):
    L = up_line(g, k)
    return ret(L + g["tk"], g["c"]) if g["h"] >= L else None


def dip_path(g, k, bars, until=None):
    """→ (손익 % 또는 None, 체결된 봉의 끝 시각). until: 그 시각에 끝나는 봉까지만 본다."""
    L = dip_line(g, k)
    for b in bars:
        if b[3] <= L - g["tk"]:
            return ret(L, g["c"]), b[0]                       # 선보다 아래에서 열려도 L에 산 것으로(불리하게)
        if until and b[0] == until:
            break
    return None, None


def up_path(g, k, bars):
    L = up_line(g, k)
    for b in bars:
        if b[2] >= L:
            return ret(max(L, b[1]) + g["tk"], g["c"]), b[0]
    return None, None


def at_time(g, T, bars):
    """T시에 끝나는 봉의 종가 → (z = 산 값 대비 폭 배수, 그 값 + 한 칸에 사서 종가까지 %)."""
    for b in bars:
        if b[0] == T:
            c = b[4]
            return (c / g["px"] - 1) * 100 / g["v5"], ret(c + g["tk"], g["c"])
    return None, None


# ---------------------------------------------------------------- 셈
def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m / math.sqrt(v / n) if v > 0 else 0.0


def mdd(xs):
    cum = peak = dd = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    return dd


def summarize(rows, split):
    """rows = [(d, base, cand, inv_base, inv_cand)] → 통계. 같은 돈 기준선 = base × (평균 inv_cand ÷ 평균 inv_base)."""
    n = len(rows)
    if not n:
        return None
    ib = sum(r[3] for r in rows) / n
    ic = sum(r[4] for r in rows) / n
    k = ic / ib if ib > 0 else 1.0
    b = [r[1] for r in rows]
    c = [r[2] for r in rows]
    s = [k * x for x in b]
    d1 = [x - y for x, y in zip(c, b)]
    d2 = [x - y for x, y in zip(c, s)]
    h1 = [i for i, r in enumerate(rows) if r[0] <= split]
    h2 = [i for i, r in enumerate(rows) if r[0] > split]
    return {"n": n, "base": sum(b), "cand": sum(c), "inv_base": ib, "inv_cand": ic, "same": sum(s),
            "d_base": sum(d1), "t_base": tstat(d1), "d_same": sum(d2), "t_same": tstat(d2),
            "worst": min(c), "worst_base": min(b), "worst_same": min(s), "mdd": mdd(c), "mdd_base": mdd(b), "mdd_same": mdd(s),
            "h1_same": sum(d2[i] for i in h1), "h2_same": sum(d2[i] for i in h2), "h1_cand": sum(c[i] for i in h1), "h2_cand": sum(c[i] for i in h2),
            "h1_base": sum(b[i] for i in h1), "h2_base": sum(b[i] for i in h2), "win": sum(x > 0 for x in c)}


def leg_stat(xs):
    n = len(xs)
    return {"n": n, "mean": sum(xs) / n if n else 0.0, "t": tstat(xs), "up": sum(x > 0 for x in xs), "worst": min(xs) if xs else 0.0}


# ---------------------------------------------------------------- 후보(일봉)
def cands_daily(cap):
    """[(id, 갈래, 함수 g → (계좌 손익 %, 넣은 돈))]. cap = 계좌 한도(frac)."""
    C = []

    def s1(f0, k):
        def f(g):
            r0, w, x = ret(g["px"], g["c"]), g["w"], dip_daily(g, k)
            return f0 * w * r0 + ((1 - f0) * w * x if x is not None else 0.0), f0 * w + ((1 - f0) * w if x is not None else 0.0)
        return f
    for f0 in (0.0, 0.3, 0.5, 0.7):
        for k in (0.25, 0.5, 0.75, 1.0):
            C.append(("S1_f%02d_k%03d" % (f0 * 100, k * 100), "S1", s1(f0, k)))

    def s2(r, k, leg=dip_daily):
        def f(g):
            r0, w = ret(g["px"], g["c"]), g["w"]
            e = r * max(0.0, cap - w)
            x = leg(g, k) if e > 1e-9 else None
            return w * r0 + (e * x if x is not None else 0.0), w + (e if x is not None else 0.0)
        return f
    for r in (0.5, 1.0):
        for k in (0.5, 0.75, 1.0, 1.5):
            C.append(("S2_r%03d_k%03d" % (r * 100, k * 100), "S2", s2(r, k)))
    C.append(("S2_full", "S2x", lambda g: (cap * ret(g["px"], g["c"]), cap)))             # 견줌: 출렁임 맞춤 끔

    def s3(f0, k):
        def f(g):
            r0, w, x = ret(g["px"], g["c"]), g["w"], up_daily(g, k)
            return f0 * w * r0 + ((1 - f0) * w * x if x is not None else 0.0), f0 * w + ((1 - f0) * w if x is not None else 0.0)
        return f
    for f0 in (0.3, 0.5, 0.7):
        for k in UPS:
            C.append(("S3_f%02d_k%03d" % (f0 * 100, k * 100), "S3", s3(f0, k)))
    for k in UPS:
        C.append(("S3b_k%03d" % (k * 100), "S3b", s2(1.0, k, up_daily)))

    def s4(shape, steps):
        def f(g):
            r0, w = ret(g["px"], g["c"]), g["w"]
            pnl, inv = shape[0] * w * r0, shape[0] * w
            for x, k in zip(shape[1:], steps):
                y = dip_daily(g, k)
                if y is not None:
                    pnl, inv = pnl + x * w * y, inv + x * w
            return pnl, inv
        return f
    for nm, shape in (("eq", (0.34, 0.33, 0.33)), ("back", (0.2, 0.3, 0.5)), ("front", (0.5, 0.3, 0.2))):
        for st in ((0.35, 0.7), (0.5, 1.0)):
            C.append(("S4_%s_%03d_%03d" % (nm, st[0] * 100, st[1] * 100), "S4", s4(shape, st)))
    return C


def streak_rows(G, cap, kind, n, m):
    """S7: 앞의 산 날 n번이 연달아 손실(kind='L') · 이익('W')이면 이번 산 날의 w × m(한도 cap 안). → rows"""
    rows, hist = [], []
    for g in G:
        r0, w = ret(g["px"], g["c"]), g["w"]
        hit = len(hist) >= n and all((x <= 0) if kind == "L" else (x > 0) for x in hist[-n:])
        w2 = min(cap, w * m) if hit else w
        rows.append((g["d"], w * r0, w2 * r0, w, w2))
        hist.append(r0)
    return rows


# ---------------------------------------------------------------- 돌리기
def load(mode):
    from sim import exit_study as X
    G = {}
    for code, frac, acct in CODES:
        G[code] = X.buy_days(code, frac, acct, a="20210101", b=BOUND[mode])
    return X, G


def write_rows(W, cid, code, rows, also_file):
    for r in rows:
        W.writerow([cid, code, r[0], "%.5f" % r[1], "%.5f" % r[2], "%.4f" % r[3], "%.4f" % r[4]])
    if also_file:
        with open(os.path.join(OUT, "%s_%s.csv" % (cid, code)), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for r in rows:
                w.writerow([r[0], "%.5f" % r[1], "%.5f" % r[2]])


def show(title, res, fam, split_name):
    print("\n== %s  (233740: 합 · 평균 넣은 돈 · base와의 차이(t) · 같은 돈 기준선과의 차이(t) · 가장 나쁜 날(같은 돈) · 줄어든 폭(같은 돈) · %s · 다른 종목의 같은 돈 차이)" % (title, split_name))
    for cid, e in res.items():
        if e["fam"] != fam:
            continue
        s = e["by"].get(MAIN)
        if not s:
            continue
        oth = " ".join("%s %+.1f" % (c[:6], e["by"][c]["d_same"]) for c, _, _ in CODES[1:] if e["by"].get(c))
        print("  %-22s 합 %+7.2f 돈 %.2f | base %+6.2f(t %+.1f) | 같은돈 %+6.2f(t %+.1f) | 나쁜날 %+.2f(%+.2f) 폭 %+.2f(%+.2f) | %+.1f / %+.1f | %s" % (
            cid, s["cand"], s["inv_cand"], s["d_base"], s["t_base"], s["d_same"], s["t_same"], s["worst"], s["worst_same"], s["mdd"], s["mdd_same"],
            s["h1_same"], s["h2_same"], oth))


def run_daily():
    _need_lock("daily")
    X, G = load("daily")
    split = "20221231"
    res, legs = {}, {}
    os.makedirs(OUT, exist_ok=True)
    fa = open(os.path.join(OUT, "all_daily.csv"), "w", newline="")
    W = csv.writer(fa)
    W.writerow(["id", "code", "d", "base", "cand", "inv_base", "inv_cand"])
    tests = 0
    for code, frac, acct in CODES:
        g_ = G[code]
        # 몫의 표: 한 단위를 그 선에서 사서 종가까지
        r0 = [ret(g["px"], g["c"]) for g in g_]
        T = {"n": len(g_), "first": g_[0]["d"], "last": g_[-1]["d"], "base_unit": leg_stat(r0), "w_mean": sum(g["w"] for g in g_) / len(g_),
             "w_lt": sum(g["w"] < frac - 1e-9 for g in g_), "dip": {}, "up": {}}
        for k in DIPS:
            hit = [(dip_daily(g, k), ret(g["px"], g["c"]), g["d"]) for g in g_]
            hh = [x for x in hit if x[0] is not None]
            T["dip"][str(k)] = dict(leg_stat([x[0] for x in hh]), base_on_hit=sum(x[1] for x in hh) / len(hh) if hh else 0.0,
                                    h1=leg_stat([x[0] for x in hh if x[2] <= split]), h2=leg_stat([x[0] for x in hh if x[2] > split]))
        for k in UPS:
            hit = [(up_daily(g, k), ret(g["px"], g["c"]), g["d"]) for g in g_]
            hh = [x for x in hit if x[0] is not None]
            T["up"][str(k)] = dict(leg_stat([x[0] for x in hh]), base_on_hit=sum(x[1] for x in hh) / len(hh) if hh else 0.0,
                                   h1=leg_stat([x[0] for x in hh if x[2] <= split]), h2=leg_stat([x[0] for x in hh if x[2] > split]))
        legs[code] = T
        for cid, fam, fn in cands_daily(frac):
            rows = []
            for g in g_:
                pnl, inv = fn(g)
                rows.append((g["d"], g["w"] * ret(g["px"], g["c"]), pnl, g["w"], inv))
            res.setdefault(cid, {"fam": fam, "by": {}})["by"][code] = summarize(rows, split)
            write_rows(W, cid, code, rows, code in (MAIN, "229200"))
            tests += fam != "S2x"
        for kind, ns, ms in (("L", (1, 2, 3), (0.0, 0.5, 1.5)), ("W", (1, 2), (0.5, 1.5))):
            for n in ns:
                for m in ms:
                    cid = "S7_%s%d_m%03d" % (kind, n, m * 100)
                    rows = streak_rows(g_, frac, kind, n, m)
                    res.setdefault(cid, {"fam": "S7", "by": {}})["by"][code] = summarize(rows, split)
                    write_rows(W, cid, code, rows, code in (MAIN, "229200"))
                    tests += 1
    fa.close()
    # 미리 정한 갈래(233740만): 간격 다리로 산 날 / 오를 가능성 다리로 산 날
    P = json.load(open(os.path.join(ROOT, "collect", "data", "pup_233740.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(ROOT, "collect", "data", "rethink.json"), encoding="utf-8"))["params"]["B"]
    sl = {"gapleg": [], "pupleg": []}
    for g in G[MAIN]:
        p, q = P.get(g["d"]) or {}, plan.get(g["d"][:4]) or {}
        sl["pupleg" if (p.get("pup2") or 0) >= q.get("a", 9) else "gapleg"].append(g)
    slices = {}
    for nm, gs in sl.items():
        slices[nm] = {"n": len(gs), "base_unit": leg_stat([ret(g["px"], g["c"]) for g in gs]), "S1": {}}
        for cid, fam, fn in cands_daily(1.0):
            if fam != "S1":
                continue
            rows = [(g["d"], g["w"] * ret(g["px"], g["c"]), fn(g)[0], g["w"], fn(g)[1]) for g in gs]
            slices[nm]["S1"][cid] = summarize(rows, split)
            tests += 1
        slices[nm]["dip"] = {str(k): leg_stat([x for x in (dip_daily(g, k) for g in gs) if x is not None]) for k in DIPS}
    json.dump({"mode": "daily", "lock": os.environ["DAY_EVAL_LOCK"], "split": split, "tests": tests, "legs": legs, "res": res, "slices": slices},
              open(os.path.join(OUT, "res_daily.json"), "w"), ensure_ascii=False, indent=1)
    # ---- 화면
    print("일봉 %s ~ %s, 잠금 %s, 시험 %d가지" % (legs[MAIN]["first"], legs[MAIN]["last"], os.environ["DAY_EVAL_LOCK"], tests))
    print("\n== 몫의 표(한 단위를 그 선에서 사서 종가까지 %, 비용 뺌)")
    for code, frac, _ in CODES:
        T = legs[code]
        print(" %s 산 날 %d(w 평균 %.2f, 깎인 날 %d) base 한 단위 평균 %+.3f%% (t %.1f, 이익 %d)" % (code, T["n"], T["w_mean"], T["w_lt"], T["base_unit"]["mean"], T["base_unit"]["t"], T["base_unit"]["up"]))
        for nm, ks in (("dip", DIPS), ("up", UPS)):
            for k in ks:
                e = T[nm][str(k)]
                print("    %s %.2f폭: 닿은 날 %3d(%2.0f%%) 몫 평균 %+.3f%% (t %+.1f, 이익 %d, 가장 나쁜 %+.2f) · 그 날의 base %+.3f%% · 앞 %+.2f(%d) 뒤 %+.2f(%d)" % (
                    "눌림" if nm == "dip" else "오름", k, e["n"], 100.0 * e["n"] / T["n"], e["mean"], e["t"], e["up"], e["worst"], e["base_on_hit"],
                    e["h1"]["mean"], e["h1"]["n"], e["h2"]["mean"], e["h2"]["n"]))
    for fam, title in (("S1", "S1 눌림 지정가로 나눠 사기"), ("S2", "S2 깎아 둔 돈을 눌림에"), ("S2x", "견줌: 출렁임 맞춤 끔"), ("S3", "S3 불타기"), ("S3b", "S3b 깎아 둔 돈으로 불타기"),
                       ("S4", "S4 사다리"), ("S7", "S7 연달아 손익 뒤 크기")):
        show(title, res, fam, "앞(~2022) / 뒤(2023~) 같은 돈 차이")
    for nm in sl:
        e = slices[nm]
        print("\n== 갈래 %s: %d일, base 한 단위 %+.3f%% (t %.1f)" % (nm, e["n"], e["base_unit"]["mean"], e["base_unit"]["t"]))
        print("   눌림 몫: " + " · ".join("%s폭 %+.2f%%(%d일, t %+.1f)" % (k, v["mean"], v["n"], v["t"]) for k, v in e["dip"].items()))
        for cid, s in e["S1"].items():
            if s:
                print("   %-16s 합 %+7.2f(base %+7.2f) 같은돈 %+6.2f (t %+.1f)" % (cid, s["cand"], s["base"], s["d_same"], s["t_same"]))


def hour_days(X, code, g_):
    """1시간봉이 있는 산 날: [(g, bars)]. 일봉의 저가 ~ 고가로 자른다. 분배금으로 값의 높이가 어긋난 날은 일봉 시가에 맞춘다."""
    P = X.hour_paths(code)
    out, fixed = [], 0
    for g in g_:
        p = P.get(g["d"])
        if not p or len(p) < 5:
            continue
        k = g["o"] / p[0][1] if p[0][1] > 0 else 1.0
        if abs(k - 1) > 0.0005:                               # 분배금으로 고친 일봉과 야후 1시간봉은 높이가 늘 같은 비율로 어긋난다(233160 −0.20% · 229200 −0.35% · 091160 −1.39%)
            p = [(b[0], b[1] * k, b[2] * k, b[3] * k, b[4] * k) for b in p]
            fixed += 1
        out.append((g, X.clip(p, g["l"], g["h"])))
    return out, fixed


def run_hour():
    _need_lock("hour")
    X, G = load("hour")
    split = "20241231"
    res, legs, tests = {}, {}, 0
    fa = open(os.path.join(OUT, "all_hour.csv"), "w", newline="")
    W = csv.writer(fa)
    W.writerow(["id", "code", "d", "base", "cand", "inv_base", "inv_cand"])
    pool = {}                                    # S6 몫을 날로 묶기: {(T, 방향, k): {날: [몫 %]}}
    for code, frac, acct in CODES:
        H, fixed = hour_days(X, code, G[code])
        T = {"n": len(H), "fixed": fixed, "first": H[0][0]["d"] if H else "", "last": H[-1][0]["d"] if H else "",
             "base_unit": leg_stat([ret(g["px"], g["c"]) for g, _ in H]), "dip": {}, "up": {}, "state": {}}
        for k in DIPS:
            xs = [(dip_path(g, k, b)[0], dip_daily(g, k)) for g, b in H]
            T["dip"][str(k)] = dict(leg_stat([x[0] for x in xs if x[0] is not None]), daily_hit=sum(x[1] is not None for x in xs))
        for k in UPS:
            xs = [up_path(g, k, b)[0] for g, b in H]
            T["up"][str(k)] = leg_stat([x for x in xs if x is not None])
        legs[code] = T

        def add(cid, fam, rows, keep=True):
            nonlocal tests
            res.setdefault(cid, {"fam": fam, "by": {}})["by"][code] = summarize(rows, split)
            write_rows(W, cid, code, rows, code in (MAIN, "229200"))
            tests += keep

        # S1 · S3을 1시간봉 길로(같은 날, 일봉 근사와 견주려고 — 시험 수에 넣지 않는다)
        for f0, k in ((0.5, 0.5), (0.5, 1.0), (0.0, 0.5)):
            rows = []
            for g, b in H:
                r0, w, x = ret(g["px"], g["c"]), g["w"], dip_path(g, k, b)[0]
                rows.append((g["d"], w * r0, f0 * w * r0 + ((1 - f0) * w * x if x is not None else 0.0), w, f0 * w + ((1 - f0) * w if x is not None else 0.0)))
            add("S1h_f%02d_k%03d" % (f0 * 100, k * 100), "S1h", rows, False)
        for f0, k in ((0.5, 0.5), (0.5, 1.0)):
            rows = []
            for g, b in H:
                r0, w, x = ret(g["px"], g["c"]), g["w"], up_path(g, k, b)[0]
                rows.append((g["d"], w * r0, f0 * w * r0 + ((1 - f0) * w * x if x is not None else 0.0), w, f0 * w + ((1 - f0) * w if x is not None else 0.0)))
            add("S3h_f%02d_k%03d" % (f0 * 100, k * 100), "S3h", rows, False)
        # S5 안 내려오면 T시에 채우기(절반 + 절반)
        for k in (0.25, 0.5, None):
            for Tm in ("1000", "1100", "1300", "1400"):
                rows = []
                for g, b in H:
                    r0, w = ret(g["px"], g["c"]), g["w"]
                    x = dip_path(g, k, b, until=Tm)[0] if k is not None else None
                    if x is None:
                        x = at_time(g, Tm, b)[1]
                    rows.append((g["d"], w * r0, 0.5 * w * r0 + (0.5 * w * x if x is not None else 0.0), w, 0.5 * w + (0.5 * w if x is not None else 0.0)))
                add("S5_%s_T%s" % ("k%03d" % (k * 100) if k is not None else "any", Tm[:2]), "S5" if k is not None else "S5c", rows)
        # S6 그 시각의 상태를 보고 더 사기
        for Tm in HOURS:
            st = [(g, at_time(g, Tm, b)) for g, b in H]
            for dr in ("dip", "up"):
                for k in (0.25, 0.5):
                    ok = lambda z: z is not None and (z <= -k if dr == "dip" else z >= k)
                    xs = [(g["d"], y) for g, (z, y) in st if ok(z)]
                    T["state"]["%s_%s_%s" % (Tm, dr, k)] = dict(leg_stat([y for _, y in xs]), h1=leg_stat([y for d, y in xs if d <= split]), h2=leg_stat([y for d, y in xs if d > split]))
                    for d, y in xs:
                        pool.setdefault("%s_%s_%s" % (Tm, dr, k), {}).setdefault(d, []).append(y)
                    rs, rr = [], []
                    for g, (z, y) in st:
                        r0, w = ret(g["px"], g["c"]), g["w"]
                        hit = ok(z)
                        rs.append((g["d"], w * r0, 0.5 * w * r0 + (0.5 * w * y if hit else 0.0), w, 0.5 * w + (0.5 * w if hit else 0.0)))
                        e = min(max(0.0, frac - w), 0.5 * frac)
                        rr.append((g["d"], w * r0, w * r0 + (e * y if hit and e > 1e-9 else 0.0), w, w + (e if hit and e > 1e-9 else 0.0)))
                    add("S6_%s_%s_k%03d_same" % (Tm[:2], dr, k * 100), "S6same", rs)
                    add("S6_%s_%s_k%03d_res" % (Tm[:2], dr, k * 100), "S6res", rr)
    fa.close()
    pooled = {}
    for key, D in pool.items():
        ds = sorted(D)
        xs = [sum(D[d]) / len(D[d]) for d in ds]
        pooled[key] = dict(leg_stat(xs), days=len(ds), y24=leg_stat([x for d, x in zip(ds, xs) if d <= split]), y25=leg_stat([x for d, x in zip(ds, xs) if d > split]))
    json.dump({"mode": "hour", "lock": os.environ["DAY_EVAL_LOCK"], "split": split, "tests": tests, "legs": legs, "res": res, "pooled": pooled},
              open(os.path.join(OUT, "res_hour.json"), "w"), ensure_ascii=False, indent=1)
    print("1시간봉, 잠금 %s, 시험 %d가지" % (os.environ["DAY_EVAL_LOCK"], tests))
    for code, _, _ in CODES:
        T = legs[code]
        print(" %s 산 날 %d(%s ~ %s, 높이 맞춘 날 %d) base 한 단위 %+.3f%% (t %.1f)" % (code, T["n"], T["first"], T["last"], T["fixed"], T["base_unit"]["mean"], T["base_unit"]["t"]))
        print("    눌림 몫: " + " · ".join("%s폭 %+.2f%%(%d일·일봉 %d, t %+.1f)" % (k, v["mean"], v["n"], v["daily_hit"], v["t"]) for k, v in T["dip"].items()))
        print("    오름 몫: " + " · ".join("%s폭 %+.2f%%(%d일, t %+.1f)" % (k, v["mean"], v["n"], v["t"]) for k, v in T["up"].items()))
    print("\n== S6 그 시각의 상태 → 그때 사서 종가까지(한 단위 %, 비용 뺌). 종목별 n · 평균(t), 그리고 다섯 종목을 날로 묶은 값")
    for Tm in HOURS:
        for dr in ("dip", "up"):
            for k in (0.25, 0.5):
                key = "%s_%s_%s" % (Tm, dr, k)
                per = " ".join("%s %d일 %+.2f(%+.1f)" % (c[:6], legs[c]["state"][key]["n"], legs[c]["state"][key]["mean"], legs[c]["state"][key]["t"]) for c, _, _ in CODES)
                p = pooled.get(key)
                print("  %s시 %s %.2f폭 | %s | 묶음 %s" % (Tm[:2], "눌림" if dr == "dip" else "오름", k, per,
                      "%d일 %+.2f%% (t %+.1f) 2024 %+.2f(%d) 2025 %+.2f(%d)" % (p["days"], p["mean"], p["t"], p["y24"]["mean"], p["y24"]["n"], p["y25"]["mean"], p["y25"]["n"]) if p else "-"))
    for fam, title in (("S1h", "S1을 1시간봉 길로"), ("S3h", "S3을 1시간봉 길로"), ("S5", "S5 안 내려오면 T시에 채우기"), ("S5c", "S5 대조: 눌림과 상관없이 T시에 나머지"),
                       ("S6same", "S6 같은 돈(절반 + 조건이 맞으면 절반)"), ("S6res", "S6 깎아 둔 돈")):
        show(title, res, fam, "2024 / 2025 같은 돈 차이")


def run_min():
    _need_lock("min")
    X, G = load("min")
    out = {}
    for code in ("233740", "233160", "122630"):
        M = X.min_paths(code)
        g_ = [g for g in G[code] if g["d"] in M and g["d"] >= "20251201"]
        rows = {"n": len(g_), "dip": {}, "up": {}, "px": []}
        for g in g_:
            first, bars = M[g["d"]]
            rows["px"].append((first[4] / g["px"] - 1) * 100)                     # 실제 9시 1분 값(첫 1분봉 종가) ÷ 모델의 산 값
        for k in DIPS:
            a = b = both = 0
            sd = sm = 0.0
            pre = 0
            for g in g_:
                first, bars = M[g["d"]]
                bars = X.clip(bars, g["l"], g["h"])
                xd = dip_daily(g, k)
                xm = dip_path(g, k, bars)[0]
                a += xd is not None
                b += xm is not None
                both += xd is not None and xm is not None
                sd += g["w"] * (xd or 0.0)
                sm += g["w"] * (xm or 0.0)
                pre += xd is not None and xm is None
            rows["dip"][str(k)] = {"daily_hit": a, "min_hit": b, "both": both, "only_daily": pre, "sum_daily": sd, "sum_min": sm}
        for k in UPS:
            a = b = 0
            sd = sm = 0.0
            for g in g_:
                first, bars = M[g["d"]]
                bars = X.clip(bars, g["l"], g["h"])
                xd, xm = up_daily(g, k), up_path(g, k, bars)[0]
                a += xd is not None
                b += xm is not None
                sd += g["w"] * (xd or 0.0)
                sm += g["w"] * (xm or 0.0)
            rows["up"][str(k)] = {"daily_hit": a, "min_hit": b, "sum_daily": sd, "sum_min": sm}
        out[code] = rows
        px = rows["px"]
        print("%s 산 날 %d(2025-12 ~ %s): 첫 1분봉 종가 ÷ 모델의 산 값 평균 %+.3f%%" % (code, len(g_), os.environ["DAY_EVAL_LOCK"], sum(px) / len(px) if px else 0))
        for k in DIPS:
            e = rows["dip"][str(k)]
            print("   눌림 %.2f폭: 일봉으로 닿음 %d · 1분봉(9시 1분 뒤)으로 닿음 %d · 일봉만 %d | 몫의 합(w × %%) 일봉 %+.2f · 1분봉 %+.2f" % (k, e["daily_hit"], e["min_hit"], e["only_daily"], e["sum_daily"], e["sum_min"]))
        for k in UPS:
            e = rows["up"][str(k)]
            print("   오름 %.2f폭: 일봉 %d · 1분봉 %d | 몫의 합 일봉 %+.2f · 1분봉 %+.2f" % (k, e["daily_hit"], e["min_hit"], e["sum_daily"], e["sum_min"]))
    json.dump({"mode": "min", "lock": os.environ["DAY_EVAL_LOCK"], "res": {c: {k: v for k, v in r.items() if k != "px"} for c, r in out.items()}},
              open(os.path.join(OUT, "res_min.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in BOUND:
        sys.exit(__doc__)
    {"daily": run_daily, "hour": run_hour, "min": run_min}[mode]()
