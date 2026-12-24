"""k3 2바퀴(2026-12-22) 공용: '깊게 빠진 과매도'(k3_deep) 뼈대 + 무너지는 날 대책 + 종목별 정답지(그날 앞의 날로만).

뼈대(k3_deep와 같은 계산, 기본값이면 손익이 끝자리까지 같다):
  지금까지의 저점에서 up_pct% 넘게(칸 단위로 올림, 적어도 1칸) 반등한 분(m ≥ 1)에
  RSI14(와일더, 그날 첫 분부터, 지금 분 종가 포함) ≤ rsi_max · 직전 10분 1분봉 폭 평균 ≥ vola_min ·
  30분 고점(지금 분 포함 30개 분의 고가)에서 내려온 폭 ≥ dd30_z × vol5(이 종목 1분봉으로 센 직전 5일 하루 폭 평균, k3_feat.day_ext)
  이면 그 분 종가 + 1칸에 사고 산 값 + g_pct%(칸 올림)에 지정가. 같은 값에 들고 있는 묶음이 있으면 안 산다. 못 팔면 장 끝 정리.

2바퀴에 더한 것(모두 그 분까지 알 수 있는 값만, 0 · -1 · "fix"면 끔):
  sp        ≥ 0이면 들고 있는 묶음 가운데 가장 낮게 산 값보다 sp% 넘게 아래일 때만 또 산다(물린 묶음 위에 겹쳐 사지 않기).
  sp_z      > 0이면 sp 대신 sp_z × vol5 %.
  day_cap   하루에 사는 묶음 수 한도.  max_open  동시에 들고 있는 묶음 수 한도.
  wait      깊이 기준을 처음 넘은 분(그 구간이 끊겼다 다시 넘으면 다시 셈)부터 wait분 동안은 안 산다.
  size_mode "vol"이면 묶음 크기 = size × min(1, vref ÷ vol5). vref는 그 종목 앞 vref_n일 하루 폭의 가운데 값(그날 앞의 날만).
  stop_z    산 값에서 stop_z × vol5 % 넘게 빠진 분 종가 − 1칸에 판다.
  be        산 뒤 be분이 지나도 안 팔렸으면 지정가를 본전(산 값 + 수수료를 넘는 첫 칸)으로 낮춘다.
  tx        산 뒤 tx분이 지나도 안 팔렸으면 시장가로 판다.
  sx_n, sx_k 산 뒤 sx_n분이 지나도 안 팔렸고 그날 시가 대비 −sx_k × vol5 % 아래면 판다(상태별 정리).
  loss_day  그날 판 것 + 들고 있는 것의 손익 합(계좌 %)이 −loss_day 아래로 내려가면 그날 더는 안 산다.

정답지 모드(wf = "z" · "zr" · "zrv"): 날마다 이 종목의 그날 앞의 날들(과거 wf_n일, 0이면 전부)에서 같은 반등 신호를
  모두 다시 찾아, 신호마다 '그 분에 사서 +g_pct% 아니면 장 끝'의 실제 결과(시험대와 같은 체결 · 수수료)를 낸다.
  후보 문턱(z: dd30_z 후보, r: rsi_max 후보, v: vola_min 후보)마다 그 문턱을 넘은 앞날 신호의 결과를 모아
  wf_crit 기준으로 가장 나은 문턱을 그날 쓴다. 앞날 신호가 wf_min개보다 적은 문턱은 고르지 않는다. 고를 문턱이 없으면 그날 안 산다.
    wf_crit "lcb"  평균 − wf_k × 표준오차(가장 큰 것), 그 값이 wf_floor 이하면 안 삼
            "sum"  결과 합(가장 큰 것), 0 이하면 안 삼
  같은 날 · 뒤의 날의 신호는 표에 넣지 않는다. 종목마다 따로 만든다.
"""
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_feat as K  # noqa: E402

