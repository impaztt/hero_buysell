"""r2(사팔사팔 팀 2, 2026-12-22): 장중에 그만두기 — 목표 · 한도 · 킬 스위치. 처음 규칙(base) 바탕.

사기 · 팔기는 처음 규칙과 같다: 체결가가 직전 저점에서 up칸 오르면 한 묶음 사고 산 값 + g칸에 지정가 매도(같은 값에는 한 묶음).
hig > 0이면 그날 고점에서 hig% 넘게 내려와 있을 때 안 산다(g1_trend의 hi_gap, §4-51).

그만두기(모두 그 순간까지의 값만 쓴다. 평가 손익 = 실현 손익 + 들고 있는 묶음을 지금 값 − 1칸에 판다고 본 값 − 수수료, '최대 묶음 × 첫 값' 대비 %)
  tgt      평가 손익이 +tgt%에 닿으면 모두 시장가로 팔고 그날 끝(0이면 안 씀)
  tgt_r    실현 손익만으로 +tgt_r%에 닿으면 tgt_act(flat 모두 팔고 끝 / nobuy 새로 안 사고 남은 묶음은 지정가 · 장 끝 정리)
  stop     평가 손익이 −stop%에 닿으면 모두 팔고 그날 끝
  trail    평가 손익이 그날 최고에서 trail%p 내려오면(그 최고가 arm% 이상이었을 때) 모두 팔고 끝
  stuck_min / stuck_tk / stuck_pct   산 뒤 stuck_min분 넘게 못 판 묶음 / 산 값보다 stuck_tk칸 / stuck_pct% 넘게 내려간 묶음이 생기면 stuck_act
               (nobuy 그날 새로 안 삼 / pause 그런 묶음이 없어질 때까지 안 삼 / flat 모두 팔고 끝)
  t_nobuy  첫 체결 뒤 이 분이 지나면 새로 안 삼(0이면 안 씀)     t_flat  첫 체결 뒤 이 분에 모두 팔고 끝
  max_hold 한꺼번에 들고 있을 묶음 수 한도   max_buys 그날 살 수 있는 횟수
  t_start  첫 체결 뒤 이 분부터 산다
  go       1이면 ETF 매매 대시보드의 '하는 날'(sim.rethink.go_b: 낮에 오를 가능성 pup2 ≥ a 또는 시가 간격 ≥ g × 직전 5일 폭,
           a · g는 그해 앞의 해들로 고른 값)에만 한다. 판정은 그날 9시 시가가 찍힌 뒤 정해지는 값이다(pup_<종목>.json, 233160은 233740의 판정).
"""
import json
import os
PARAMS = {"up": 3, "g": 5, "hig": 0.0,
          "tgt": 0.0, "tgt_r": 0.0, "tgt_act": "flat", "stop": 0.0, "trail": 0.0, "arm": 0.0,
          "stuck_min": 0.0, "stuck_tk": 0, "stuck_pct": 0.0, "stuck_act": "nobuy",
          "t_nobuy": 0.0, "t_flat": 0.0, "max_hold": 100, "max_buys": 0, "t_start": 0.0, "go": 0}

FEE = 0.00015
_GO = {}


def go_day(code, d):
    """그날이 '하는 날'인가(9시 시가 뒤에 알 수 있는 값만)."""
    from sim import rethink as RT
    src = {"233160": "233740"}.get(code, code)
    if src not in _GO:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "collect", "data", "pup_%s.json" % src)
        _GO[src] = (json.load(open(path, encoding="utf-8")), RT.load_plan())
    P, plan = _GO[src]
    return d in P and RT.go_b(P[d], plan.get(d[:4]))


class Stop:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        self.off = bool(self.P["go"]) and not go_day(day.code, day.d)
        self.low = None
        self.t0 = None
        self.halt = False        # 새로 안 삼
        self.flat = False        # 모두 팔고 끝
        self.why = ""
        self.peak = -1e9
        self.buys = 0
        self._key = None
        self._n = 0
        self._sb = 0
        self._old = 0
        self._maxb = 0

    def _scan(self, ctx):
        L = ctx._lots
        key = (ctx.pnl, len(L))
        if key != self._key:
            self._key = key
            self._n = len(L)
            if L:
                v = L.values()
                self._sb = sum(x[0] for x in v)
                self._old = min(x[1] for x in v)
                self._maxb = max(x[0] for x in v)
            else:
                self._sb, self._old, self._maxb = 0, 0, 0

    def _stuck(self, t, p):
        P = self.P
        return bool((P["stuck_min"] and t - self._old > P["stuck_min"] * 60) or (P["stuck_tk"] and self._maxb - p > P["stuck_tk"])
                    or (P["stuck_pct"] and (self._maxb - p) / self._maxb * 100 > P["stuck_pct"]))

    def on(self, ctx):
        if self.off:
            return
        P = self.P
        p, t = ctx.p, ctx.t
        if self.t0 is None:
            self.t0, self.cap = t, ctx.max_lots * p
        if self.flat:
            if ctx._lots:
                ctx.sell_all()
            return
        self._scan(ctx)
        tod = (t - self.t0) / 60
        e = p - 1
        mtm = (ctx.pnl + self._n * e * (1 - FEE) - self._sb) / self.cap * 100
        real = (ctx.pnl + self._sb * FEE) / self.cap * 100        # ctx.pnl은 들고 있는 묶음의 산 수수료까지 뺀 값이라 그것을 되돌린 실현 손익
        self.peak = max(self.peak, mtm)
        kill = ""
        if P["tgt"] and mtm >= P["tgt"]:
            kill = "tgt"
        elif P["stop"] and mtm <= -P["stop"]:
            kill = "stop"
        elif P["trail"] and self.peak >= P["arm"] and mtm <= self.peak - P["trail"]:
            kill = "trail"
        elif P["t_flat"] and tod >= P["t_flat"]:
            kill = "time"
        elif P["tgt_r"] and real >= P["tgt_r"] and not self.halt:
            if P["tgt_act"] == "flat":
                kill = "tgt_r"
            else:
                self.halt, self.why = True, "tgt_r"
        if not kill and (P["stuck_min"] or P["stuck_tk"] or P["stuck_pct"]) and self._n:
            st = self._stuck(t, p)
            if st:
                if P["stuck_act"] == "flat":
                    kill = "stuck"
                elif P["stuck_act"] == "nobuy" and not self.halt:
                    self.halt, self.why = True, "stuck"
        if kill:
            self.flat, self.why = True, kill
            ctx.sell_all()
            return
        paused = False
        if P["stuck_act"] == "pause" and self._n and self._stuck(t, p):
            paused = True
        if P["t_nobuy"] and tod >= P["t_nobuy"]:
            self.halt = True
        # 처음 규칙
        if self.low is None:
            self.low = p
            return
        if p - self.low >= P["up"]:
            ok = not self.halt and not paused and tod >= P["t_start"] and self._n < min(P["max_hold"], ctx.max_lots)
            ok = ok and not (P["max_buys"] and self.buys >= P["max_buys"])
            if ok and P["hig"]:
                ok = ctx.feats()["hi_gap"] < P["hig"]
            if ok:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                if all(L[0] != b for L in ctx._lots.values()):
                    lid = ctx.buy()
                    if lid is not None:
                        self.buys += 1
                        ctx.limit_sell(lid, b + P["g"])
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Stop(prm)
