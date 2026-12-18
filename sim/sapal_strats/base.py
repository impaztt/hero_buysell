"""처음 규칙(signal_sim.run과 같다): 체결가가 직전 저점에서 up칸 오르면 한 묶음 사고, 산 값 + g칸에 지정가 매도. 같은 값에는 한 묶음."""
PARAMS = {"up": 3, "g": 5}


class Base:
    def __init__(self, prm):
        self.up, self.g = prm["up"], prm["g"]

    def start(self, day):
        self.low = None

    def on(self, ctx):
        p = ctx.p
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.up:
            if len(ctx.lots()) < ctx.max_lots:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                if all(L["buy"] != b for L in ctx.lots()):
                    lid = ctx.buy()
                    ctx.limit_sell(lid, b + self.g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Base(prm)
