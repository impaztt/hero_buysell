"""f4 돌파 타기 + 호가 한 칸을 덜 내는 주문(체결 흐름).
사기: 'W초 전 ~ L초 전'의 고점을 b% 넘게 뚫으면 n묶음.
  · 지금 체결이 내린 체결(매도호가 쪽이 아니라 매수호가 쪽에 찍힘)이면 시장가(= 대개 매도호가에 삼).
  · 오른 체결이면 지금 값에 지정가 매수(다음에 그 아래 체결이 찍히면 체결 = 매도호가에 삼). buy_wait초 안에 안 되면 거둔다.
팔기: 산 뒤 최고값에서 k%(적어도 kt칸) 내려오면.
  · 지금 체결이 오른 체결이면 시장가(= 대개 매수호가에 팜).
  · 내린 체결이면 지금 값에 지정가 매도(그 위 체결이 찍히면 체결). 그 뒤 sell_chase칸 더 내려오면 시장가.
eod_min: 0이 아니면 장 끝 이 분 전부터 새로 사지 않고 위의 팔기 방법으로 정리한다(장 끝 시각은 달력: 10시에 여는 날 16:20, 아니면 15:20).
tick_max: 한 칸이 그날 첫 값의 이 %보다 큰 종목은 하지 않는다(0이면 다 한다. 한 칸이 크면 사고팔 때 내는 값이 너무 크다).
결정에는 지금까지의 체결 값만 쓴다."""
from collections import deque

PARAMS = {"W": 1800, "L": 60, "b": 0.6, "k": 4.0, "kt": 3, "n": 100, "start": 5, "stop": 330, "cool": 0,
          "buy_wait": 30, "sell_chase": 2, "fair": 1, "tick_max": 0.5, "eod_min": 0}


class Brk2:
    def __init__(self, prm):
        self.p = dict(PARAMS, **prm)

    def start(self, day):
        self.pend = deque()
        self.mx = deque()
        self.t0 = None
        self.top = None
        self.sg = 0
        self.prev = None
        self.last_exit = -10**9
        self.orders = []          # (주문 id, 건 초)
        self.exiting = None       # 지정가로 파는 중이면 그 값

    def _window(self, t, p):
        P = self.p
        self.pend.append((t, p))
        while self.pend and self.pend[0][0] <= t - P["L"]:
            tt, pp = self.pend.popleft()
            while self.mx and self.mx[-1][1] <= pp:
                self.mx.pop()
            self.mx.append((tt, pp))
        while self.mx and self.mx[0][0] < t - P["W"]:
            self.mx.popleft()

    def on(self, ctx):
        P = self.p
        t, p = ctx.t, ctx.p
        if self.t0 is None:
            self.t0 = t
            self.off = bool(P["tick_max"]) and 100.0 / p > P["tick_max"]
            self.close = 16 * 3600 + 20 * 60 if t >= 10 * 3600 else 15 * 3600 + 20 * 60
        if self.off:
            return
        if self.prev is not None and p != self.prev:
            self.sg = 1 if p > self.prev else -1
        self.prev = p
        self._window(t, p)
        lots = ctx.lots()
        eod = bool(P["eod_min"]) and t >= self.close - P["eod_min"] * 60
        # 걸어 둔 매수 정리
        if self.orders:
            live = {o["id"] for o in ctx.orders()}
            self.orders = [(oid, tt) for oid, tt in self.orders if oid in live]
            if self.orders and (t - self.orders[0][1] >= P["buy_wait"] or self.exiting is not None or eod):
                for oid, _ in self.orders:
                    ctx.cancel_buy(oid)
                self.orders = []
        if lots:
            if self.top is None:
                self.top = p
            if self.exiting is None:
                self.top = max(self.top, p)
                drop = max(self.top * P["k"] / 100, P["kt"])
                if p <= self.top - drop or eod:
                    for oid, _ in self.orders:
                        ctx.cancel_buy(oid)
                    self.orders = []
                    if not P["fair"] or self.sg > 0:
                        ctx.sell_all()
                    else:
                        self.exiting = p
                        for L in lots:
                            ctx.limit_sell(L["id"], p)
            elif p <= self.exiting - P["sell_chase"]:
                ctx.sell_all()
            if not ctx.lots():
                self.last_exit = t
                self.top = None
                self.exiting = None
            return
        if self.exiting is not None:          # 지정가로 다 팔렸다
            self.exiting = None
            self.top = None
            self.last_exit = t
        if self.orders or eod:
            return
        if not self.mx or t - self.t0 < P["W"] * 0.5:
            return
        m = (t - self.t0) / 60
        if not (P["start"] <= m < P["stop"]) or t - self.last_exit < P["cool"]:
            return
        hiW = self.mx[0][1]
        if p >= hiW * (1 + P["b"] / 100) and p > hiW:
            if not P["fair"] or self.sg < 0:
                for _ in range(P["n"]):
                    if ctx.buy() is None:
                        break
            else:
                self.orders = [(ctx.limit_buy(p), t) for _ in range(P["n"])]
            self.top = p


def make(prm):
    return Brk2(prm)
