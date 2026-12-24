"""사용자 제안(2026-12-22): 흐름이 확실히 왔을 때 비중을 키우고, 하락이 시작되거나 하락 중일 때는 사지 않는다. 처음 규칙 바탕.

처음 규칙: 체결가가 직전 저점에서 up칸 오르면 한 묶음 사고 산 값 + g칸에 지정가 매도(같은 값에는 한 묶음).
더하는 판단(모두 그 순간까지의 값만, ctx.feats() = sim.sapal.Feats.at)
  하락 중이면 안 삼(down)
    "none"       거르지 않음
    "vwap_macd"  지금 값이 그날 평균가 아래이고 1분 MACD 히스토그램이 0 아래(내리는 흐름)
    "ret30"      30분 전 값보다 d% 넘게 빠져 있음(하락이 시작됨)
    "hi_gap"     그날 지금까지의 고점에서 d% 넘게 내려와 있음
    "both"       vwap_macd 또는 ret30
  흐름이 확실하면 더 삼: 평균가 위 + MACD 히스토그램 0 위 + 30분 전보다 u% 넘게 오름 → 그 신호에 k묶음(같은 값에 k묶음까지), 익절 g_up칸
"""
PARAMS = {"up": 3, "g": 5, "down": "none", "d": 1.0, "u": 0.5, "k": 1, "g_up": 5}


class Trend:
    def __init__(self, prm):
        self.p = prm

    def start(self, day):
        self.low = None

    def falling(self, f):
        m, d = self.p["down"], self.p["d"]
        a = f["vwap"] < 0 and f["macd"] < 0
        b = f["ret30"] <= -d
        return {"none": False, "vwap_macd": a, "ret30": b, "hi_gap": f["hi_gap"] >= d, "both": a or b}[m]

    def strong(self, f):
        return f["vwap"] > 0 and f["macd"] > 0 and f["ret30"] >= self.p["u"]

    def on(self, ctx):
        p = ctx.p
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.p["up"]:
            f = ctx.feats()
            if not self.falling(f):
                big = self.p["k"] > 1 and self.strong(f)
                n, g = (self.p["k"], self.p["g_up"]) if big else (1, self.p["g"])
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                have = sum(1 for L in ctx.lots() if L["buy"] == b)
                for _ in range(n - have):
                    if len(ctx.lots()) >= ctx.max_lots:
                        break
                    lid = ctx.buy()
                    if lid is None:
                        break
                    ctx.limit_sell(lid, b + g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Trend(prm)
