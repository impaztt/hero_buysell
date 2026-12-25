"""팀 9 둘째 바퀴 · sizeflow 공통(2026-12-25). 주문 없음. 자료는 읽기만 한다(키움을 부르지 않는다).

날마다의 표를 원자료에서 만든다: 판정(오를 가능성 pup2 · 간격 gz · 그해 기준 a · g) · 9시 1분쯤 산 값 · 넣는 비율(출렁임 맞춤) · 종가 단일가까지의 손익 ·
전날 외국인 수급 z · 밤 B. 식은 시험대(sim/day_eval.py) · sim/day_strats/base_cal2.py · sim/day_strats/t9_day_flowsize.py와 같다.

잠금: T9_ROLE=verify가 아니면 일봉 20250630 · 산 날의 1시간봉 20251231 · 1분봉만 되는 것 20260630 뒤의 줄은 읽지 않는다(cap()).

  Etf(code, upto)        일봉(long/ 없으면 etf/). v5(직전 5일 하루 폭) · vw(d) · px(d) · ret(d) · night(d)
  Judge(upto).at(d)      {go, leg(P · G · PG), pup2, gz, a, g}
  Flow(upto).fz(d)       전날까지의 값만: (코스닥 현물 외국인 z + 선물 외국인 z) ÷ 2
  Night(upto).nb(d)      밤 B인가(그날 장 끝): 코스닥 지수 등락 ÷ 직전 5일 하루 폭 < −0.8 이고 앞날 VIX ≥ 20
"""
import bisect
import csv
import json
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import uscal  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r2_sizeflow")
LOCKS = {"day": "20250630", "hour": "20251231", "min": "20260630"}
FEE, SLIP_K = 0.015, 0.027
OLD = {"a": 0.58, "g": 99.0}          # 그해 기준이 없는 해(2021년 앞)


def cap(b, kind="day"):
    """탐색자는 잠근 날 뒤를 읽지 않는다. 검증자(T9_ROLE=verify)는 그대로."""
    return b if os.environ.get("T9_ROLE") == "verify" else min(b, LOCKS[kind])


def tick(p):
    return 5 if p >= 2000 else 1


def half(p):
    return 0.5 * tick(p) / p * 100


