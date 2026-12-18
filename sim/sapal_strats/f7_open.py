"""시간대 버릇 ①: 장 시작 직후의 쏠림(f7). 첫 체결(시가 단일가) 뒤 k초가 지났을 때 시가보다 th% 넘게 올라 있으면
한 번에 lots묶음을 시장가로 사고 hold초 뒤 시장가로 판다(익절 tp% · 손절 sl%를 넣으면 그 값에 지정가 / 시장가).
mode = "rev"이면 거꾸로: 시가보다 th% 넘게 내려 있으면 산다(되돌림).
한 칸이 그날 첫 값의 max_tick% 넘는 종목(호가 칸이 너무 커서 사고팔기 비용이 큰 종목)은 하지 않는다.
결정에 쓰는 값: 지금까지의 체결 값과 시각(ctx.p, ctx.t, ctx.day.lv[0]=그날 첫 체결, ctx.day.secs[0]=첫 체결 시각)뿐."""
PARAMS = {"k": 30, "win": 0, "th": 1.0, "mode": "mom", "hold": 1800, "lots": 100, "tp": 0.0, "sl": 0.0, "max_tick": 0.5}


class Open:
    def __init__(self, prm):
        self.k, self.win, self.th, self.mode = prm["k"], prm["win"], prm["th"], prm["mode"]
        self.hold, self.lots, self.tp, self.sl, self.max_tick = prm["hold"], prm["lots"], prm["tp"], prm["sl"], prm["max_tick"]

    def start(self, day):
        self.t0 = day.secs[0]
        self.o = day.lv[0]
        self.off = 100.0 / day.lv[0] > self.max_tick       # 한 칸이 첫 값의 max_tick% 넘으면 쉰다
        self.done = False
        self.t_in = None
        self.ids = []

    def on(self, ctx):
        if self.off:
            return
        r = ctx.t - self.t0
        if not self.done:
            if r < self.k:
                return
            if r > self.k + self.win and self.win > 0:
                self.done = True
                return
            x = (ctx.p / self.o - 1) * 100
            hit = (x >= self.th) if self.mode == "mom" else (x <= -self.th)
            if self.win <= 0:
                self.done = True                              # k초가 지난 첫 체결에서 한 번만 본다
            if hit:
                self.done = True
                self.t_in = ctx.t
                for _ in range(self.lots):
                    lid = ctx.buy()
                    if lid is None:
                        break
                    self.ids.append(lid)
                if self.tp > 0 and self.ids:
                    b = ctx.lots()[0]["buy"]
                    for lid in self.ids:
                        ctx.limit_sell(lid, b + max(1, round(b * self.tp / 100)))
            return
        if self.t_in is None or not ctx.lots():
            return
        if ctx.t - self.t_in >= self.hold:
            ctx.sell_all()
            return
        if self.sl > 0:
            b = ctx.lots()[0]["buy"]
            if (ctx.p / b - 1) * 100 <= -self.sl:
                ctx.sell_all()


def make(prm):
    return Open(dict(PARAMS, **prm))
