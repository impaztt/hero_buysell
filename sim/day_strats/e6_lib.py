"""e6 장중 운용(1분봉) 계산기: 하는 날의 사는 때 · 더 사기 · 파는 때, 쉬는 날의 장중 들어가기, 판정이 늦는 비용.

잠근 기간: 2026-07-01부터는 읽지 않는다(LOCK). 찾기 2025-12-01 ~ 2026-03-31, 확인 2026-04-01 ~ 2026-06-30.

값 매기기(보수적)
  · 시장가로 사기: 그 1분봉 종가 + 호가 한 칸. 시장가로 팔기: 그 1분봉 종가 − 한 칸.
  · 장 끝: 15:30 종가 단일가(일봉 종가와 같다)에 그대로 판다(day_eval과 같다).
  · 지정가 사기(값 L): 건 뒤의 1분봉 저가가 L − 한 칸 이하일 때만 L에 체결(그 봉 시가가 이미 L 아래면 시가).
  · 9시 1분 모델 값(시험대와 같은 것): 시가 × (1 + (0.027 × 하루 폭 + 호가 반 칸)/100).
  · 수수료 각 0.015%. 계좌 손익 = Σ 넣은 비율 × 거래 수익률.
"""
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "day_team", "e6")
os.makedirs(OUT, exist_ok=True)

LOCK = "20260630"
FIND = ("20251201", "20260331")
CHECK = ("20260401", "20260630")
FEE = 0.015
SLIP_K = 0.027


def tick(p):
    return 5 if p >= 2000 else 1


def half_tick(p):
    return 0.5 * tick(p) / p * 100


_D = None


def daily():
    global _D
    if _D is None:
        from sim.day_eval import load_data
        _D = load_data()
    return _D


_M = {}


