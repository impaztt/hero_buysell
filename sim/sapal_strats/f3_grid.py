"""f3_grid — 지정가 격자 + 물린 묶음 다루기. 지금 값 아래 칸(step칸 간격, depth개)에 지정가 매수를 걸어 두고, 체결된 묶음은 산 값 + g에 지정가 매도.
물린 묶음 다루기는 f3_exit와 같은 이름: be_t · ts_t · sl · dstop · dtrail · late · flat · cool · maxl.
unit="pct"이면 step · g · sl을 그날 첫 값의 %로 받아 칸으로 바꾼다(적어도 1칸).
  step   격자 간격(칸)      depth  지금 값 아래로 몇 칸의 격자에 걸어 두나      g  익절(산 값 + g, 0이면 step)
  gap    지금 값과 가장 가까운 격자 사이를 적어도 gap칸 띄운다(기본 1)
  hyst   이미 걸어 둔 주문은 지금 격자에서 hyst칸(격자 간격 단위) 벗어날 때까지 그대로 둔다(자주 바꾸면 2초 뒤에야 살아나므로)
  minsp  한 칸이 그날 첫 값의 minsp% 넘는 종목은 하지 않는다(0이면 안 봄)
결정에는 지금까지의 체결값과 들고 있는 묶음만 쓴다.
"""
import heapq
import math
from collections import deque

from sim import sapal as SP

PARAMS = {"step": 1, "depth": 3, "g": 0, "gap": 1, "unit": "tick", "maxl": 100, "be_t": 0, "be_x": 0, "ts_t": 0, "sl": 0,
          "dstop": 0, "dtrail": 0, "dtrail_act": 0, "late": 0, "flat": 0, "cool": 0, "minsp": 0, "nobuy": {}, "hyst": 2}
FEE = SP.KR_FEE


class Grid:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def _k(self, x):
        if not x:
            return 0
        if self.P["unit"] == "pct":
            return max(1, round(abs(x) / 100 * self.lv0)) * (1 if x > 0 else -1)
        return int(x)

    def start(self, day):
        P = self.P
        self.lv0, self.t0 = day.lv[0], day.secs[0]
        self.step = max(1, self._k(P["step"]))
        self.g = self._k(P["g"]) or self.step
        self.sl = self._k(P["sl"])
        self.off = bool(P["minsp"]) and 100.0 / self.lv0 > P["minsp"]
        self.halt = self.off
        self.peak = 0.0
        self.ords = {}             # 격자 값 → 주문 id
        self.held = {}             # 격자 값 → 묶음 수(같은 값에 하나)
        self.q_be, self.q_ts = deque(), deque()
        self.heap = []
        self.nl, self.sumb = -1, 0
        self.known = set()
        self.cool_until = -1
        self.conds = [(SP.NOBUY[k][0], SP.NOBUY[k][1], v) for k, v in (P["nobuy"] or {}).items()]

    def _be(self, b):
        return b + max(1, math.ceil(2 * FEE * b)) + self.P["be_x"]

    def _cancel_all(self, ctx):
        for L, oid in list(self.ords.items()):
            ctx.cancel_buy(oid)
        self.ords.clear()

    def on(self, ctx):
        P = self.P
        p, t = ctx.p, ctx.t
        lots = ctx._lots
        if self.off:
            return
        # 새로 체결된 지정가 매수 → 익절 주문, 다루기 목록
        if len(lots) != self.nl or len(self.known) != len(lots):
            for lid, L in lots.items():
                if lid not in self.known:
                    self.known.add(lid)
                    b = L[0]
                    self.ords.pop(b, None)
                    ctx.limit_sell(lid, b + self.g)
                    if P["be_t"]:
                        self.q_be.append((t, lid))
                    if P["ts_t"]:
                        self.q_ts.append((t, lid))
                    if self.sl:
                        heapq.heappush(self.heap, (-(b - self.sl), lid))
            self.known &= set(lots)
            self.nl = len(lots)
            self.sumb = sum(L[0] for L in lots.values())
        cap = ctx.max_lots * self.lv0
        if P["dstop"] or P["dtrail"]:
            eq = (ctx.pnl + self.nl * (p - 1) * (1 - FEE) - self.sumb) / cap * 100
            if eq > self.peak:
                self.peak = eq
            if not self.halt and ((P["dstop"] and eq <= -P["dstop"]) or (P["dtrail"] and self.peak >= P["dtrail_act"] and eq <= self.peak - P["dtrail"])):
                self.halt = True
        tod = (t - self.t0) / 60
        if P["flat"] and tod >= P["flat"]:
            self.halt = True
        if self.halt:
            if self.ords:
                self._cancel_all(ctx)
            if lots:
                ctx.sell_all()
            return
        if lots:
            if P["be_t"]:
                q = self.q_be
                while q and t - q[0][0] >= P["be_t"]:
                    _, lid = q.popleft()
                    if lid in lots:
                        nb = self._be(lots[lid][0])
                        if lots[lid][2] is None or lots[lid][2] > nb:
                            ctx.limit_sell(lid, nb)
            if P["ts_t"]:
                q = self.q_ts
                while q and t - q[0][0] >= P["ts_t"]:
                    _, lid = q.popleft()
                    if lid in lots and lots[lid][4] != ctx.i:
                        ctx.sell(lid)
                        if lid not in lots and P["cool"]:
                            self.cool_until = t + P["cool"]
            if self.sl:
                h = self.heap
                while h and -h[0][0] >= p:
                    _, lid = heapq.heappop(h)
                    if lid in lots:
                        ctx.sell(lid)
                        if lid not in lots and P["cool"]:
                            self.cool_until = t + P["cool"]
        # 격자 주문 맞추기
        buying = not (P["late"] and tod >= P["late"]) and t >= self.cool_until
        if buying and self.conds:
            f = ctx.feats()
            for fn, op, x in self.conds:
                if (f[fn] >= x) if op == ">=" else (f[fn] <= x):
                    buying = False
                    break
        want = set()
        if buying and len(lots) < min(P["maxl"], ctx.max_lots):
            top = p - P["gap"]
            top -= top % self.step
            held_px = {L[0] for L in lots.values()}
            for k in range(P["depth"]):
                L = top - k * self.step
                if L not in held_px:
                    want.add(L)
        lo_keep = (p - P["gap"]) - (P["depth"] - 1 + P["hyst"]) * self.step
        for L in list(self.ords):
            if L not in want and (not want or L < lo_keep or L > p + P["hyst"] * self.step):
                ctx.cancel_buy(self.ords.pop(L))
        for L in want:
            if L not in self.ords:
                self.ords[L] = ctx.limit_buy(L)


def make(prm):
    return Grid(prm)
