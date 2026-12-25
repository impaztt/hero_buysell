"""팀 9 · exit 공통(2026-12-25). 주문 없음. 시험대 · 판정 파일은 읽기만 한다.

산 날의 표를 시험대(sim/day_eval.py)와 같은 값 · 같은 비용으로 만든다. 시험대를 잠근 날 뒤로 돌리지 않으려고 판정 · 산 값 · 넣는 돈을
여기서 따로 계산한다(잠근 날 앞에서는 exit_study.buy_days와 끝자리까지 같아야 한다: `python3 -m sim.t9.exit_lib`이 맞대 본다).

  days(code, frac, a, b)   날마다 {d, i, o, h, l, c, v5, vw, w, go, leg(P · G · PG), px(9시 1분에 산 값), pup2, a, g, gz, nb(밤 B인가)}
  잠금: LOCK_DAY 20250630(일봉) · LOCK_HOUR 20251231(1시간봉으로 산 날 안을 볼 때) · LOCK_MIN 20260630(1분봉만 되는 것)
"""
import bisect
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402

DATA = DE.DATA
OUT = os.path.join(DATA, "team9", "exit")
LOCK_DAY, LOCK_HOUR, LOCK_MIN = "20250630", "20251231", "20260630"
FEE = DE.FEE / 100.0
OLD = {"a": 0.58, "g": 99.0}          # 그해 기준이 없는 해(2021년 앞): 2021년의 값과 같다

_C = {}


def D():
    if "D" not in _C:
        _C["D"] = DE.load_data()
    return _C["D"]


def plan(y):
    return D().plan.get(y) or OLD


def slip(o, v5):
    """9시 1분쯤 사고파는 값의 불리함 %(시험대와 같다)."""
    return DE.SLIP_K * v5 + DE.half_tick(o)


def _vix():
    if "vix" not in _C:
        with open(os.path.join(DATA, "long", "VIX.csv"), encoding="utf-8") as f:
            S = {r["date"]: float(r["c"]) for r in csv.DictReader(f)}
        ks = sorted(S)
        _C["vix"] = (ks, [S[k] for k in ks])
    return _C["vix"]


def vix_before(day):
    ks, vs = _vix()
    j = bisect.bisect_left(ks, day) - 1
    return vs[j] if j >= 0 else None


def _spx():
    if "spx" not in _C:
        with open(os.path.join(DATA, "long", "SPX.csv"), encoding="utf-8") as f:
            R = [(r["date"], float(r["c"])) for r in csv.DictReader(f) if r["date"] >= "20100101"]
        _C["spx"] = ([d for d, _ in R], [c for _, c in R])
    return _C["spx"]


def spx_chg_before(day):
    """한국 날 day의 아침에 아는 가장 늦은 S&P500 하루 등락 %(day보다 앞선 미국 날)."""
    ks, cs = _spx()
    j = bisect.bisect_left(ks, day) - 1
    return (cs[j] / cs[j - 1] - 1) * 100 if j >= 1 else None


def night_b(day):
    """밤 B(e4_common과 같은 판정): 코스닥 지수 오늘 등락 ÷ 직전 5일 하루 폭 < −0.8 이고 앞날 VIX ≥ 20. 장 끝에만 안다."""
    key = ("nb", day)
    if key in _C:
        return _C[key]
    d = D()
    K = d.idx.get("KOSDAQ", {})
    i = d.pos.get(day)
    out = False
    if i is not None and i >= 6 and day in K and d.days[i - 1] in K:
        rng = []
        for j in range(1, 6):
            b = K.get(d.days[i - j])
            if b and b[0]:
                rng.append((b[1] - b[2]) / b[0] * 100)
        if len(rng) >= 3:
            z = (K[day][3] / K[d.days[i - 1]][3] - 1) * 100 / (sum(rng) / len(rng))
            vx = vix_before(day)
            out = z < -0.8 and vx is not None and vx >= 20.0
    _C[key] = out
    return out


