"""시간대 버릇 묶음(f7): 하루를 정해진 시각의 '쏠림 타기' 몇 개로 짠다. 각 다리(leg)는
  at    결정 시각(초). base="open"이면 첫 체결(시가 단일가) 뒤, "clock"이면 장 시작 정시(09:00, 수능일 10:00) 뒤
  ref   "open"이면 시가 대비, 숫자면 그 초 전 체결 값 대비 등락 x(%)를 본다
  th    x ≥ th면 산다(mode "mom") / x ≤ −th면 산다(mode "rev")
  hold  산 뒤 몇 초에 시장가로 판다(0이면 장 끝 정리 = 종가 단일가 − 1칸)
  dir   "long"이면 지수를 사는 종목(레버리지 · 1배, sim.sapal.KR의 배수 > 0)에만, "any"면 모든 종목에. 마감 무렵의 오름은
        지수 쪽의 버릇이라(1분봉 1년: 15:10 → 종가 지수 +0.07 ~ +0.12%, 여섯 종목 모두 같은 쪽) 인버스에는 거꾸로 든다.
한 번에 lots묶음을 시장가로 사고, 다리는 차례로 한 번씩만. 앞 다리를 들고 있는 동안 뒤 다리 시각이 오면 그 다리는 건너뛴다.
한 칸이 그날 첫 값의 max_tick% 넘는 종목은 쉰다(호가 칸이 커서 한 번 사고팔기에 1.6% 넘게 드는 종목).
결정에 쓰는 값: 지금까지의 체결 값과 시각(ctx.day.secs[:i+1], ctx.day.lv[:i+1])뿐."""
import bisect

from sim import sapal as SP

OPEN = {"at": 30, "base": "open", "ref": "open", "th": 1.0, "mode": "mom", "hold": 1800, "dir": "any"}
LATE = {"at": 22200, "base": "clock", "ref": 300, "th": 0.2, "mode": "mom", "hold": 0, "dir": "long"}
PARAMS = {"legs": [OPEN, LATE], "lots": 100, "max_tick": 0.5}


class Tod:
    def __init__(self, prm):
        self.legs = [dict(L) for L in prm["legs"]]
        self.lots, self.max_tick = prm["lots"], prm["max_tick"]

    def start(self, day):
        self.f0 = day.secs[0]
        self.c0 = day.secs[0] - day.secs[0] % 3600
        self.off = 100.0 / day.lv[0] > self.max_tick
        self.long = SP.KR.get(day.code, ("", 1))[1] > 0
        self.k = 0                 # 다음에 볼 다리
        self.exit_at = None        # 들고 있는 다리의 파는 시각(None = 안 들고 있음, 0 = 장 끝)

    def _rel(self, L, t):
        return t - (self.f0 if L["base"] == "open" else self.c0)

    def on(self, ctx):
        if self.off:
            return
        t = ctx.t
        if self.exit_at is not None:
            if self.exit_at and t >= self.exit_at and ctx.lots():
                ctx.sell_all()
                self.exit_at = None
            elif not ctx.lots():
                self.exit_at = None
        while self.k < len(self.legs):
            L = self.legs[self.k]
            r = self._rel(L, t)
            if r < L["at"]:
                return
            self.k += 1
            if r > L["at"] + 120 or self.exit_at is not None:   # 늦게 왔거나(체결이 없었음) 들고 있으면 건너뛴다
                continue
            if L.get("dir", "any") == "long" and not self.long:
                continue
            if L["ref"] == "open":
                base = ctx.day.lv[0]
            else:
                j = bisect.bisect_right(ctx.day.secs, t - L["ref"], 0, ctx.i + 1) - 1
                if j < 0:
                    continue
                base = ctx.day.lv[j]
            x = (ctx.p / base - 1) * 100
            if (x >= L["th"]) if L["mode"] == "mom" else (x <= -L["th"]):
                n = 0
                for _ in range(self.lots):
                    if ctx.buy() is None:
                        break
                    n += 1
                if n:
                    self.exit_at = (t + L["hold"]) if L["hold"] else 0
            return


def make(prm):
    return Tod(dict(PARAMS, **prm))
