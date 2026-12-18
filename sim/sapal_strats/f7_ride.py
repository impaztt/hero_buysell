"""시간대 버릇 ②: 정한 시간대 안에서만 사팔사팔(f7). 첫 체결 뒤 k초에 시가 대비 등락 x를 보고,
mode="mom"이면 x ≥ th, "rev"이면 x ≤ −th, "any"면 언제나 그 시간대 [k, k+W]초 동안 처음 규칙(직전 저점에서 up칸 오르면 사고
산 값 + g칸에 지정가 매도)을 돌린다. 신호 한 번에 per묶음, 최대 maxl묶음. 시간대가 끝나면 남은 묶음을 시장가로 판다(eod=1이면 장 끝까지 둔다).
g_pct > 0이면 익절을 칸 대신 산 값의 %로(적어도 1칸). 한 칸이 그날 첫 값의 max_tick% 넘는 종목은 쉰다."""
PARAMS = {"k": 60, "W": 1800, "th": 1.0, "mode": "mom", "up": 3, "g": 5, "g_pct": 0.0, "per": 1, "maxl": 100, "eod": 0, "max_tick": 0.5}


class Ride:
    def __init__(self, prm):
        self.__dict__.update(prm)

    def start(self, day):
        self.t0, self.o = day.secs[0], day.lv[0]
        self.off = 100.0 / day.lv[0] > self.max_tick
        self.state = 0          # 0 = 아직 k초 전, 1 = 시간대 안, 2 = 끝
        self.low = None

    def on(self, ctx):
        if self.off or self.state == 2:
            return
        r = ctx.t - self.t0
        p = ctx.p
        if self.state == 0:
            if r < self.k:
                return
            x = (p / self.o - 1) * 100
            ok = self.mode == "any" or (x >= self.th if self.mode == "mom" else x <= -self.th)
            if not ok:
                self.state = 2
                return
            self.state = 1
            self.low = p
        if r > self.k + self.W:
            if not self.eod:
                ctx.sell_all()
            self.state = 2
            return
        if p - self.low >= self.up:
            lots = ctx.lots()
            if len(lots) < self.maxl:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p     # base.py와 같은 값 중복 확인용(결정에는 안 씀)
                if all(L["buy"] != b for L in lots):
                    g = max(1, round(b * self.g_pct / 100)) if self.g_pct > 0 else self.g
                    for _ in range(self.per):
                        lid = ctx.buy()
                        if lid is None:
                            break
                        ctx.limit_sell(lid, b + g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Ride(dict(PARAMS, **prm))
