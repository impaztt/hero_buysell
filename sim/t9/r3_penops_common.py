"""팀 9 셋째 바퀴 · penops 검증자의 공통 계산. 주문 없음 · 키움을 부르지 않음 · 읽기만.

규칙 글(collect/data/team9/r3/penops_brief.md)만 보고 원자료에서 따로 짰다.
얼린 스크립트(sim/t9/r2_pensionops_*.py)와 그 갈래의 lib(r2_pensionops_lib.py)은 import하지 않는다. 시험대 함수도 쓰지 않는다.

  일봉       collect/data/etf/<종목>.csv           (분배금으로 고친 값)
  1분봉      collect/data/kiwoom_min_<종목>.csv    (실제 값, tm = 봉이 시작한 때)
  1시간봉    collect/data/newinfo/hour/<종목>.csv  (실제 값, time = 봉이 시작한 때. 1500 줄은 종가 한 줄)
  지수 1분봉 collect/data/kiwoom_idxmin_101.csv    (코스닥 × 100)
  지수 일봉  collect/data/long/KOSDAQ.csv · VIX.csv
  판단       collect/data/pup_233740.json · rethink.json(해마다 a · g)

지금 규칙: pup2 ≥ a 또는 간격 ÷ vol5 ≥ g 이면 9시 1분쯤 사서 종가 단일가에 판다.
  산 값 = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%), 수수료 한쪽 0.015%, vw = min(1, 앞 2년 vol5 가운데 값 ÷ 오늘 vol5).
밤 B: 코스닥 지수 (종가 ÷ 전날 종가 − 1) × 100 < −0.8 × 직전 5일 (고 − 저) ÷ 시 % 평균, 앞날 VIX 종가 ≥ 20
  → 종가 × (1 + (반 칸 + 0.05)%)에 사서 다음 날 시가 단일가에 판다.
"""
import bisect
import csv
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r3")
FEE, SLIP_K, CLOSE_EXTRA, MIN_AMT = 0.015, 0.027, 0.05, 10.0
CODE = "229200"


def tick(p):
    return 5 if p >= 2000 else 1


def half(p):
    return 0.5 * tick(p) / p * 100


def ret(px, sell, x=1.0):
    """px에 사서 sell에 판 손익 %(수수료 양쪽, x = 수수료 배수)."""
    return (sell * (1 - x * FEE / 100) / (px * (1 + x * FEE / 100)) - 1) * 100


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    sd = st.stdev(xs)
    return mean(xs) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def mdd_add(xs):
    """날마다 %를 더한 선에서 가장 크게 줄었던 폭(공통 채점기와 같은 자)."""
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def comp(xs):
    """날마다 %를 복리로 곱한 합 %와 가장 크게 줄었던 폭 %."""
    e = pk = 1.0
    m = 0.0
    for x in xs:
        e *= 1 + x / 100
        pk = max(pk, e)
        m = min(m, e / pk - 1)
    return (e - 1) * 100, m * 100


# ---------------------------------------------------------------- 일봉
def read_daily(code, sub="etf"):
    R = []
    p = os.path.join(DATA, sub, code + ".csv")
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            o, c = float(r["o"] or 0), float(r["c"] or 0)
            if o > 0 and c > 0:
                R.append((r["date"], o, float(r["h"]), float(r["l"]), c, float(r["v"] or 0)))
    R.sort()
    return R


