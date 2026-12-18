"""f4 올라갈 때마다 더 사고(처음 규칙의 신호), 함께 따라 올라가는 손절로 한꺼번에 판다 + 호가 한 칸을 덜 내는 주문.
처음 규칙은 산 묶음마다 +g칸에서 팔아 이긴 것은 작게 끊고 진 것은 장 끝까지 들고 간다. 이것은 반대로 진 것을 끊고 이긴 것을 둔다.
  up_pct  직전 저점에서 이만큼(%, 적어도 1칸) 오르면 step묶음을 산다(기준 저점은 그 자리로 옮긴다)
  k · kt  자리를 연 뒤의 최고값에서 k%(적어도 kt칸) 내려오면 모두 판다    cool  판 뒤 쉬는 초
  g       0이 아니면 묶음마다 +g%에 지정가 매도도 건다(처음 규칙처럼)
  start · stop  새로 사는 시각(장 시작 뒤 분)     tick_max  한 칸이 이 %보다 큰 종목은 하지 않는다(0이면 다 한다)
주문: 오른 체결 뒤에는 그 값에 지정가 매수(wait초), 내린 체결 뒤에는 시장가. 팔 때는 오른 체결 뒤 시장가, 내린 체결 뒤 그 값에 지정가(그 뒤 chase칸 더 내리면 시장가).
결정에는 지금까지의 체결 값만 쓴다."""

PARAMS = {"up_pct": 0.5, "step": 20, "k": 2.0, "kt": 3, "cool": 0, "g": 0.0, "start": 5, "stop": 330, "tick_max": 0.0, "wait": 30, "chase": 2}


class Pyr:
    def __init__(self, prm):
        self.p = dict(PARAMS, **prm)

    def start(self, day):
        self.low = None
        self.prev = None
        self.sg = 0
        self.t0 = None
        self.top = None
        self.orders = {}
        self.exiting = None
        self.last_exit = -10**9
        self.off = False

    def on(self, ctx):
        P = self.p
        p, t = ctx.p, ctx.t
        if self.t0 is None:
            self.t0 = t
            self.off = bool(P["tick_max"]) and 100.0 / p > P["tick_max"]
            self.upt = max(1, round(P["up_pct"] * p / 100))
            self.gt = max(1, round(P["g"] * p / 100)) if P["g"] else 0
        if self.off:
            return
        if self.prev is not None and p != self.prev:
            self.sg = 1 if p > self.prev else -1
        self.prev = p
        lots = ctx.lots()
        if self.orders:
            live = {o["id"] for o in ctx.orders()}
            for oid in list(self.orders):
                if oid not in live:
                    del self.orders[oid]
                elif t - self.orders[oid] >= P["wait"] or self.exiting is not None:
                    ctx.cancel_buy(oid)
                    del self.orders[oid]
        if self.gt and self.exiting is None:
            for L in lots:
                if L["limit"] is None:
                    ctx.limit_sell(L["id"], L["buy"] + self.gt)
        if lots or self.exiting is not None:
            if not lots:                       # 지정가로 다 팔렸다
                self.exiting, self.top, self.last_exit = None, None, t
            else:
                self.top = p if self.top is None else max(self.top, p)
                if self.exiting is None:
                    if p <= self.top - max(self.top * P["k"] / 100, P["kt"]):
                        for oid in list(self.orders):
                            ctx.cancel_buy(oid)
                        self.orders = {}
                        if self.sg > 0:
                            ctx.sell_all()
                        else:
                            self.exiting = p
                            for L in lots:
                                ctx.limit_sell(L["id"], p)
                elif p <= self.exiting - P["chase"]:
                    ctx.sell_all()
                if not ctx.lots():
                    self.exiting, self.top, self.last_exit = None, None, t
                if self.exiting is not None:
                    return
        if not ctx.lots() and not self.orders:
            self.top = None
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.upt:
            self.low = p
            m = (t - self.t0) / 60
            if not (P["start"] <= m < P["stop"]) or t - self.last_exit < P["cool"]:
                return
            room = ctx.max_lots - len(ctx.lots()) - len(self.orders)
            nb = min(P["step"], room)
            if nb <= 0:
                return
            if self.sg < 0:
                for _ in range(nb):
                    ctx.buy()
            else:
                for _ in range(nb):
                    self.orders[ctx.limit_buy(p)] = t
            if self.top is None:
                self.top = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Pyr(prm)
