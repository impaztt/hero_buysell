"""팀 9 둘째 바퀴 · firsthour 공통(2026-12-25). 주문 없음. 시험대 · 판정 파일 · 첫 바퀴 파일은 읽기만 한다.

산 날 첫 한 시간의 눌림 · 남는 돈 더 넣기 · 다리별 진입을 재는 틀. 등록부: collect/data/team9/r2_firsthour/registry.md

  산 날 · px · w · 다리   sim/t9/exit_lib.days (시험대를 잠근 날 뒤로 돌리지 않는 따로 계산)
  하루의 길               sim.exit_study.hour_paths → align(그날 일봉 시가에 맞춤) → 일봉 저가 ~ 고가로 자름
  칸 A(fz)                sim/day_strats/t9_day_flowsize.S.fz (전날까지의 외국인 수급 z)
  칸 D(nb_prev)           앞 거래일이 밤 B였나(exit_lib.night_b)

비용: 9시 1분 px = 시가 × (1 + cm × (0.027 × vol5 + 반 칸)%), 그 시각에 사는 것 = 그 시각 값 + cm × 한 칸,
      지정가는 저가 ≤ 선 − cm × 한 칸일 때만 선에 체결, 수수료 한쪽 cm × 0.015%. cm = 1(기본) · 2(비용 두 배).
잠금: 일봉 ~ 20250630, 1시간봉 ~ 20251231. 이 파일의 함수는 날짜를 받는 대로 돈다(검증자가 잠근 기간에 쓴다). 탐색은 r2_firsthour_run이 잠금 안에서만 부른다.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402
from sim import exit_study as X  # noqa: E402
from sim.t9 import exit_lib as EL  # noqa: E402

OUT = os.path.join(ROOT, "collect", "data", "team9", "r2_firsthour")
FEE = 0.00015
CODES = [("233740", 1.0), ("229200", 0.7), ("233160", 1.0), ("122630", 1.0), ("091160", 1.0)]
_C = {}


def fl(p, tk):
    return math.floor(p / tk + 1e-9) * tk


def ce(p, tk):
    return math.ceil(p / tk - 1e-9) * tk


def ret(buy, sell, cm=1):
    f = FEE * cm
    return (sell * (1 - f)) / (buy * (1 + f)) * 100 - 100


def fz_of(day):
    if "fz" not in _C:
        from sim.day_strats import t9_day_flowsize as FZ
        _C["fz"] = FZ.make({})
    return _C["fz"].fz(day)


def load(code, frac, a, b, hours=True):
    """달력의 모든 날(자료가 있는 날)의 표에 하루의 길(맞춘 1시간봉) · 칸을 붙인다. 산 날은 go=True."""
    U = EL.days(code, frac, a, b)
    D = EL.D()
    HP = {}
    if hours:
        key = ("hp", code)
        if key not in _C:
            _C[key] = X.hour_paths(code)
        HP = X.align({d: v for d, v in _C[key].items() if a <= d <= b}, U)
    for u in U:
        u["cap"] = frac
        u["e"] = max(0.0, frac - u["w"])
        bars = HP.get(u["d"])
        if bars and bars[0][0] == "1000" and len(bars) >= 5:
            lo, hi = u["l"], u["h"]
            cl = lambda x: min(hi, max(lo, x))
            u["bars"] = [(t, cl(o), cl(h), cl(l), cl(c)) for (t, o, h, l, c) in bars]
        else:
            u["bars"] = None
        i = u["i"]
        u["nb_prev"] = bool(i >= 1 and EL.night_b(D.days[i - 1]))
        u["fz"] = fz_of(u["d"]) if u["go"] or u.get("pup2") is not None else None
    return U


def px_of(u, cm=1):
    return u["o"] * (1 + cm * EL.slip(u["o"], u["v5"]) / 100)


def at(u, T):
    """T시에 끝난 봉의 종가(그 시각의 값). 없으면 None."""
    if not u["bars"]:
        return None
    for b in u["bars"]:
        if b[0] == T:
            return b[4]
    return None


def lo_until(u, T):
    """T시에 끝난 봉까지의 저가."""
    lo = None
    for b in u["bars"] or []:
        lo = b[3] if lo is None else min(lo, b[3])
        if b[0] == T:
            break
    return lo


def limit_fill(u, L, until=None, cm=1):
    """9시 1분부터 건 매수 지정가 L이 체결됐나(저가 ≤ L − cm × 한 칸). until: 그 시각에 끝난 봉까지만."""
    for b in u["bars"] or []:
        if b[3] <= L - cm * u["tk"] + 1e-9:
            return True
        if until and b[0] == until:
            break
    return False


def base_unit(u, cm=1):
    return ret(px_of(u, cm), u["c"], cm)


def leg_T(u, T, cm=1):
    """T시 값 + cm × 한 칸에 사서 종가까지 %(수수료 뺌)."""
    c = at(u, T)
    return None if c is None else ret(c + cm * u["tk"], u["c"], cm)


# ---------------------------------------------------------------- 규칙: u, cm → (계좌 손익 %, 넣은 돈). base = w × base_unit
def r_base(u, cm=1):
    return u["w"] * base_unit(u, cm), u["w"]


def mk_add(cond, T="1000"):
    """남는 돈 e를 조건이 맞으면 T시에 넣는다. cond(u, cm) → bool."""
    def f(u, cm=1):
        p, inv = r_base(u, cm)
        if u["e"] > 1e-9 and u["bars"]:
            x = leg_T(u, T, cm)
            if x is not None and cond(u, cm):
                return p + u["e"] * x, inv + u["e"]
        return p, inv
    return f


def c_dip(k):            # 첫 한 시간 저가 ≤ 시가 × (1 − k × vol5%)
    return lambda u, cm=1: lo_until(u, "1000") <= u["o"] * (1 - k * u["v5"] / 100) + 1e-9


def c_nodip(k):
    return lambda u, cm=1: not c_dip(k)(u, cm)


def c_below(k, T="1000"):  # T시 값 < px × (1 − k × vol5%)
    return lambda u, cm=1: at(u, T) < px_of(u, cm) * (1 - k * u["v5"] / 100)


def c_above(k, T="1000"):
    return lambda u, cm=1: at(u, T) > px_of(u, cm) * (1 + k * u["v5"] / 100)


def c_true(u, cm=1):
    return True


def r_full(u, cm=1):
    return u["cap"] * base_unit(u, cm), u["cap"]


def mk_dip_limit(k, until=None):
    """남는 돈 e를 시가 × (1 − k × vol5%) 지정가로(until까지)."""
    def f(u, cm=1):
        p, inv = r_base(u, cm)
        if u["e"] > 1e-9 and u["bars"]:
            L = fl(u["o"] * (1 - k * u["v5"] / 100), u["tk"])
            if limit_fill(u, L, until, cm):
                return p + u["e"] * ret(L, u["c"], cm), inv + u["e"]
        return p, inv
    return f


def mk_entry(sel, k, fb, daily=False):
    """sel(u)인 날만 9시 1분 대신 px − k × vol5 지정가(w 전부). fb: 'skip' · '1000' · '1100'(그 시각에 시장가). k=None이면 지정가 없이 fb 시각에 삼."""
    def f(u, cm=1):
        if not sel(u):
            return r_base(u, cm)
        w = u["w"]
        if k is not None:
            L = fl(px_of(u, cm) * (1 - k * u["v5"] / 100), u["tk"])
            if daily:
                hit = u["l"] <= L - cm * u["tk"] + 1e-9
            else:
                if not u["bars"]:
                    return r_base(u, cm)
                hit = limit_fill(u, L, None if fb == "skip" else fb, cm)
            if hit:
                return w * ret(L, u["c"], cm), w
        if fb == "skip":
            return 0.0, 0.0
        x = leg_T(u, fb, cm)
        if x is None:
            return r_base(u, cm)
        return w * x, w
    return f


def mk_pyramid(sel, k):
    """(일봉) sel(u)인 날, 고가 ≥ px × (1 + k × vol5%)면 남는 돈 e를 그 선 + 한 칸에 따라 삼."""
    def f(u, cm=1):
        p, inv = r_base(u, cm)
        if u["e"] > 1e-9 and sel(u):
            L = ce(px_of(u, cm) * (1 + k * u["v5"] / 100), u["tk"])
            if u["h"] >= L:
                return p + u["e"] * ret(L + cm * u["tk"], u["c"], cm), inv + u["e"]
        return p, inv
    return f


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


def stat(xs):
    n = len(xs)
    return {"n": n, "mean": sum(xs) / n if n else 0.0, "sum": sum(xs), "t": tstat(xs), "up": sum(x > 0 for x in xs), "worst": min(xs) if xs else 0.0}


def rows_of(U, rule, basef=r_base):
    """U(날의 표) → [(d, base, cand, inv_base, inv_cand, base2, cand2, e, r0)]. base2 · cand2는 비용 두 배."""
    rows = []
    for u in U:
        b, ib = basef(u, 1)
        c, ic = rule(u, 1)
        b2, _ = basef(u, 2)
        c2, _ = rule(u, 2)
        rows.append((u["d"], b, c, ib, ic, b2, c2, u["e"], base_unit(u, 1) if u["go"] else 0.0))
    return rows


def summarize(rows, years=("2024", "2025")):
    n = len(rows)
    b = [r[1] for r in rows]
    c = [r[2] for r in rows]
    d = [y - x for x, y in zip(b, c)]
    d2 = [r[6] - r[5] for r in rows]
    add = sum(r[4] - r[3] for r in rows)
    esum = sum(r[7] for r in rows if r[7] > 1e-9)
    if add > 1e-9 and esum > 1e-9:                      # 같은 돈 기준선(할 수 있는 것): 깎인 날마다 e의 q를 9시 1분에
        q = add / esum
        s = [r[1] + q * r[7] * r[8] for r in rows]
    else:                                               # 넣은 돈이 같거나 줄면 비례로
        ib, ic = sum(r[3] for r in rows), sum(r[4] for r in rows)
        q = ic / ib if ib > 0 else 1.0
        s = [q * x for x in b]
    ds = [y - x for x, y in zip(s, c)]
    top = sorted(d, reverse=True)[:10]
    out = {"n": n, "base": sum(b), "cand": sum(c), "diff": sum(d), "t": tstat(d), "changed": sum(abs(x) > 1e-9 for x in d),
           "same": sum(s), "d_same": sum(ds), "t_same": tstat(ds), "q": q, "diff_cost2": sum(d2), "diff_ex10": sum(d) - sum(top),
           "worst_base": min(b), "worst": min(c), "mdd_base": mdd(b), "mdd": mdd(c), "inv_base": sum(r[3] for r in rows) / n, "inv": sum(r[4] for r in rows) / n}
    for y in years:
        out["y" + y] = sum(x for r, x in zip(rows, d) if r[0][:4] == y)
    return out


def write_csv(name, rows):
    import csv
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in rows:
            w.writerow([r[0], "%.5f" % r[1], "%.5f" % r[2]])