def _csv(*p):
    with open(os.path.join(DATA, *p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Etf:
    def __init__(self, code, upto):
        self.code = code
        src = ("long", code + ".csv") if os.path.exists(os.path.join(DATA, "long", code + ".csv")) else ("etf", code + ".csv")
        self.B = {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in _csv(*src) if r["date"] <= upto and float(r["o"] or 0) > 0 and float(r["c"] or 0) > 0}
        self.d = sorted(self.B)
        self.pos = {d: i for i, d in enumerate(self.d)}
        rng, self.v5 = [], {}
        for d in self.d:
            if len(rng) >= 3:
                self.v5[d] = st.mean(rng[-5:])
            o, h, l, c = self.B[d]
            rng.append((h - l) / o * 100)
        self._ref = {}

    def ref(self, y):
        """앞 2년(달력 해) 하루 폭의 가운데 값. 60일 미만이면 None(→ 넣는 비율 1)."""
        if y not in self._ref:
            v = [self.v5[q] for q in self.d if q in self.v5 and str(int(y) - 2) <= q[:4] < y]
            self._ref[y] = st.median(v) if len(v) >= 60 else None
        return self._ref[y]

    def raw(self, d):
        """평소 폭 ÷ 직전 5일 폭(1로 자르기 전)."""
        r, v = self.ref(d[:4]), self.v5.get(d)
        return None if not r or not v else r / v

    def vw(self, d, k=1.0):
        x = self.raw(d)
        return 1.0 if x is None else min(1.0, k * x)

    def slip(self, d, k=SLIP_K):
        o = self.B[d][0]
        return k * self.v5.get(d, 3.0) + half(o)

    def px(self, d, k=SLIP_K, x=1.0):
        return self.B[d][0] * (1 + x * self.slip(d, k) / 100)

    def ret(self, d, k=SLIP_K, x=1.0):
        """9시 1분쯤 사서 종가 단일가에 판 손익 %(넣은 돈 대비). x = 비용 배수."""
        return (self.B[d][3] * (1 - x * FEE / 100) / (self.px(d, k, x) * (1 + x * FEE / 100)) - 1) * 100

    def night(self, d, x=1.0):
        """그날 종가 무렵(종가 + 호가 반 칸 + 0.05%)에 사서 다음 날 시가 단일가에 판 손익 %. 다음 날이 없으면 None."""
        i = self.pos[d]
        if i + 1 >= len(self.d):
            return None
        c, no = self.B[d][3], self.B[self.d[i + 1]][0]
        return (no * (1 - x * FEE / 100) / (c * (1 + x * (half(c) + 0.05) / 100) * (1 + x * FEE / 100)) - 1) * 100


class Judge:
    def __init__(self, upto):
        P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
        self.P = {d: p for d, p in P.items() if d <= upto}
        self.plan = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]

    def q(self, y):
        v = self.plan.get(y)
        return {"a": v["a"], "g": v["g"]} if v else OLD

    def at(self, d, q=None):
        p = self.P.get(d)
        if not p or p.get("pup2") is None:
            return None
        q = q or self.q(d[:4])
        gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
        lp, lg = p["pup2"] >= q["a"], gz >= q["g"]
        return {"go": lp or lg, "leg": "PG" if lp and lg else "P" if lp else "G" if lg else "-", "pup2": p["pup2"], "gz": gz, "a": q["a"], "g": q["g"]}


class Flow:
    """투자자별 순매수(네이버, collect/data/newinfo/flow). 그날 값은 그날 장 뒤에 나온다 → 아침에는 전날까지만(bisect_left − 1)."""

    def __init__(self, upto):
        self.F = {}
        for name in ("KOSDAQ", "FUT"):
            X = {r["date"]: float(r["foreign"]) for r in _csv("newinfo", "flow", name + ".csv") if r["date"] <= upto and r["foreign"] not in ("", None)}
            self.F[name] = (X, sorted(X))

    def z(self, name, day, n=60):
        X, ks = self.F[name]
        j = bisect.bisect_left(ks, day) - 1
        if j < n:
            return None
        sd = st.pstdev([X[k] for k in ks[j - n + 1:j + 1]])
        return X[ks[j]] / sd if sd else None

    def fz(self, day):
        a, b = self.z("KOSDAQ", day), self.z("FUT", day)
        return None if a is None or b is None else (a + b) / 2

    def asof(self, day):
        """그날 아침에 쓴 값의 날짜(검증용)."""
        ks = self.F["KOSDAQ"][1]
        j = bisect.bisect_left(ks, day) - 1
        return ks[j] if j >= 0 else None


class Night:
    def __init__(self, upto):
        self.K = {r["date"]: tuple(float(r[k]) for k in "ohlc") for r in _csv("long", "KOSDAQ.csv") if r["date"] <= upto and float(r["o"] or 0) > 0}
        self.kd = sorted(self.K)
        spx = sorted(r["date"] for r in _csv("long", "SPX.csv") if r["date"] <= upto and float(r["o"] or 0) > 0)
        VX = {r["date"]: float(r["c"]) for r in _csv("long", "VIX.csv") if r["date"] <= upto and r["c"]}
        self.VX = uscal.align(VX, spx)
        self.vk = sorted(self.VX)

    def vix(self, day, back=0):
        """day보다 앞선 마지막 미국 날의 VIX(그날 아침 · 그날 장 끝에 아는 값). back = 그보다 몇 거래일 앞."""
        j = bisect.bisect_left(self.vk, day) - 1 - back
        return self.VX[self.vk[j]] if j >= 0 else None

    def kz(self, day):
        j = bisect.bisect_left(self.kd, day)
        if j < 6 or j >= len(self.kd) or self.kd[j] != day:
            return None
        K = self.K
        w = st.mean((K[z][1] - K[z][2]) / K[z][0] * 100 for z in self.kd[j - 5:j])
        return (K[day][3] / K[self.kd[j - 1]][3] - 1) * 100 / w if w else None

    def nb(self, day):
        z, v = self.kz(day), self.vix(day)
        return z is not None and v is not None and z < -0.8 and v >= 20


# ---------------------------------------------------------------- 셈
def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m / math.sqrt(v / n) if v > 0 else 0.0


def tdiff(a, b):
    """두 무리 평균의 차(a − b)와 웰치 t."""
    if len(a) < 2 or len(b) < 2:
        return 0.0, 0.0
    ma, mb = st.mean(a), st.mean(b)
    se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
    return ma - mb, (ma - mb) / se if se > 0 else 0.0


def mdd(xs):
    cum = peak = dd = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    return dd


def sd(xs):
    return st.pstdev(xs) if len(xs) > 1 else 0.0


def stat(xs):
    return {"n": len(xs), "sum": sum(xs), "mdd": mdd(xs), "worst": min(xs) if xs else 0.0, "sd": sd(xs), "t": tstat(xs)}


def versus(base, cand):
    """같은 날끼리: 합 · 차이의 t · 같은 표준편차 / 같은 줄어든 폭으로 base를 한결같이 맞춘 선과의 차이."""
    b, c = stat(base), stat(cand)
    df = [y - x for x, y in zip(base, cand)]
    ks = c["sd"] / b["sd"] if b["sd"] > 0 else 1.0
    km = c["mdd"] / b["mdd"] if b["mdd"] < 0 else 1.0
    return {"base": b, "cand": c, "diff": sum(df), "t": tstat(df), "changed": sum(abs(x) > 1e-12 for x in df),
            "k_sd": ks, "same_sd": c["sum"] - ks * b["sum"], "t_same_sd": tstat([y - ks * x for x, y in zip(base, cand)]),
            "k_mdd": km, "same_mdd": c["sum"] - km * b["sum"]}


def vline(name, v):
    b, c = v["base"], v["cand"]
    return "  %-34s 합 %+7.2f(기준 %+7.2f) 차이 %+6.2f(t %+.1f, 바뀐 날 %d) | 폭 %6.2f(%6.2f) 가장 나쁜 날 %+.2f(%+.2f) 표준편차 %.3f(%.3f) | 같은 표준편차 선(× %.2f)과 %+6.2f(t %+.1f) · 같은 폭 선(× %.2f)과 %+6.2f" % (
        name, c["sum"], b["sum"], v["diff"], v["t"], v["changed"], c["mdd"], b["mdd"], c["worst"], b["worst"], c["sd"], b["sd"], v["k_sd"], v["same_sd"], v["t_same_sd"], v["k_mdd"], v["same_mdd"])


def write_csv(name, rows, out=OUT):
    """rows: [(d, base, cand)] 계좌 대비 %."""
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, name if name.endswith(".csv") else name + ".csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])
    return p


def table(code="233740", frac=1.0, a="20190101", b="99999999", kind="day"):
    """모든 날의 표(판정이 있는 날만). 산 날은 go. w = frac × vw. ret = 넣은 돈 대비 %, base = 계좌 대비 %."""
    b = cap(b, kind)
    E, J, F, N = Etf(code, b), Judge(b), Flow(b), Night(b)
    out = []
    for d in E.d:
        if d < a or d not in E.v5:
            continue
        j = J.at(d)
        if j is None:
            continue
        w = frac * E.vw(d)
        r = E.ret(d)
        t = dict(j, d=d, y=d[:4], o=E.B[d][0], c=E.B[d][3], v5=E.v5[d], vw=E.vw(d), raw=E.raw(d), w=w, px=E.px(d), ret=r, base=w * r if j["go"] else 0.0,
                 fz=F.fz(d), fs=F.z("KOSDAQ", d), ff=F.z("FUT", d), nb=N.nb(d), night=E.night(d), vix=N.vix(d), vix5=N.vix(d, 5))
        out.append(t)
    return out, (E, J, F, N)


def rand_ctl(base, n_pick, mult, cand_sum, trials=2000, seed=7):
    """산 날 가운데 n_pick일을 아무렇게나 골라 × mult 했을 때의 합이 cand_sum 이상인 비율."""
    rnd = random.Random(seed)
    idx = list(range(len(base)))
    tot, hit = sum(base), 0
    for _ in range(trials):
        s = rnd.sample(idx, n_pick)
        if tot - (1 - mult) * sum(base[i] for i in s) >= cand_sum - 1e-12:
            hit += 1
    return hit / trials
