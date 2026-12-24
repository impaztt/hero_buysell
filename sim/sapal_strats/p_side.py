"""사용자 제안(2026-12-22): 오를 때는 레버리지, 내릴 때는 인버스로 사팔사팔. 애매하면 둘 다 들거나 쉰다.
시험대: sim/sapal_pair.py(레버리지 + 인버스 1분봉).

쪽 고르기(side)
  "L" 레버리지만 · "I" 인버스만 · "both" 늘 둘 다
  "pup" 그날의 오를 가능성(pup2, 9시 시가 뒤에 정해짐)이 a 이상이면 L, b 이하이면 I, 그 사이(애매)는 mid("none" · "both" · "L" · "I")
  "trend" 장중에 쪽을 바꾼다: 지금 L 값이 그날 평균가(VWAP)보다 tz% 넘게 위면 L, 아래면 I, 그 사이는 mid. 바뀐 쪽의 새 매수만 막고 든 것은 그대로 판다
  "pup+trend" pup으로 고른 쪽과 trend가 같을 때만(애매한 날은 trend만)
매매 엔진(engine) — 고른 쪽에서 무엇을 하나
  "orig"  처음 규칙(1분봉판 m_base): 저점에서 up칸 반등한 분에 1묶음, 산 값 + g칸 지정가. 칸은 그 종목의 호가 칸
  "deep"  팀 3 최종 후보(k_final): 깊이 빠진 과매도에서 사고 바구니로 팖
  "hold"  9시 1분에 hold_size묶음 사서 장 끝까지(사팔사팔이 아니라 비교용)
"""
import importlib.util
import os

from sim import sapal_min as SM

HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = {"side": "pup", "a": 0.55, "b": 0.45, "mid": "none", "tz": 0.3, "engine": "orig", "up": 3, "g": 5,
          "hold_size": 100.0, "inv_mult": 1.0, "deep": {}}
_MOD = {}


def _mod(name):
    if name not in _MOD:
        spec = importlib.util.spec_from_file_location("s_" + name, os.path.join(HERE, name + ".py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _MOD[name] = m
    return _MOD[name]


class One:
    """한 종목만 보이게 해서 sapal_min용 전략(m_base · k_final)을 그대로 돌린다."""
    def __init__(self, ctx, code, mult, gate):
        self.c, self.code, self.mult, self.gate = ctx, code, mult, gate
        self.state = {}

    @property
    def m(self):
        return self.c.m

    @property
    def bar(self):
        return self.c.bar(self.code)

    @property
    def day(self):
        return self._day

    def closes(self, n):
        return self.c.closes(self.code, n)

    def bars_so_far(self):
        return self.c.bars_so_far(self.code)

    def past(self, n):
        return self.c.past(self.code, n)

    def lots(self):
        return [{"id": L["id"], "buy": L["buy"], "m": L["m"], "size": L["size"] / self.mult, "limit": L["limit"]} for L in self.c.lots(self.code)]

    def buy(self, size=1.0):
        if not self.gate():
            return None
        return self.c.buy(self.code, size * self.mult)

    def limit_sell(self, lid, p):
        self.c.limit_sell(lid, p)

    def sell(self, lid):
        self.c.sell(lid)


class Side:
    def __init__(self, p):
        self.p = p

    def start(self, ctx):
        p = self.p
        self.sub = {}
        self.cur = None
        for code, mult in ((ctx.L, 1.0), (ctx.I, p["inv_mult"])):
            if p["engine"] == "hold":
                continue
            v = One(ctx, code, mult, (lambda code=code: self.allow(code)))
            v._day = SM.Day(code, ctx.d, ctx.B[code])
            if p["engine"] == "orig":
                s = _mod("m_base").make(dict(_mod("m_base").PARAMS, up=p["up"], g=p["g"]))
            else:
                s = _mod("k_final").make(dict(_mod("k_final").PARAMS, **p["deep"]))
            s.start(v._day)
            self.sub[code] = (v, s)
        self.day_side = None

    def _pup_side(self, ctx):
        P = ctx.pup()
        x = P.get("pup2")
        if x is None:
            return "none"
        if x >= self.p["a"]:
            return "L"
        if x <= self.p["b"]:
            return "I"
        return self.p["mid"]

    def _trend_side(self, ctx):
        bs = ctx.bars_so_far(ctx.L)
        pv = sum((b[2] + b[3] + b[4]) / 3 * b[5] for b in bs)
        vv = sum(b[5] for b in bs)
        if vv <= 0:
            return self.p["mid"]
        vw = pv / vv
        g = (bs[-1][4] / vw - 1) * 100
        if g > self.p["tz"]:
            return "L"
        if g < -self.p["tz"]:
            return "I"
        return self.p["mid"]

    def side_now(self, ctx):
        s = self.p["side"]
        if s in ("L", "I", "both"):
            return s
        if ctx.m < 1:
            return "none"
        if s == "pup":
            if self.day_side is None:
                self.day_side = self._pup_side(ctx)
            return self.day_side
        if s == "trend":
            return self._trend_side(ctx)
        if self.day_side is None:
            self.day_side = self._pup_side(ctx)
        t = self._trend_side(ctx)
        if self.day_side in ("L", "I"):
            return self.day_side if t in (self.day_side, "both") else "none"
        return t

    def allow(self, code):
        s = self.cur
        if s == "both":
            return True
        return (s == "L" and code == self._ctx.L) or (s == "I" and code == self._ctx.I)

    def on_bar(self, ctx):
        self._ctx = ctx
        self.cur = self.side_now(ctx)
        if self.p["engine"] == "hold":
            if ctx.m == 1:
                ws = {"L": [(ctx.L, 1.0)], "I": [(ctx.I, self.p["inv_mult"])], "both": [(ctx.L, 0.5), (ctx.I, 0.5 * self.p["inv_mult"])]}.get(self.cur, [])
                for code, w in ws:
                    ctx.buy(code, min(self.p["hold_size"] * w, 100 - ctx.used()))
            return
        for code, (v, s) in self.sub.items():
            s.on_bar(v)


def make(p):
    return Side(p)