class Daily:
    """한 종목의 일봉과 거기서 나오는 값(vol5 · 앞 2년 가운데 값 · vw · 거래대금)."""

    def __init__(self, code=CODE):
        self.code = code
        R = read_daily(code)
        self.days = [r[0] for r in R]
        self.B = {r[0]: r[1:] for r in R}                     # 날 → (o, h, l, c, v)
        self.nxt = dict(zip(self.days, self.days[1:]))
        self.v5, self.amt = {}, {}
        rng, val = [], []
        for (d, o, h, l, c, v) in R:
            if len(rng) >= 3:
                self.v5[d] = mean(rng[-5:])
            if len(val) >= 5:
                self.amt[d] = mean(val[-20:])
            rng.append((h - l) / o * 100)
            val.append(c * v / 1e8)
        self._ref = {}

    def ref(self, year):
        if year not in self._ref:
            lo = str(int(year) - 2)
            vals = [self.v5[d] for d in self.days if d in self.v5 and lo <= d[:4] < year]
            self._ref[year] = st.median(vals) if len(vals) >= 60 else None
        return self._ref[year]

    def vw(self, d):
        r, v = self.ref(d[:4]), self.v5.get(d)
        return 1.0 if not r or not v else min(1.0, r / v)


_C = {}


def _json(name):
    if name not in _C:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            _C[name] = json.load(f)
    return _C[name]


def go(d):
    """지금 규칙의 판정: True 산다 · False 쉰다 · None 판단 값 없음."""
    P = _json("pup_233740.json").get(d)
    if not P or P.get("pup2") is None:
        return None
    plan = _json("rethink.json")["params"]["B"]
    q = plan.get(d[:4])
    if q is None:
        return None
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    return P["pup2"] >= q["a"] or gz >= q["g"]


def buy_days(E, a, b, frac=0.7):
    """지금 규칙이 산 날: [{d, o, h, l, c, v5, px, vw, w(계좌 대비 넣는 비율), base(넣은 돈 대비 %)}]"""
    out = []
    for d in E.days:
        if not a <= d <= b or not go(d):
            continue
        am = E.amt.get(d)
        if am is None or am < MIN_AMT:
            continue
        o, h, l, c, _ = E.B[d]
        v5 = E.v5.get(d) or 3.0
        px = o * (1 + (SLIP_K * v5 + half(o)) / 100)
        vw = E.vw(d)
        out.append({"d": d, "o": o, "h": h, "l": l, "c": c, "v5": v5, "px": px, "vw": vw, "w": frac * vw, "base": ret(px, c)})
    return out


# ---------------------------------------------------------------- 장중 봉(실제 값)
def min_bars(code, a="0", b="9", path=None):
    """{날: [(시작 시각 HHMM, 시, 고, 저, 종, 량)]} — 실제 값."""
    p = path or os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    R = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if a <= d <= b:
                R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return {d: sorted(B) for d, B in R.items()}


