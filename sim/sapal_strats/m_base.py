"""1분봉 시험대(sim/sapal_min.py)용 처음 규칙과 고정 RSI 판(§4-51 h6_user의 1분봉 판): 저점에서 up칸 반등한 분에 사고 + g칸 지정가.
rsi_max < 100이면 그 분 RSI14(와일더, 지금 분 종가 포함) ≤ rsi_max일 때만, vola_min > 0이면 직전 10분 (고 − 저) ÷ 종가 평균(%) ≥ vola_min일 때만 산다."""
PARAMS = {"up": 3, "g": 5, "rsi_max": 100.0, "vola_min": 0.0}


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.low, self.ag, self.al, self.prev, self.rg, self.held = None, None, None, None, [], set()

    def on_bar(self, ctx):
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                x, y = max(ch, 0), max(-ch, 0)
            else:
                x, y = (self.ag * 13 + max(ch, 0)) / 14, (self.al * 13 + max(-ch, 0)) / 14
            rsi = 100.0 if y == 0 else 100 - 100 / (1 + x / y)
        else:
            rsi = 50.0
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        held = {L["buy"] for L in ctx.lots()}
        if c - self.low >= self.p["up"] * t and m >= 1:
            if rsi <= self.p["rsi_max"] and vola >= self.p["vola_min"] and (c + t) not in held:
                lid = ctx.buy()
                if lid is not None:
                    ctx.limit_sell(lid, c + t + self.p["g"] * t)
            self.low = c
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                self.ag, self.al = max(ch, 0), max(-ch, 0)
            else:
                self.ag, self.al = (self.ag * 13 + max(ch, 0)) / 14, (self.al * 13 + max(-ch, 0)) / 14
        self.prev = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(p)
