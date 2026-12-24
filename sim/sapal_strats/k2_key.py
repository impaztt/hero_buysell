"""k2 후보 2(2026-12-22): 종목마다 '정답지 표'를 날마다 다시 만들어 쓰는 사팔사팔(1분봉 시험대용, 순수 파이썬).

정답지 표: 그날 앞의 날들(ctx.past, 그 종목만)의 모든 분에서 '여기서 샀다면'의 손익을 파는 법 EXITS마다 매기고,
  상태 칸(grid)마다 모은다. 칸의 값 = (합 + k × 그 파는 법의 전체 평균) ÷ (건수 + k)(건수가 적은 칸을 전체 평균 쪽으로 줄여 잡음).
  칸이 나온 날이 kd일 이상이고 값이 thr(%) 넘는 칸 × 파는 법만 '사는 칸'으로 둔다(칸마다 값이 가장 큰 파는 법 하나).
그날: 분마다 k2_lib.Feat로 상태 칸을 구해, 사는 칸이면 그 분 종가 + 1칸에 size묶음을 사고 그 칸의 파는 법대로 판다.
  같은 값에 이미 들고 있는 묶음이 있으면 사지 않는다. 9:01 ~ t1(hhmm)에만 산다.
상태 칸(grid):
  G1 앞 분까지 이어진 하락 수(0 ~ 5+) × RSI14(15 · 25 · 35 · 50 · 65로 나눔) × 지금 분 오름
  G3 모양(투매 끝 · 다이버전스 · 이중 바닥 · 높은 저점 · 아래꼬리 · 하락 속도 줄어듦 · 없음) × 출렁임 단위 낙폭(dz: −4 · −2.5 · −1.5 · 0) × 시각(9:30 · 11:00 · 13:00)
  G5 앞 분까지 이어진 하락 수 × 그 구간 낙폭(−1.5 · −0.8 · −0.4 · −0.2%) × 직전 5분 가장 큰 거래량 배수(1.5 · 3 · 5) × 시각
파는 법(EXITS): f10 10분 뒤 시장가 · pX TY: 산 값 × (1 + X%)를 칸에 올린 값에 지정가, Y분 뒤 시장가.
체결은 시험대와 같다(지정가는 뒤 분 고가 ≥ 값 + 1칸, 시장가는 종가 − 1칸, 수수료 각 0.015%). 앞의 날 표에는 그날 안의 손익만 넣는다.
gate "go"면 ETF 매매 대시보드가 '산다'인 날만(9:01부터).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_lib  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "..", ".."))

FEE = 0.00015
EXITS = [("f", 10, None), ("p", 0.3, 10), ("p", 0.5, 10), ("p", 0.8, 10), ("p", 0.5, 30), ("p", 0.8, 30)]
PARAMS = {"grid": "G3", "k": 30.0, "thr": 0.15, "kd": 8, "min_days": 20, "win": 0, "t1": 1510, "size": 1, "gate": "none"}
_DAY = {}      # (종목, 날, grid) → {칸: [건수, [합 × 파는 법]]}


def _b(x, edges):
    i = 0
    for e in edges:
        if x > e:
            i += 1
        else:
            break
    return i


def cell(f, hm, grid):
    tb = _b(hm, [930, 1100, 1300])
    if grid == "G1":
        return (min(f["dnp"], 5), _b(f["rsi14"], [15, 25, 35, 50, 65]), f["up"])
    if grid == "G3":
        if f["cap"]:
            sh = 1
        elif f["dv"]:
            sh = 2
        elif f["db"]:
            sh = 3
        elif f["hl"]:
            sh = 4
        elif f["lw"] > 0.5 and f["lwv"] > 1:
            sh = 5
        elif f["dnp"] >= 3 and f["shr"] < 0.5 and f["up"]:
            sh = 6
        else:
            sh = 0
        return (sh, _b(f["dz"], [-4, -2.5, -1.5, 0]), tb)
    if grid == "G5":
        return (min(f["dnp"], 5), _b(f["dnd"], [-1.5, -0.8, -0.4, -0.2]), _b(f["vr5"], [1.5, 3, 5]), tb)
    raise ValueError(grid)


def _target(b, pct, t):
    return -(-b * (1 + pct / 100) // t) * t


def outcome(bars, t, m, ex):
    """m분 종가 + 1칸에 샀다면의 손익(묶음 대비 %)."""
    N = len(bars)
    b = bars[m][4] + t
    kind, a, T = ex
    if kind == "f":
        j = min(m + a, N - 1)
        s = bars[j][4] - t
    else:
        P = _target(b, a, t)
        jT = min(m + T, N - 1)
        s = None
        for j in range(m + 1, jT + 1):
            if bars[j][2] >= P + t:
                s = P
                break
        if s is None:
            s = bars[jT][4] - t
    return (s - b - (b + s) * FEE) / b * 100


def day_table(code, d, bars, grid):
    key = (code, d, grid)
    if key not in _DAY:
        t = k2_lib.tick(bars[0][1])
        F = k2_lib.Feat()
        tab = {}
        N = len(bars)
        for m, bar in enumerate(bars):
            f = F.update(bar)
            hm = int(bar[0])
            if m >= N - 1 or hm < 901 or hm > 1510:
                continue
            c = cell(f, hm, grid)
            e = tab.get(c)
            if e is None:
                e = tab[c] = [0, [0.0] * len(EXITS)]
            e[0] += 1
            for i, ex in enumerate(EXITS):
                e[1][i] += outcome(bars, t, m, ex)
        _DAY[key] = tab
    return _DAY[key]


def build_key(code, past, p):
    """앞의 날들로 사는 칸 {칸: (파는 법 번호, 값)}."""
    if len(past) < p["min_days"]:
        return {}
    if p["win"]:
        past = past[-p["win"]:]
    agg, nd = {}, {}
    tot_n, tot_s = 0, [0.0] * len(EXITS)
    for d, bars in past:
        for c, (n, s) in day_table(code, d, bars, p["grid"]).items():
            e = agg.get(c)
            if e is None:
                e = agg[c] = [0, [0.0] * len(EXITS)]
            e[0] += n
            for i in range(len(EXITS)):
                e[1][i] += s[i]
                tot_s[i] += s[i]
            tot_n += n
            nd[c] = nd.get(c, 0) + 1
    prior = [x / tot_n for x in tot_s] if tot_n else [0.0] * len(EXITS)
    key = {}
    for c, (n, s) in agg.items():
        if nd[c] < p["kd"]:
            continue
        best = None
        for i in range(len(EXITS)):
            v = (s[i] + p["k"] * prior[i]) / (n + p["k"])
            if v > p["thr"] and (best is None or v > best[1]):
                best = (i, v)
        if best:
            key[c] = best
    return key


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.F = k2_lib.Feat()
        self.key = None
        self.meta = {}
        self.ok = True
        if self.p["gate"] == "go":
            from sim.sapal_strats import h6_user
            self.ok = h6_user.day_ok("233740", day.d, "go", 0.55)

    def on_bar(self, ctx):
        p = self.p
        if self.key is None:
            self.key = build_key(ctx.day.code, ctx.past(10 ** 6), p) if self.ok else {}
        m, bar = ctx.m, ctx.bar
        t = ctx.day.tick
        f = self.F.update(bar)
        for L in ctx.lots():
            mt = self.meta.get(L["id"])
            if mt and L["m"] < m and m - L["m"] >= mt:
                ctx.sell(L["id"])
        hm = int(bar[0])
        if not self.key or hm < 901 or hm > p["t1"]:
            return
        c = cell(f, hm, p["grid"])
        if c not in self.key:
            return
        b = bar[4] + t
        if any(L["buy"] == b for L in ctx.lots()):
            return
        lid = ctx.buy(p["size"])
        if lid is None:
            return
        kind, a, T = EXITS[self.key[c][0]]
        if kind == "f":
            self.meta[lid] = a
        else:
            ctx.limit_sell(lid, _target(b, a, t))
            self.meta[lid] = T


def make(p):
    return S(dict(PARAMS, **p))