def idx_min(a="0", b="9"):
    """코스닥 지수 1분봉 {날: [(시작 시각, 종가(지수 단위))]}. 파일의 값은 지수 × 100이다."""
    R = {}
    with open(os.path.join(DATA, "kiwoom_idxmin_101.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if a <= d <= b:
                R.setdefault(d, []).append((r["tm"][8:12], float(r["c"]) / 100.0))
    return {d: sorted(B) for d, B in R.items()}


def hour_bars(code, a="0", b="9"):
    """{날: {시작 시각 '0900' ~ '1400': (시, 고, 저, 종)}} — 실제 값. 1500 줄(종가 한 줄)은 뺀다."""
    R = {}
    with open(os.path.join(DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if a <= r["date"] <= b and r["time"] < "1500":
                R.setdefault(r["date"], {})[r["time"]] = (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
    return R


def hhmm_add(t, m):
    return "%02d%02d" % divmod(int(t[:2]) * 60 + int(t[2:]) + m, 60)


def bar_ending(bars, T, back=0):
    """T(HHMM)에 끝난 1분봉(= T − 1분에 시작한 봉). 없으면 back분 안의 가장 가까운 앞선 봉. → (봉, 몇 분 앞의 것인가) 또는 (None, None)"""
    want = hhmm_add(T, -1)
    lo = hhmm_add(want, -back)
    best = None
    for b in bars:
        if lo <= b[0] <= want:
            best = b
    if best is None:
        return None, None
    gap = (int(want[:2]) * 60 + int(want[2:])) - (int(best[0][:2]) * 60 + int(best[0][2:]))
    return best, gap


# ---------------------------------------------------------------- 지수 일봉 · VIX
def read_long(name):
    with open(os.path.join(DATA, "long", name + ".csv"), encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}


class Night:
    """밤 B의 재료: 그날 아침에 아는 값(전날 지수 종가 · 직전 5일 폭 · 앞날 VIX)과 종가 판정."""

    def __init__(self):
        self.K, self.V = read_long("KOSDAQ"), read_long("VIX")
        self.kd, self.vd = sorted(self.K), sorted(self.V)

    def morning(self, d):
        """→ (전날 종가, 직전 5일 폭 % 평균, 앞날 VIX 종가) 또는 None"""
        j = bisect.bisect_left(self.kd, d)
        if j < 6 or j >= len(self.kd) or self.kd[j] != d:
            return None
        w = mean([(self.K[z][1] - self.K[z][2]) / self.K[z][0] * 100 for z in self.kd[j - 5:j]])
        i = bisect.bisect_left(self.vd, d) - 1
        if i < 0:
            return None
        return self.K[self.kd[j - 1]][3], w, self.V[self.vd[i]][3]

    def z_of(self, d, level):
        m = self.morning(d)
        if not m or not m[1]:
            return None
        return (level / m[0] - 1) * 100 / m[1]

    def z_close(self, d):
        return self.z_of(d, self.K[d][3]) if d in self.K else None


def night_ret(E, d, buy=None, x=1.0):
    """d의 종가 단일가(또는 buy 값)에 사서 다음 날 시가 단일가에 판 손익 %(넣은 돈 대비). 다음 날이 없으면 None."""
    n = E.nxt.get(d)
    if not n:
        return None
    c = E.B[d][3]
    px = buy if buy is not None else c * (1 + x * (half(c) + CLOSE_EXTRA) / 100)
    return ret(px, E.B[n][0], x)


def read_dbc(path):
    """d,base,cand 파일 → {날: (base, cand)}"""
    R = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R[r["d"][:8]] = (float(r["base"]), float(r["cand"]))
    return R


def write_dbc(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in rows:
            w.writerow([r[0], "%.5f" % r[1], "%.5f" % r[2]])
    return path


def compare(mine, theirs, tol=0.05, show=8):
    """내 값(rows [(d, base, cand)])과 얼린 쪽 {날: (base, cand)}을 날마다 맞댄다. → 글 한 덩이와 가장 큰 차이"""
    M = {r[0]: (r[1], r[2]) for r in mine}
    both = sorted(set(M) & set(theirs))
    only_m, only_t = sorted(set(M) - set(theirs)), sorted(set(theirs) - set(M))
    dif = sorted(((max(abs(M[d][0] - theirs[d][0]), abs(M[d][1] - theirs[d][1])), d) for d in both), reverse=True)
    worst = dif[0][0] if dif else 0.0
    over = [(x, d) for x, d in dif if x > tol]
    L = ["  같이 있는 날 %d · 내 쪽에만 %d%s · 얼린 쪽에만 %d%s" % (len(both), len(only_m), (" " + ",".join(only_m[:6])) if only_m else "",
                                                       len(only_t), (" " + ",".join(only_t[:6])) if only_t else ""),
         "  가장 큰 차이 %.4f%%p(%s) · %.2f%%p 넘는 날 %d" % (worst, dif[0][1] if dif else "-", tol, len(over)),
         "  합: 내 쪽 기준 %+.3f 후보 %+.3f / 얼린 쪽 기준 %+.3f 후보 %+.3f" % (sum(M[d][0] for d in both), sum(M[d][1] for d in both),
                                                                 sum(theirs[d][0] for d in both), sum(theirs[d][1] for d in both))]
    for x, d in over[:show]:
        L.append("    %s 내 쪽 %+.4f / %+.4f · 얼린 쪽 %+.4f / %+.4f" % (d, M[d][0], M[d][1], theirs[d][0], theirs[d][1]))
    return "\n".join(L), worst, len(over), len(only_m), len(only_t)
