"""f4 처음 규칙 + 호가 한 칸을 덜 내는 주문(체결 흐름).
신호는 처음 규칙과 같다(체결가가 직전 저점에서 up칸 오르면 한 묶음, 산 값 + g칸에 지정가 매도, 같은 값에는 한 묶음).
바꾼 것은 주문 방법뿐이다(fair=1):
  · 신호가 난 체결이 오른 체결(대개 매도호가에 찍힌 체결)이면 시장가로 사지 않는다(시험대는 그 값 + 1칸 이상에 사 준다 = 매도호가보다 한 칸 비쌈).
    그 값에 지정가 매수를 걸고 wait초 안에 그 아래 체결이 찍히면 그 값에 산다(= 매도호가에 삼). 안 되면 거둔다.
  · 내린 체결(매수호가 쪽)이면 시장가(그 값 + 1칸 ≈ 매도호가).
  · 장 끝 eod_min분 전부터는 새로 사지 않고 남은 묶음을 판다: 오른 체결 뒤면 시장가(≈ 매수호가), 내린 체결 뒤면 그 값에 지정가(그 위 체결이 찍히면 팔림).
    마지막까지 안 팔리면 시험대가 마지막 값 − 1칸에 판다.
nobuy: 사지 않는 조건(sim.sapal.NOBUY의 이름: 기준값). 예 {"vwap_hi": 0.0, "quiet": 0.4}
결정에는 지금까지의 체결 값만 쓴다(ctx.p, ctx.t, ctx.feats()). 장 끝 시각은 달력으로 안다(10시에 여는 날은 16:20, 아니면 15:20)."""
from sim import sapal as SP

PARAMS = {"up": 3, "g": 5, "fair": 1, "wait": 30, "eod_min": 0, "nobuy": {}, "stop_min": 0}


class FairGrid:
    def __init__(self, prm):
        self.p = dict(PARAMS, **prm)
        self.conds = [(SP.NOBUY[k][0], SP.NOBUY[k][1], x) for k, x in self.p["nobuy"].items()]

    def start(self, day):
        self.low = None
        self.prev = None
        self.sg = 0
        self.pend = {}            # 주문 id → (값, 건 초)
        self.close = None
        self.t0 = None

    def _skip(self, ctx):
        if not self.conds:
            return False
        f = ctx.feats()
        return any(f[fn] >= x if op == ">=" else f[fn] <= x for fn, op, x in self.conds)

    def on(self, ctx):
        P = self.p
        p, t = ctx.p, ctx.t
        if self.t0 is None:
            self.t0 = t
            self.close = 16 * 3600 + 20 * 60 if t >= 10 * 3600 else 15 * 3600 + 20 * 60
        if self.prev is not None and p != self.prev:
            self.sg = 1 if p > self.prev else -1
        self.prev = p
        lots = ctx.lots()
        # 지정가 매수가 체결된 묶음에 매도 걸기
        for L in lots:
            if L["limit"] is None and not self._eod(t):
                ctx.limit_sell(L["id"], L["buy"] + P["g"])
        # 걸어 둔 매수: 체결됐거나 시간이 지났으면 지운다
        if self.pend:
            live = {o["id"] for o in ctx.orders()}
            for oid in list(self.pend):
                if oid not in live:
                    del self.pend[oid]
                elif t - self.pend[oid][1] >= P["wait"] or self._eod(t):
                    ctx.cancel_buy(oid)
                    del self.pend[oid]
        if self._eod(t):
            if lots:
                if self.sg > 0:
                    ctx.sell_all()
                else:
                    for L in lots:
                        if L["limit"] != p:
                            ctx.limit_sell(L["id"], p)
            return
        if self.low is None:
            self.low = p
            return
        if p - self.low >= P["up"]:
            self.low = p
            if P["stop_min"] and t >= self.close - P["stop_min"] * 60:
                return
            if len(lots) + len(self.pend) >= ctx.max_lots or self._skip(ctx):
                return
            if P["fair"] and self.sg > 0:
                if all(L["buy"] != p for L in lots) and all(v[0] != p for v in self.pend.values()):
                    self.pend[ctx.limit_buy(p)] = (p, t)
            else:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p     # 시험대가 사 줄 값(같은 값 중복 확인에만 쓴다)
                if all(L["buy"] != b for L in lots):
                    lid = ctx.buy()
                    if lid is not None:
                        ctx.limit_sell(lid, b + P["g"])
        elif p < self.low:
            self.low = p

    def _eod(self, t):
        return self.p["eod_min"] and t >= self.close - self.p["eod_min"] * 60


def make(prm):
    return FairGrid(prm)