def days(code="233740", frac=1.0, a="20210101", b=LOCK_DAY):
    """달력의 모든 날(자료가 있는 날)의 표. 산 날은 go=True."""
    d = D()
    out = []
    for i, day in enumerate(d.days):
        if not a <= day <= b:
            continue
        o = d.o[code][i]
        if o != o:
            continue
        h, l, c = d.h[code][i], d.l[code][i], d.c[code][i]
        v5 = d.vol5[code][i]
        v5x = v5 if v5 == v5 else 3.0
        P = d.pup.get(day) or {}
        pl = plan(day[:4])
        go, leg, gz = False, None, None
        if P.get("pup2") is not None:
            gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
            lp, lg = P["pup2"] >= pl["a"], gz >= pl["g"]
            go = lp or lg
            leg = "PG" if lp and lg else "P" if lp else "G" if lg else None
        ref = d.vw_ref(code, day[:4])
        vw = 1.0 if not ref or v5 != v5 or not v5 else min(1.0, ref / v5)
        am = d.amt[code][i]
        if am != am or am < DE.MIN_AMT:
            go = False
        out.append({"d": day, "i": i, "o": o, "h": h, "l": l, "c": c, "v5": v5x, "vw": vw, "w": frac * vw, "go": go, "leg": leg,
                    "px": o * (1 + slip(o, v5x) / 100), "pup2": P.get("pup2"), "gap": P.get("gap"), "gz": gz, "a": pl["a"], "g": pl["g"],
                    "tk": DE.tick(o), "nb": night_b(day), "wd": __import__("datetime").date(int(day[:4]), int(day[4:6]), int(day[6:])).weekday()})
    return out


def day_ret(u):
    """9시 1분에 사서 종가 단일가에 판 손익 %(넣은 돈 대비, 수수료 양쪽)."""
    return u["c"] * (1 - FEE) / (u["px"] * (1 + FEE)) * 100 - 100


def tstat(xs):
    n = len(xs)
    if n < 2:
        return {"n": n, "mean": sum(xs) / n if n else 0.0, "t": 0.0, "sum": sum(xs), "up": sum(x > 0 for x in xs), "worst": min(xs) if xs else 0.0}
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return {"n": n, "mean": m, "t": m / math.sqrt(v / n) if v > 0 else 0.0, "sum": sum(xs), "up": sum(x > 0 for x in xs), "worst": min(xs)}


def fmt(s, unit="%"):
    return "n %3d · 평균 %+.3f%s · t %+.2f · 합 %+.2f · 오른 것 %d · 가장 나쁜 것 %+.2f" % (s["n"], s["mean"], unit, s["t"], s["sum"], s["up"], s["worst"])


def by_year(rows, key=lambda r: r[0][:4], val=lambda r: r[1]):
    out = {}
    for r in rows:
        out.setdefault(key(r), []).append(val(r))
    return {y: tstat(v) for y, v in sorted(out.items())}


def compound(rs):
    E = 1.0
    for r in rs:
        E *= 1 + r / 100
    return (E - 1) * 100


def mdd(rs):
    return DE.mdd(rs)


def write_csv(name, rows):
    """rows: [(d, base, cand)] → collect/data/team9/exit/<name>.csv"""
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])


def check():
    """잠근 날 앞에서 exit_study.buy_days(시험대로 낸 산 날)와 같은가."""
    from sim import exit_study as X
    ok = True
    for code, frac, acct in (("233740", 1.0, "gen"), ("229200", 0.7, "pen")):
        G = X.buy_days(code, frac, acct, b=LOCK_DAY)
        mine = {u["d"]: u for u in days(code, frac) if u["go"]}
        a, b = {g["d"] for g in G}, set(mine)
        bad = 0
        for g in G:
            u = mine.get(g["d"])
            if u is None or abs(u["px"] - g["px"]) > 1e-9 or abs(u["w"] - g["w"]) > 1e-9 or abs(day_ret(u) - g["base"]) > 1e-9:
                bad += 1
        print("%s  시험대 산 날 %d · 여기 %d · 한쪽에만 %d · 값이 다른 날 %d (%s ~ %s)" % (code, len(a), len(b), len(a ^ b), bad, min(a), max(a)))
        ok = ok and not (a ^ b) and not bad
    return ok


if __name__ == "__main__":
    if os.environ.get("DAY_EVAL_LOCK") != LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % LOCK_DAY)
    sys.exit(0 if check() else 1)
