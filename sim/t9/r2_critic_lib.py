"""팀 9 둘째 바퀴 · critic(반박)의 공통 계산. 주문 없음 · 키움을 부르지 않음 · 읽기만.

첫 바퀴의 스크립트(sim/t9/<역할>_*.py)와 시험대(sim/day_eval.py · sim/exit_study.py)의 함수를 부르지 않고
원자료에서 산 날 · 산 값 · 넣는 돈 · 장중 값을 따로 낸다(시험대와 맞대는 일은 r2_critic_parity.py가 따로 한다).

  규칙(지금 기본): 오를 가능성 pup2 ≥ a 또는 간격 ÷ vol5 ≥ g 이면 9시 1분쯤 사서 종가 단일가. a · g는 rethink.json의 그해 값.
  산 값 px = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%), 수수료 한쪽 0.015%, 넣는 돈 = min(1, 앞 2년 vol5 가운데 값 ÷ 오늘 vol5).
  vol5 = 직전 5거래일 (고 − 저) ÷ 시가 %의 평균(그 종목의 일봉).

잠금: 파일을 읽을 때 날짜로 자른다(읽은 뒤에 거르는 것이 아니다).
  일봉으로 재는 것 LOCK_D 20250630 · 산 날의 1시간봉 LOCK_H 20251231 · 1분봉 LOCK_M 20260630.
"""
import csv
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r2_critic")
LOCK_D, LOCK_H, LOCK_M = "20250630", "20251231", "20260630"
FEE, SLIP_K, MIN_AMT = 0.015, 0.027, 10.0


def tick(p):
    return 5 if p >= 2000 else 1


def half(p):
    return 0.5 * tick(p) / p * 100


def ret(px, sell):
    """px에 사서 sell에 판 손익 %(수수료 양쪽)."""
    return (sell * (1 - FEE / 100) / (px * (1 + FEE / 100)) - 1) * 100


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    sd = st.stdev(xs)
    return mean(xs) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def ms(xs):
    """'n일 평균(t)' 한 토막."""
    return "%d일 %+.3f%%(t %+.1f)" % (len(xs), mean(xs), tstat(xs))


def read_daily(code, lock, sub="etf"):
    p = os.path.join(DATA, sub, code + ".csv")
    R = []
    if not os.path.exists(p):
        return R
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] > lock:
                continue
            o, c = float(r["o"] or 0), float(r["c"] or 0)
            if o > 0 and c > 0:
                R.append((r["date"], o, float(r["h"]), float(r["l"]), c, float(r["v"] or 0)))
    R.sort()
    return R


class Etf:
    def __init__(self, code, lock=LOCK_D):
        self.code, self.lock = code, lock
        R = read_daily(code, lock)
        self.d = [r[0] for r in R]
        self.B = {r[0]: r[1:] for r in R}
        self.pos = {d: i for i, d in enumerate(self.d)}
        rng, val = [], []
        self.v5, self.amt = {}, {}
        for (d, o, h, l, c, v) in R:
            if len(rng) >= 3:
                self.v5[d] = mean(rng[-5:])
            if len(val) >= 5:
                self.amt[d] = mean(val[-20:])
            rng.append((h - l) / o * 100)
            val.append(c * v / 1e8)
        self._ref = {}

    def ref(self, year):
        """앞 2년(year−2 · year−1)의 vol5 가운데 값. etf 일봉이 모자라면(300일 미만) long/<종목>.csv로."""
        if year not in self._ref:
            lo = str(int(year) - 2)
            vals = [self.v5[d] for d in self.d if d in self.v5 and lo <= d[:4] < year]
            if len(vals) < 300:
                R = read_daily(self.code, self.lock, "long")
                rng = [(h - l) / o * 100 for (_, o, h, l, _, _) in R]
                lv = [mean(rng[j - 5:j]) for j in range(5, len(R)) if lo <= R[j][0][:4] < year]
                if len(lv) > len(vals):
                    vals = lv
            self._ref[year] = st.median(vals) if len(vals) >= 60 else None
        return self._ref[year]

    def vw(self, d):
        r, v = self.ref(d[:4]), self.v5.get(d)
        return 1.0 if not r or not v else min(1.0, r / v)


_C = {}


def pup():
    if "pup" not in _C:
        _C["pup"] = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    return _C["pup"]


def plan():
    if "plan" not in _C:
        _C["plan"] = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    return _C["plan"]


def judge(d, old_ok=False):
    """→ (다리 'P' · 'G' · 'PG' · None(쉰다), gz, pup2, a, g) 또는 None(판단 값 없음). old_ok면 2021년 앞은 2021년 기준."""
    P = pup().get(d)
    if not P or P.get("pup2") is None:
        return None
    pl = plan().get(d[:4])
    if pl is None and old_ok and d[:4] < "2021":
        pl = plan()["2021"]
    if pl is None:
        return None
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    p, g = P["pup2"] >= pl["a"], gz >= pl["g"]
    return ("PG" if p and g else "P" if p else "G" if g else None), gz, P["pup2"], pl["a"], pl["g"]


def buy_days(E, frac=1.0, a="20210101", b=None, old_ok=False, need_amt=True):
    """지금 규칙이 산 날: [{d, o, h, l, c, v5, px, w, vw, base(넣은 돈 대비 %), tk, leg, gz, pup2}]"""
    b = b or E.lock
    out = []
    for d in E.d:
        if not (a <= d <= b):
            continue
        j = judge(d, old_ok)
        if not j or not j[0]:
            continue
        am = E.amt.get(d)
        if need_amt and (am is None or am < MIN_AMT):
            continue
        o, h, l, c, v = E.B[d]
        v5 = E.v5.get(d) or 3.0
        px = o * (1 + (SLIP_K * v5 + half(o)) / 100)
        vw = E.vw(d)
        out.append({"d": d, "o": o, "h": h, "l": l, "c": c, "v5": v5, "px": px, "w": frac * vw, "vw": vw, "base": ret(px, c), "tk": tick(o),
                    "leg": j[0], "gz": j[1], "pup2": j[2]})
    return out


def hour_bars(code, lock=LOCK_H):
    """{날: [(시작 시각 '0900' ~ '1400', 시, 고, 저, 종)]} — 실제 값(일봉에 맞추지 않은 값). 1500 뒤 줄은 뺀다."""
    p = os.path.join(DATA, "newinfo", "hour", code + ".csv")
    R = {}
    if not os.path.exists(p):
        return R
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] > lock or r["time"] >= "1500":
                continue
            R.setdefault(r["date"], []).append((r["time"], float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    return {d: sorted(B) for d, B in R.items()}


def min_bars(code, lock=LOCK_M, a="20251201"):
    """{날: [(시작 시각 HHMM, 시, 고, 저, 종, 량)]} — 실제 값. 봉의 시각은 시작 분이다(0900 봉 = 9:00:00 ~ 9:00:59)."""
    p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    R = {}
    if not os.path.exists(p):
        return R
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d > lock or d < a:
                continue
            R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return {d: sorted(B) for d, B in R.items()}


def scale(bars, k):
    return [(b[0], b[1] * k, b[2] * k, b[3] * k, b[4] * k) + tuple(b[5:]) for b in bars]


def write_csv(name, rows):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in rows:
            w.writerow([r[0], "%.6f" % r[1], "%.6f" % r[2]])
    return p
