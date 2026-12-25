"""팀 9 둘째 바퀴 · legsexit 공통(2026-12-25). 주문 없음. 있던 파일은 읽기만 한다.

산 날 · 산 값 · 넣는 돈은 sim/t9/exit_lib.days(시험대와 같은 값), 장중 봉은 sim.exit_study의 hour_paths · min_paths를 align(그날 일봉 시가)으로
맞춘 뒤 일봉 저가 ~ 고가로 자른다. 손익은 넣은 돈 대비 %로 내고, 계좌 대비는 w를 곱한다.

  buy_days(code, frac, a, b)   산 날 [{…exit_lib의 값, base(종가 매도 %), fz(전날 외국인 수급 z), nxt_o(다음 날 시가)}]
  hours(code, G)               {날: [(끝나는 시각, 시, 고, 저, 종)]}   mins(code, G)  {날: (첫 봉, [봉])}
  val(path, T)                 T에 끝나는 봉의 종가(없으면 None)
  r_at · r_take · r_lock       파는 법 하나의 손익 %(넣은 돈 대비)
  fz(day)                      (코스닥 외국인 순매수 z + 선물 외국인 순매수 z) ÷ 2, 전날까지의 값만(sim/day_strats/t9_day_flowsize.py와 같은 식)
잠금(탐색자): 일봉 20250630 · 1시간봉 20251231 · 1분봉 20260630 · 사팔사팔 1분봉 20260930. 얼린 후보의 run(a, b)는 아무 기간이나 돌지만 탐색자는 이 날 뒤로 돌리지 않는다.
"""
import bisect
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402
from sim import exit_study as X  # noqa: E402
from sim.t9 import exit_lib as L  # noqa: E402

OUT = os.path.join(L.DATA, "team9", "r2_legsexit")
FEE = L.FEE
LOCK_DAY, LOCK_HOUR, LOCK_MIN, LOCK_SAPAL = "20250630", "20251231", "20260630", "20260930"
HOUR_FROM = "20231221"
FRAC = {"233740": 1.0, "229200": 0.7, "233160": 1.0, "122630": 1.0, "091160": 0.7}
KQ, KS = ("233740", "229200", "233160"), ("122630", "091160")
_C = {}


# ---------------------------------------------------------------- 전날 외국인 수급
def _flow(name):
    if name not in _C:
        out = {}
        with open(os.path.join(L.DATA, "newinfo", "flow", name + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["foreign"] not in ("", None):
                    out[r["date"]] = float(r["foreign"])
        _C[name] = (out, sorted(out))
    return _C[name]


def _z(name, day, n=60):
    Xd, ks = _flow(name)
    j = bisect.bisect_left(ks, day) - 1            # day보다 앞선 마지막 날(전날까지의 확정값)
    if j < n:
        return None
    w = [Xd[k] for k in ks[j - n + 1:j + 1]]
    sd = st.pstdev(w)
    return Xd[ks[j]] / sd if sd else None


def fz(day):
    a, b = _z("KOSDAQ", day), _z("FUT", day)
    return None if a is None or b is None else (a + b) / 2


# ---------------------------------------------------------------- 산 날
def all_days(code, frac, a, b):
    """달력의 모든 날(exit_lib.days) + 다음 날 시가(nxt_o) · 그날 fz."""
    d = L.D()
    U = L.days(code, frac, a, b)
    for u in U:
        j = u["i"] + 1
        u["nxt_o"], u["nxt_d"] = None, None
        while j < len(d.days):
            o = d.o[code][j]
            if o == o and o > 0:
                if d.days[j] <= b:                    # 기간 밖(잠근 날 뒤)의 시가는 쓰지 않는다: 마지막 날의 밤은 세지 않는다
                    u["nxt_o"], u["nxt_d"] = o, d.days[j]
                break
            j += 1
        u["fz"] = fz(u["d"])
        u["base"] = L.day_ret(u)
    return U


def buy_days(code, frac, a, b):
    return [u for u in all_days(code, frac, a, b) if u["go"]]


def old_days(code, a="20190101", b="20201231"):
    """옛 기간(2021년 앞: a 0.58 · 간격 안 씀)의 모든 날. collect/data/long/<종목>.csv로(exit_carry.old_nights와 같은 식). 넣는 돈은 1로 둔다."""
    with open(os.path.join(L.DATA, "long", code + ".csv"), encoding="utf-8") as f:
        Rw = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f) if float(r["o"]) > 0]
    P = L.D().pup
    out = []
    for j in range(6, len(Rw)):
        d, o, h, l, c = Rw[j]
        if not a <= d <= b:
            continue
        p = P.get(d) or {}
        v5 = sum((x[2] - x[3]) / x[1] * 100 for x in Rw[j - 5:j]) / 5
        px = o * (1 + L.slip(o, v5) / 100)
        nx = Rw[j + 1] if j + 1 < len(Rw) and Rw[j + 1][0] <= b else None
        u = {"d": d, "o": o, "h": h, "l": l, "c": c, "px": px, "v5": v5, "w": 1.0, "vw": 1.0, "tk": DE.tick(o), "leg": "P",
             "go": p.get("pup2") is not None and p["pup2"] >= L.OLD["a"], "nb": L.night_b(d) if d >= "20191101" else None,
             "nxt_o": nx[1] if nx else None, "nxt_d": nx[0] if nx else None, "fz": fz(d)}
        u["base"] = L.day_ret(u)
        out.append(u)
    return out