PARAMS = {"rsi_max": 25.0, "vola_min": 0.6, "dd30_z": 0.4, "up_pct": 0.1, "g_pct": 0.5, "size": 1.0,
          "sp": -1.0, "sp_z": 0.0, "day_cap": 0, "max_open": 0, "wait": 0,
          "size_mode": "fix", "vref_n": 60, "size_cap": 1.0,
          "stop_z": 0.0, "be": 0, "tx": 0, "sx_n": 0, "sx_k": 0.0, "loss_day": 0.0,
          "wf": None, "wf_n": 0, "wf_min": 30, "wf_crit": "lcb", "wf_k": 1.0, "wf_floor": 0.0,
          "wf_z": [0.2, 0.3, 0.4, 0.5, 0.6, 0.8], "wf_r": [15.0, 20.0, 25.0, 30.0], "wf_v": [0.4, 0.6, 0.8],
          "per": {}}
FEE = K.FEE
_EV = {}


def _ceil_ticks(x, t):
    return -(-x // t) * t


def day_events(code, d, up_pct, g_pct):
    """지난 날 d의 반등 신호(뼈대와 같은 신호 · 저점 다시 잡기)마다 (rsi14, vola10, z, 결과 %).
    거르기 문턱과 상관없이 신호를 모두 낸다(rsi ≤ 40 · vola ≥ 0.3 · z ≥ 0.1만 남겨 크기를 줄임). 지난 날에만 부른다."""
    k = (code, d, up_pct, g_pct, K.lock())
    if k in _EV:
        return _EV[k]
    bars = K.mins(code)[d]
    t = K.tick(bars[0][1])
    vol5 = K.day_ext(code, d)["vol5own"] or 5.0
    R = K._Rsi(14)
    rg, low, out = [], None, []
    for m, bar in enumerate(bars):
        hm, o, h, l, c, v = bar
        R.add(c)
        vola = sum(rg[-10:]) / len(rg[-10:]) if rg else 0.0
        low = l if low is None else min(low, l)
        need = max(t, _ceil_ticks(c * up_pct / 100, t))
        if c - low >= need and m >= 1:
            hi30 = max(x[2] for x in bars[max(0, m - 29):m + 1])
            z = -(c / hi30 - 1) * 100 / vol5
            if R.val <= 40 and vola >= 0.3 and z >= 0.1:
                p, j, lo = K.outcome(bars, m, None, g_pct)
                out.append((R.val, vola, z, p))
            low = c
        rg.append((h - l) / c * 100)
    _EV[k] = out
    return out


def _score(xs, crit, kk):
    if crit == "sum":
        return sum(xs)
    mu = st.mean(xs)
    se = st.pstdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else 9.0
    return mu - kk * se


def wf_pick(code, d, p):
    """그날 앞의 날들로 만든 정답지에서 문턱 고르기 → (rsi_max, vola_min, dd30_z) 또는 None(안 함), 표 요약."""
    ds = [x for x in sorted(K.mins(code)) if x < d]
    if p["wf_n"] > 0:
        ds = ds[-p["wf_n"]:]
    ds = ds[5:] if len(ds) > 5 and p["wf_n"] == 0 else ds          # 앞 5일은 vol5가 없음
    ev = [e for x in ds for e in day_events(code, x, p["up_pct"], p["g_pct"])]
    zs = p["wf_z"] if "z" in p["wf"] else [p["dd30_z"]]
    rs = p["wf_r"] if "r" in p["wf"] else [p["rsi_max"]]
    vs = p["wf_v"] if "v" in p["wf"] else [p["vola_min"]]
    best, bk = None, None
    for z in zs:
        for r in rs:
            for v in vs:
                xs = [e[3] for e in ev if e[0] <= r and e[1] >= v and e[2] >= z]
                if len(xs) < p["wf_min"]:
                    continue
                s = _score(xs, p["wf_crit"], p["wf_k"])
                if best is None or s > best:
                    best, bk = s, (r, v, z, len(xs), st.mean(xs))
    floor = 0.0 if p["wf_crit"] == "sum" else p["wf_floor"]
    if best is None or best <= floor:
        return None
    return bk


class S:
    def __init__(self, p):
        self.base = p

    def start(self, day):
        p = self.p = dict(self.base, **(self.base.get("per") or {}).get(day.code, {}))
        self.code, self.d = day.code, day.d
        self.low = None
        self.R = K._Rsi(14)
        self.rg = []
        self.vol5 = K.day_ext(day.code, day.d)["vol5own"] or 5.0
        self.o0 = None
        self.nbuy = 0
        self.ep = None          # 깊이 기준을 넘은 구간이 시작된 분
        self.stopped = False
        self.realized = 0.0
        self.mult = p["size"]
        if p["size_mode"] == "vol":
            D = K.mins(day.code)
            ds = [x for x in sorted(D) if x < day.d][-p["vref_n"]:]
            rgs = [(max(b[2] for b in D[x]) - min(b[3] for b in D[x])) / D[x][0][1] * 100 for x in ds]
            vref = st.median(rgs) if rgs else self.vol5
            self.mult = p["size"] * min(p["size_cap"], vref / self.vol5)
        self.th = (p["rsi_max"], p["vola_min"], p["dd30_z"])
        self.pick = None
        if p["wf"]:
            self.pick = wf_pick(day.code, day.d, p)
            self.th = self.pick[:3] if self.pick else None

    def _exits(self, ctx, c, t):
        p = self.p
        for L in ctx.lots():
            if L["m"] >= ctx.m:
                continue
            b, age = L["buy"], ctx.m - L["m"]
            why = None
            if p["stop_z"] > 0 and c <= b * (1 - p["stop_z"] * self.vol5 / 100):
                why = "stop"
            elif p["tx"] > 0 and age >= p["tx"]:
                why = "time"
            elif p["sx_n"] > 0 and age >= p["sx_n"] and (c / self.o0 - 1) * 100 <= -p["sx_k"] * self.vol5:
                why = "state"
            if why:
                ctx.sell(L["id"])
            elif p["be"] > 0 and age >= p["be"]:
                be = b + max(t, _ceil_ticks(2 * FEE * b, t))
                if L["limit"] is not None and L["limit"] > be:
                    ctx.limit_sell(L["id"], be)

    def on_bar(self, ctx):
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        if self.o0 is None:
            self.o0 = o
        self.R.add(c)
        rsi = self.R.val
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        if ctx.trades or ctx._lots:
            self._exits(ctx, c, t)
        hi30 = max(x[2] for x in ctx.day.bars[max(0, m - 29):m + 1])
        z = -(c / hi30 - 1) * 100 / self.vol5
        th = self.th
        deep = th is not None and z >= th[2]
        if deep and self.ep is None:
            self.ep = m
        elif not deep:
            self.ep = None
        if p["loss_day"] > 0 and not self.stopped:
            unreal = sum((c - t - L["buy"] - (L["buy"] + c - t) * FEE) / L["buy"] * L["size"] for L in ctx.lots())   # 계좌 %(묶음 1 = 1%)
            if ctx.pnl + unreal <= -p["loss_day"]:
                self.stopped = True
        need = max(t, _ceil_ticks(c * p["up_pct"] / 100, t))
        if c - self.low >= need and m >= 1:
            ok = th is not None and not self.stopped and rsi <= th[0] and vola >= th[1] and deep
            lots = ctx.lots() if ok else []
            if ok and p["wait"] > 0 and m - self.ep < p["wait"]:
                ok = False
            if ok and p["day_cap"] > 0 and self.nbuy >= p["day_cap"]:
                ok = False
            if ok and p["max_open"] > 0 and len(lots) >= p["max_open"]:
                ok = False
            if ok and lots and (p["sp"] >= 0 or p["sp_z"] > 0):
                gap = p["sp_z"] * self.vol5 if p["sp_z"] > 0 else p["sp"]
                lo_b = min(L["buy"] for L in lots)
                if not (c + t < lo_b * (1 - gap / 100) - 1e-9):
                    ok = False
            if ok and (c + t) not in {L["buy"] for L in lots}:
                lid = ctx.buy(self.mult)
                if lid is not None:
                    self.nbuy += 1
                    b = c + t
                    ctx.limit_sell(lid, b + _ceil_ticks(b * p["g_pct"] / 100, t))
            self.low = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(dict(PARAMS, **p))
