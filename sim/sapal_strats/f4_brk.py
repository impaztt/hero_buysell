"""f4 돌파 타기(체결 흐름 · 직전 고점 돌파): 'W초 전 ~ L초 전'의 고점을 b% 넘게 뚫으면 n묶음을 한꺼번에 시장가로 사고,
산 뒤의 최고값에서 k%(적어도 kt칸) 내려오면 모두 판다(따라 올라가는 손절). 한 번에 한 자리만. 장 끝 정리는 시험대가 한다.
  W · L  고점을 보는 구간(지난 W초 중 마지막 L초는 뺀다)     b  돌파 폭 %
  k · kt  따라 올라가는 손절 %와 최소 칸     n  한 번에 사는 묶음 수     start · stop  새로 사는 시각(장 시작 뒤 분)
  flow  0이 아니면 직전 flow_w초 체결의 쏠림(값이 오른 체결 − 내린 체결, 틱 규칙, ÷ 사건 수)이 이 값 이상일 때만 산다
  cool  판 뒤 다시 사기까지 쉬는 초
결정에는 지금까지의 체결 값만 쓴다(ctx.p, ctx.t와 전략이 모아 둔 지난 값)."""
from collections import deque

PARAMS = {"W": 1800, "L": 60, "b": 0.3, "k": 1.0, "kt": 3, "n": 100, "start": 5, "stop": 330, "flow": 0.0, "flow_w": 30, "cool": 0}


class Brk:
    def __init__(self, prm):
        self.p = dict(PARAMS, **prm)

    def start(self, day):
        self.pend = deque()       # 아직 L초가 안 지난 (초, 값)
        self.mx = deque()         # L초가 지난 값의 단조 감소 deque(지난 W초)
        self.t0 = None
        self.top = None
        self.sg = 0
        self.prev = None
        self.fl = deque()
        self.fs = 0
        self.last_exit = -10**9

    def on(self, ctx):
        P = self.p
        t, p = ctx.t, ctx.p
        if self.t0 is None:
            self.t0 = t
        if self.prev is not None and p != self.prev:
            self.sg = 1 if p > self.prev else -1
        self.prev = p
        if P["flow"]:
            self.fl.append((t, self.sg)); self.fs += self.sg
            while self.fl and self.fl[0][0] <= t - P["flow_w"]:
                self.fs -= self.fl.popleft()[1]
        # 창 갱신: L초가 지난 값을 고점 구조로 옮긴다
        self.pend.append((t, p))
        while self.pend and self.pend[0][0] <= t - P["L"]:
            tt, pp = self.pend.popleft()
            while self.mx and self.mx[-1][1] <= pp:
                self.mx.pop()
            self.mx.append((tt, pp))
        while self.mx and self.mx[0][0] < t - P["W"]:
            self.mx.popleft()
        if ctx.lots():
            if self.top is None:
                self.top = p
            self.top = max(self.top, p)
            drop = max(self.top * P["k"] / 100, P["kt"])
            if p <= self.top - drop:
                ctx.sell_all()
                if not ctx.lots():
                    self.last_exit = t
                    self.top = None
            return
        if not self.mx or t - self.t0 < P["W"] * 0.5:
            return
        m = (t - self.t0) / 60
        if not (P["start"] <= m < P["stop"]) or t - self.last_exit < P["cool"]:
            return
        hiW = self.mx[0][1]
        if p >= hiW * (1 + P["b"] / 100) and p > hiW:
            if P["flow"] and self.fs / max(len(self.fl), 1) < P["flow"]:
                return
            for _ in range(P["n"]):
                if ctx.buy() is None:
                    break
            self.top = p


def make(prm):
    return Brk(prm)
