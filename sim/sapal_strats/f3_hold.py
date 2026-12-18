"""f3_hold — 비교용: 장 시작 buy_at분 뒤에 n묶음을 시장가로 사서 sell_at분(0이면 장 끝 정리)에 판다. 사팔사팔이 아니라 그 시간대의 흐름(드리프트)이 얼마인지 재는 막대.
side=1이면 모든 종목, side=-1이면 인버스(sim.sapal.KR의 배수 < 0)만, side=2이면 레버리지(배수 > 0)만 한다(나머지는 거래 없음).
"""
from sim import sapal as SP

PARAMS = {"buy_at": 0.5, "sell_at": 0, "n": 100, "side": 1}


class Hold:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        P = self.P
        lev = SP.KR.get(day.code, ("", 1))[1]
        self.on_ = P["side"] == 1 or (P["side"] == -1 and lev < 0) or (P["side"] == 2 and lev > 0)
        self.t0 = day.secs[0]
        self.done = False

    def on(self, ctx):
        if not self.on_:
            return
        tod = (ctx.t - self.t0) / 60
        P = self.P
        if not self.done and tod >= P["buy_at"]:
            for _ in range(P["n"]):
                ctx.buy()
            self.done = True
        elif P["sell_at"] and tod >= P["sell_at"] and ctx._lots:
            ctx.sell_all()


def make(prm):
    return Hold(prm)
