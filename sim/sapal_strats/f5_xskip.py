"""f5 종목끼리: 처음 규칙(직전 저점에서 up칸 오르면 사고 +g칸에 지정가 매도) + 사지 않는 조건 + '다른 지수가 빠지는 중이면 안 삼'.

다른 지수(other index)
  233740 · 233160은 122630, 251340은 122630 · 114800, 코스피 쪽(122630 · 114800 · 252670)은 233740 · 233160의(OTH)
  지난 win초 등락을 '지수 단위'(등락 ÷ 배수, 인버스는 부호를 뒤집어 이 종목에 좋은 쪽이 +)로 바꿔 평균한다.
  그 값이 xthr 이하(이 종목에 나쁜 쪽으로 다른 지수가 움직이는 중)이면 그 신호에 사지 않는다.
  다른 종목의 값은 지금 체결의 초보다 앞선 초(t-1초 끝)까지 찍힌 것만 쓴다. 그 날 다른 종목 자료가 없으면 이 조건은 쓰지 않는다.
사지 않는 조건(own): §4-43의 묶음 — 평균가 위(vwap >= 0) · 잠잠(vola <= quiet, 한 칸이 0.02% 미만인 종목은 0.3) · RSI(5) >= 70 · 평균가 2% 아래(vwap <= -2).
  주의: 이 묶음의 기준값은 §4-43에서 모든 날(채점 날 포함)을 보고 정한 것이다. f5가 더한 것은 '다른 지수' 조건과 한 칸 문턱뿐이다.
up_pct · g_pct: 주면 신호 · 익절을 칸 대신 그날 첫 값의 %로 정한다(칸 = max(1, round(% / 한 칸의 %))). 없으면 up · g칸.
한 칸 문턱: 한 칸이 왕복 수수료(0.03%)보다 작은 종목(KODEX 레버리지 0.009%)은 사팔사팔을 하지 않는다(min_tick_pct).
  §4-42: 그 종목은 익절 한 번이 수수료를 겨우 넘어 본전에 99.6% 익절이 필요하다.

시험할 때(찾는 날만 쓰기): 환경 변수 F5_PARTNER_SPLIT=train 이면 다른 종목도 그 종목의 찾는 날(앞 60%)만 읽는다. 기본은 all(채점 단계용).
  F5_PARTNER_SPLIT=train PYTHONPATH=. python3 -m sim.sapal_eval sim/sapal_strats/f5_xskip.py
  찾는 날 결과(2026-12-19): 기본값 종목 평균 +0.124%, {"g": 6, "win": 1200} +0.175%. 코스닥150 레버리지 둘만 플러스, 인버스 셋은 마이너스, 122630은 거래 안 함.
"""
import os

from sim import sapal as SP
from sim import signal_sim as SS
from sim import ticks as T

PARAMS = {"up": 3, "g": 5, "win": 1800, "xthr": -0.25, "own": True, "quiet": 0.4, "rsi5": 70.0, "vwap_lo": -2.0, "min_tick_pct": 0.03, "partners": "oth",
          "up_pct": None, "g_pct": None}

LEV = {"122630": 2, "233740": 2, "233160": 2, "114800": -1, "251340": -1, "252670": -2}
KOSPI = ["122630", "114800", "252670"]
KOSDAQ = ["233740", "233160", "251340"]
OTH = {"233740": ["122630"], "233160": ["122630"], "251340": ["122630", "114800"],
       "122630": ["233740", "233160"], "114800": ["233740", "233160"], "252670": ["233740", "233160"]}

_ROWS = {}
_GRID = {}


def _split():
    return os.environ.get("F5_PARTNER_SPLIT", "all")


def _partner_rows(pc):
    if pc not in _ROWS:
        raw = [(d, rows) for d, (_, rows) in T.load_days(SP.DATA, pc).items() if rows and not T.broken(rows)]
        if _split() == "train":
            from sim.sapal_eval import TRAIN_FRAC
            raw = raw[:round(len(raw) * TRAIN_FRAC)]
        _ROWS[pc] = dict(raw)
    return _ROWS[pc]


def partner_grid(pc, d):
    """(첫 초, 초마다 마지막 값(칸) 목록) 또는 None."""
    key = (pc, d)
    if key not in _GRID:
        rows = _partner_rows(pc).get(d)
        if not rows:
            _GRID[key] = None
        else:
            tk = SP.kr_tick(rows[0][1])
            secs, lv = SS.prepare(rows, tk)[:2]
            t0 = secs[0]
            g = [None] * (secs[-1] - t0 + 1)
            for s, x in zip(secs, lv):
                g[s - t0] = x
            last = lv[0]
            for k in range(len(g)):
                if g[k] is None:
                    g[k] = last
                else:
                    last = g[k]
            _GRID[key] = (t0, g)
    return _GRID[key]


def _at(G, t):
    """그 종목의 t초 끝의 마지막 값(첫 체결 전이면 첫 값, 끝 뒤면 끝 값)."""
    t0, g = G
    k = t - t0
    return g[0] if k < 0 else g[-1] if k >= len(g) else g[k]


class XSkip:
    def __init__(self, prm):
        self.prm = prm
        self.up, self.g = prm["up"], prm["g"]

    def start(self, day):
        self.low = None
        self.code = day.code
        prm = self.prm
        tp = day.tick / (day.lv[0] * day.tick) * 100          # 한 칸의 %
        if prm["up_pct"]:
            self.up = max(1, round(prm["up_pct"] / tp))
        if prm["g_pct"]:
            self.g = max(1, round(prm["g_pct"] / tp))
        self.active = day.tick / (day.lv[0] * day.tick) * 100 >= prm["min_tick_pct"]
        names = OTH.get(day.code, []) if prm["partners"] == "oth" else []
        self.parts = [(pc, 1 if (LEV[pc] > 0) == (LEV[day.code] > 0) else -1, abs(LEV[pc])) for pc in names]
        self.grids = [(G, sg, lv) for (pc, sg, lv) in self.parts for G in [partner_grid(pc, day.d)] if G is not None]
        self.quiet = prm["quiet"] if day.tick / (day.lv[0] * day.tick) * 100 >= 0.02 else 0.3

    def cross(self, t):
        if not self.grids:
            return None
        w = self.prm["win"]
        v = []
        for G, sg, lev in self.grids:
            a, b = _at(G, t - 1), _at(G, t - 1 - w)
            v.append((a / b - 1) * 100 * sg / lev)
        return sum(v) / len(v)

    def skip(self, ctx):
        prm = self.prm
        if prm["own"]:
            f = ctx.feats()
            if f["vwap"] >= 0.0 or f["vola"] <= self.quiet or f["rsi5"] >= prm["rsi5"] or f["vwap"] <= prm["vwap_lo"]:
                return True
        if prm["xthr"] is not None:
            x = self.cross(ctx.t)
            if x is not None and x <= prm["xthr"]:
                return True
        return False

    def on(self, ctx):
        p = ctx.p
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.up:
            lots = ctx.lots() if self.active else None
            if self.active and len(lots) < ctx.max_lots:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p     # base.py와 같이 같은 값 중복 확인에만 쓴다
                if all(L["buy"] != b for L in lots) and not self.skip(ctx):
                    lid = ctx.buy()
                    ctx.limit_sell(lid, b + self.g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return XSkip(dict(PARAMS, **prm))