def mins(code):
    """{날: [(hhmm, o, h, l, c, v), …]} 09:00 ~ 15:30(15:35 시간외 봉은 뺌). LOCK 뒤는 읽지 않는다."""
    if code in _M:
        return _M[code]
    p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    out = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                tm = r["tm"]
                if tm[:8] > LOCK:
                    continue
                hm = int(tm[8:12])
                if hm > 1530:
                    continue
                out.setdefault(tm[:8], []).append((hm, float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    for d in out:
        out[d].sort()
    _M[code] = out
    return out


def idxmins(k):
    """지수 1분봉 '001' 코스피 · '101' 코스닥."""
    key = "idx" + k
    if key in _M:
        return _M[key]
    p = os.path.join(DATA, "kiwoom_idxmin_%s.csv" % k)
    out = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            tm = r["tm"]
            if tm[:8] > LOCK:
                continue
            hm = int(tm[8:12])
            if hm > 1530:
                continue
            out.setdefault(tm[:8], []).append((hm, float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    _M[key] = out
    return out


def days_all():
    return sorted(d for d in mins("233740") if FIND[0] <= d <= LOCK)


class Day:
    """하루의 자료와 판정. code의 1분봉, 일봉 하루 폭, 출렁임 비율, 판단 값."""

    def __init__(self, code, d, sig_code="233740"):
        D = daily()
        self.code, self.d = code, d
        self.bars = mins(code).get(d) or []
        i = D.pos[d]
        self.i = i
        self.o = D.o[code][i]
        self.c = D.c[code][i]
        self.h = D.h[code][i]
        self.l = D.l[code][i]
        self.pc = D.c[code][i - 1]
        v5 = D.vol5[code][i]
        self.vol5 = v5 if v5 == v5 else 3.0
        ref = D.vw_ref(code, d[:4])
        self.vw = 1.0 if not ref or not v5 == v5 else min(1.0, ref / v5)
        P = D.pup.get(d) or {}
        self.P = P
        self.pup2 = P.get("pup2")
        self.gz = (P["gap"] / P["vol5"]) if P.get("vol5") else 0.0
        plan = D.plan.get(d[:4]) or {}
        self.a, self.g = plan.get("a"), plan.get("g")
        self.go = bool(self.pup2 is not None and self.a is not None and (self.pup2 >= self.a or self.gz >= self.g))
        self.go_pup = bool(self.pup2 is not None and self.a is not None and self.pup2 >= self.a)
        self.go_gap = bool(self.a is not None and self.gz >= self.g)
        # 분배금 종목은 네이버 일봉이 고친 값이라 1분봉(실제 값)과 어긋난다 → 시가 · 종가는 1분봉의 것을 쓴다
        self.o_d, self.c_d = self.o, self.c
        if self.bars:
            self.o = self.bars[0][1]
            cb = [b for b in self.bars if b[0] == 1530]
            self.c = cb[0][4] if cb else (self.c if abs(self.c / self.bars[-1][4] - 1) < 0.003 else self.bars[-1][4] - tick(self.bars[-1][4]))
            self.bars = [b for b in self.bars if b[0] < 1530]      # 연속 매매 봉만(9:00 ~ 15:19)
        self.tk = tick(self.o) if self.o == self.o else 5
        # 이어 붙인 값들
        self.hm = [b[0] for b in self.bars]
        cv = pv = 0.0
        self.vwap = []
        for b in self.bars:
            tp = (b[2] + b[3] + b[4]) / 3
            pv += tp * b[5]
            cv += b[5]
            self.vwap.append(pv / cv if cv > 0 else b[4])

    def ok(self):
        return len(self.bars) > 100 and self.o == self.o and self.c == self.c

    def k_at(self, hm):
        """시각 hm(예: 901) 앞에 끝난 마지막 봉의 번호: 9:01에 사면 9:00 봉의 종가."""
        k = 0       # 첫 봉이 hm 뒤에 있으면(시가 VI 등) 첫 봉의 종가가 가장 이른 값
        for j, t in enumerate(self.hm):
            if t < hm:
                k = j
            else:
                break
        return k

    def model901(self):
        return self.o * (1 + (SLIP_K * self.vol5 + half_tick(self.o)) / 100)

    def mbuy(self, k):
        return self.bars[k][4] + self.tk

    def msell(self, k):
        return self.bars[k][4] - self.tk

    def close_px(self):
        return self.c


def leg_ret(buy, sell, fee=FEE):
    return (sell * (1 - fee / 100)) / (buy * (1 + fee / 100)) * 100 - 100


# ---------------------------------------------------------------- 채점
def stats(rows, lo, hi):
    """rows: [(날, 계좌 손익 %, 들어갔나)] → 합 · 복리 · 날 · 이익 비율 · 가장 나쁜 날 · t."""
    R = [r for r in rows if lo <= r[0] <= hi]
    inn = [r[1] for r in R if r[2]]
    E = 1.0
    pk = 1.0
    m = 0.0
    for r in R:
        E *= 1 + r[1] / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    t = st.mean(inn) / (st.stdev(inn) / math.sqrt(len(inn))) if len(inn) > 2 and st.stdev(inn) > 0 else 0.0
    return {"n": len(R), "sum": sum(r[1] for r in R), "cmp": (E - 1) * 100, "days_in": len(inn),
            "win": (sum(1 for x in inn if x > 0) / len(inn) * 100) if inn else 0.0,
            "worst": min([r[1] for r in R] or [0.0]), "mdd": m * 100, "t": t,
            "per_year": len(inn) / max(1, len(R)) * 245}


def paired(rows_a, rows_b, lo, hi):
    """날마다 a − b의 합과 t(같은 날끼리)."""
    A = {r[0]: r[1] for r in rows_a if lo <= r[0] <= hi}
    B = {r[0]: r[1] for r in rows_b if lo <= r[0] <= hi}
    ds = sorted(set(A) | set(B))
    x = [A.get(d, 0.0) - B.get(d, 0.0) for d in ds]
    nz = [v for v in x if abs(v) > 1e-12]
    t = st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else 0.0
    return {"diff": sum(x), "t": t, "days_diff": len(nz)}


def fmt(s):
    return "합 %+6.2f%% 복리 %+6.2f%% 날 %3d(1년 %3.0f) 이익 %3.0f%% 가장 나쁜 날 %+5.2f%% 줄어든 폭 %5.1f%% t %4.1f" % (
        s["sum"], s["cmp"], s["days_in"], s["per_year"], s["win"], s["worst"], s["mdd"], s["t"])


def run(policy, code="233740", days=None, **kw):
    """policy(day: Day, **kw) → [(w, 산 값, 판 값, 꼬리표)]. → [(날, 계좌 손익 %, 들어갔나, legs)]"""
    rows = []
    for d in days or days_all():
        X = Day(code, d)
        if not X.ok():
            rows.append((d, 0.0, False, []))
            continue
        legs = policy(X, **kw) or []
        r = sum(w * leg_ret(b, s) for w, b, s, _ in legs)
        rows.append((d, r, bool(legs), legs))
    return rows


def report(name, rows, base=None):
    s1, s2 = stats(rows, *FIND), stats(rows, *CHECK)
    line = "%-34s 찾기 %s | 확인 %s" % (name, fmt(s1), fmt(s2))
    if base is not None:
        p1, p2 = paired(rows, base, *FIND), paired(rows, base, *CHECK)
        line += " | 차 찾기 %+5.2f(t %4.1f) 확인 %+5.2f(t %4.1f)" % (p1["diff"], p1["t"], p2["diff"], p2["t"])
    print(line)
    return s1, s2


# ---------------------------------------------------------------- 기본 정책
def p_base_model(X, frac=1.0, vt=True, **_):
    """시험대 base_cal2와 같은 값: 하는 날 9시 1분 모델 값에 사서 종가."""
    if not X.go:
        return []
    w = frac * (X.vw if vt else 1.0)
    return [(w, X.model901(), X.close_px(), "base")]


def p_base_min(X, frac=1.0, vt=True, at=901, **_):
    """하는 날 시각 at 앞의 마지막 1분봉 종가 + 한 칸에 사서 종가."""
    if not X.go:
        return []
    k = X.k_at(at)
    if k < 0:
        return []
    w = frac * (X.vw if vt else 1.0)
    return [(w, X.mbuy(k), X.close_px(), "base")]