def hours(code, G):
    HP = X.hour_paths(code)
    want = {g["d"] for g in G}
    HP = X.align({d: p for d, p in HP.items() if d in want}, G)
    return {g["d"]: X.clip(HP[g["d"]], g["l"], g["h"]) for g in G if HP.get(g["d"])}


def mins(code, G):
    MP = X.min_paths(code)
    want = {g["d"] for g in G}
    MP = X.align({d: p for d, p in MP.items() if d in want}, G)
    out = {}
    for g in G:
        v = MP.get(g["d"])
        if v:
            out[g["d"]] = (v[0], X.clip(v[1], g["l"], g["h"]))
    return out


def val(path, T):
    return next((b[4] for b in path if b[0] == T), None)


# ---------------------------------------------------------------- 파는 법(넣은 돈 대비 %)
def r_at(g, path, T, f=1.0):
    """T시의 값 − 한 칸에 f만큼, 나머지는 종가. T의 봉이 없으면 종가 그대로."""
    c = val(path, T)
    if c is None:
        return g["base"]
    return f * X.ret(g["px"], c - g["tk"]) + (1 - f) * g["base"]


def r_rule(g, path, rule, f=1.0):
    """sim.exit_study.sim_exit의 규칙 하나(익절 take · 본전 잠그기 lock 등)를 f만큼, 나머지는 종가."""
    sell, why, t = X.sim_exit(rule, g["px"], g["v5"], g["tk"], path, g["c"])
    return f * X.ret(g["px"], sell) + (1 - f) * g["base"], why


def r_take_daily(g, k, f=1.0):
    """일봉 근사: 고가 ≥ 목표 + 한 칸이면 목표 값에 f만큼 팔린 것으로 친다."""
    take = g["px"] * (1 + k * g["v5"] / 100)
    if g["h"] >= take + g["tk"]:
        return f * X.ret(g["px"], take) + (1 - f) * g["base"], True
    return g["base"], False


def night_new(c, nxt_o):
    """종가 단일가에 새로 사서 다음 날 시가 단일가에 판 손익 %(추천 구성의 식: 사는 쪽 반 칸 + 0.05%, 수수료 양쪽)."""
    return (nxt_o * (1 - FEE) / (c * (1 + (DE.half_tick(c) + 0.05) / 100) * (1 + FEE)) - 1) * 100


def night_keep(c, nxt_o):
    """이미 들고 있는 것을 종가에 안 팔고 다음 날 시가 단일가에 판다: 종가 매도와의 차이 %(파는 수수료는 어느 쪽이든 한 번)."""
    return (nxt_o / c - 1) * 100


# ---------------------------------------------------------------- 비용 배수(얼린 후보의 '비용 두 배' 확인용)
def px_x(g, x=1.0):
    """9시 1분에 산 값, 늦게 사는 비용 · 호가 반 칸을 x배로."""
    return g["o"] * (1 + x * L.slip(g["o"], g["v5"]) / 100)


def ret_x(px, sell, x=1.0):
    """수수료를 x배로 한 손익 %."""
    return sell * (1 - x * FEE) / (px * (1 + x * FEE)) * 100 - 100


# ---------------------------------------------------------------- 셈
def tstat(xs):
    return L.tstat(list(xs))


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0
    va, vb = st.variance(a), st.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    return (st.mean(a) - st.mean(b)) / se if se > 0 else 0.0


def mdd(xs):
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def sd(xs):
    return st.stdev(xs) if len(xs) > 1 else 0.0


def by_year(rows):
    out = {}
    for d, v in rows:
        out.setdefault(d[:4], []).append(v)
    return {y: (len(v), sum(v)) for y, v in sorted(out.items())}


def write_csv(name, rows):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])
    return p


def cli(run, doc):
    """얼린 후보 스크립트의 공통 명령줄: --from · --to · --csv."""
    import argparse
    ap = argparse.ArgumentParser(description=doc)
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--csv")
    ap.add_argument("--costx", type=float, default=1.0, help="비용 배수(수수료 · 늦게 사는 비용 · 호가 모두)")
    z = ap.parse_args()
    rows = run(z.a, z.b, z.costx) if z.costx != 1.0 else run(z.a, z.b)
    if z.csv:
        os.makedirs(os.path.dirname(os.path.abspath(z.csv)), exist_ok=True)
        with open(z.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d, b, c in rows:
                w.writerow([d, "%.5f" % b, "%.5f" % c])
    df = [c - b for _, b, c in rows]
    s = tstat(df) if df else None
    print("%s ~ %s · %d일 · 기준 %+.2f%% → 후보 %+.2f%% · 차이 %+.2f%%p (t %+.2f, 바뀐 날 %d)" % (
        z.a, z.b, len(rows), sum(b for _, b, _ in rows), sum(c for _, _, c in rows), sum(df), s["t"] if s else 0.0, sum(abs(x) > 1e-9 for x in df)))
    return rows
