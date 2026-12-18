"""시간대 버릇 ③: 마감 무렵의 쏠림(f7). 장 시작 시각(첫 체결 시각을 정시로 내림, 보통 09:00) 뒤 at초(기본 22200초 = 15:10)에
직전 lb초(기본 300초) 동안 th% 넘게 올랐으면 lots묶음을 시장가로 사서 장 끝(종가 단일가 − 1칸, 시험대의 장 끝 정리)까지 들고 간다.
out > 0이면 장 시작 뒤 out초(예: 22790 = 15:19:50)에 시장가로 판다. 한 칸이 첫 값의 max_tick% 넘는 종목은 쉰다.
결정에 쓰는 값: 지금까지의 체결 값과 시각뿐(ctx.day.secs[:i+1], ctx.day.lv[:i+1])."""
import bisect

PARAMS = {"at": 22200, "win": 0, "lb": 300, "th": 0.2, "lots": 100, "out": 0, "max_tick": 0.5}


class Late:
    def __init__(self, prm):
        self.__dict__.update(prm)

    def start(self, day):
        self.s0 = day.secs[0] - day.secs[0] % 3600
        self.off = 100.0 / day.lv[0] > self.max_tick
        self.done = False
        self.held = False

    def on(self, ctx):
        if self.off:
            return
        r = ctx.t - self.s0
        if self.held:
            if self.out and r >= self.out and ctx.lots():
                ctx.sell_all()
                self.held = False
            return
        if self.done or r < self.at:
            return
        if self.win <= 0 or r > self.at + self.win:
            self.done = True
        if r > self.at + max(self.win, 0) + 60:
            return
        secs = ctx.day.secs
        j = bisect.bisect_right(secs, ctx.t - self.lb, 0, ctx.i + 1) - 1
        if j < 0:
            return
        x = (ctx.p / ctx.day.lv[j] - 1) * 100
        if x >= self.th:
            for _ in range(self.lots):
                if ctx.buy() is None:
                    break
            self.held = True
            self.done = True


def make(prm):
    return Late(dict(PARAMS, **prm))
