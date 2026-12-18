"""f3_exit — 물린 묶음 다루기(빠져나오기). 사는 자리는 처음 규칙(직전 저점에서 up칸 오르면 한 묶음), 파는 규칙을 바꾼다.

칸 수는 unit="tick"이면 칸, unit="pct"이면 그날 첫 값의 %(칸으로 바꿔 적어도 1칸).
  g        익절(산 값 + g). 0이면 익절 주문 없음
  maxl     동시에 들고 있는 묶음 상한(시험대의 100보다 작게 두면 덜 산다. 손익의 분모는 그대로 100묶음)
  be_t     산 뒤 be_t초가 지나면 익절 주문을 '본전 + 수수료 + be_x칸'으로 내린다(0이면 안 함)
  lo_t     산 뒤 lo_t초가 지나면 익절 주문을 '산 값 + lo_off'(음수면 손해를 보고)로 내린다
  ts_t     산 뒤 ts_t초가 지나면 시장가로 판다(시간 손절)
  sl       산 값에서 sl만큼 내려가면 시장가로 판다(묶음 손절, 0이면 안 함)
  tr, tr_act  산 뒤 가장 높았던 값이 산 값 + tr_act를 넘은 묶음은 그 값에서 tr 내려오면 판다(따라 올라가는 손절)
  dstop    그날 평가 손익(정리 값 = 지금 값 − 1칸)이 −dstop% 아래면 모두 팔고 그날 멈춘다
  dtrail, dtrail_act  그날 평가 손익이 dtrail_act% 넘게 오른 뒤 꼭대기에서 dtrail%p 내려오면 모두 팔고 멈춘다
  ptake    그날 실현 손익이 ptake% 넘으면 새로 사지 않는다
  late     장 시작 late분 뒤부터 새로 사지 않는다.  flat  장 시작 flat분 뒤에 모두 판다(0이면 안 함)
  cool     손절 · 시간 손절 뒤 cool초 동안 사지 않는다
  entry    "up"(처음 규칙: 신호가 난 그 체결에서 산다) · "dip"(신호 뒤 arm_t초 안의 첫 내림 체결에서 산다 — 오른 체결 바로 뒤에 사면 한 칸 비싸게 사기 쉽다)
  mc_L, mc_X, mc_E, mc_cool  끝난 1분 종가로 직전 mc_L분 수익이 −mc_X% 아래이고 60분 효율(|순 움직임| ÷ 움직임 합)이 mc_E 이상이면
           물린 묶음(지금 값 − 1칸 < 산 값)을 시장가로 팔고 mc_cool분 사지 않는다(힘이 실린 내림은 15분쯤 더 가는 경향, 1분봉 1년)
  minsp    한 칸이 그날 첫 값의 minsp% 넘는 종목은 하지 않는다(사고팔 때마다 한 칸씩 잃는 비용이 익절보다 크다. 0이면 안 봄)
  nobuy    sim.sapal.NOBUY 이름 → 기준값(사지 않는 조건, 그 순간의 지표 ctx.feats())
결정에는 지금까지의 값(ctx.p, ctx.t, 들고 있는 묶음, 실현 손익)만 쓴다. ctx.day.hi는 시험대의 시장가 매수 값과 맞춰 같은 값 중복을 막는 데만 쓴다(base.py와 같다).
"""
import heapq
import math
from collections import deque

from sim import sapal as SP

PARAMS = {"up": 3, "g": 5, "unit": "tick", "maxl": 100, "be_t": 0, "be_x": 0, "lo_t": 0, "lo_off": 0, "ts_t": 0, "sl": 0, "tr": 0, "tr_act": 0,
          "dstop": 0, "dtrail": 0, "dtrail_act": 0, "ptake": 0, "late": 0, "flat": 0, "cool": 0, "nobuy": {}, "halt_keep": 0, "entry": "up", "arm_t": 5, "mc_L": 0, "mc_X": 1.0, "mc_E": 0.2, "mc_cool": 15, "minsp": 0}
FEE = SP.KR_FEE


class Exit:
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
        self.lv0 = day.lv[0]
        self.t0 = day.secs[0]
        self.up, self.g = self._k(P["up"]), self._k(P["g"])
        self.sl, self.tr, self.tr_act = self._k(P["sl"]), self._k(P["tr"]), self._k(P["tr_act"])
        self.lo_off = self._k(P["lo_off"])
        self.low = None
        self.halt = False
        self.peak = 0.0
        self.q_be, self.q_lo, self.q_ts = deque(), deque(), deque()
        self.heap = []
        self.trl = {}              # 묶음 id → 산 뒤 가장 높았던 값
        self.nl, self.sumb, self.ntr = 0, 0, 0
        self.m0 = day.secs[0] - day.secs[0] % 60
        self.cl, self.cur_m, self.last = [], 0, None
        self.cool_until = -1
        self.conds = [(SP.NOBUY[k][0], SP.NOBUY[k][1], v) for k, v in (P["nobuy"] or {}).items()]
        self.prev = None
        self.arm = None
        self.off = bool(P["minsp"]) and 100.0 / self.lv0 > P["minsp"]

    def _be(self, b):
        return b + max(1, math.ceil(2 * FEE * b)) + self.P["be_x"]

    def _stop_sell(self, ctx, lid):
        if lid in ctx._lots:
            ctx.sell(lid)
            if lid not in ctx._lots:
                if self.P["cool"]:
                    self.cool_until = ctx.t + self.P["cool"]
                self.trl.pop(lid, None)
                return True
        return False

    def on(self, ctx):
        if self.off:
            return
        P = self.P
        p, t = ctx.p, ctx.t
        lots = ctx._lots
        # 들고 있는 묶음의 산 값 합: 산 것은 살 때 더하고, 판 것은 사고판 기록(ctx.trades)이 늘 때 뺀다
        if len(ctx.trades) != self.ntr:
            for x in ctx.trades[self.ntr:]:
                self.sumb -= x[1]
            self.ntr = len(ctx.trades)
            if self.trl:
                for lid in list(self.trl):
                    if lid not in lots:
                        del self.trl[lid]
        self.nl = len(lots)
        # 끝난 1분의 종가(그 분 마지막 체결)
        m = (t - self.m0) // 60
        newmin = m != self.cur_m
        if newmin:
            while len(self.cl) < m:
                self.cl.append(self.last if self.last is not None else p)
            self.cur_m = m
        self.last = p
        cap = ctx.max_lots * self.lv0
        # 그날 손익(정리 값 기준)
        if P["dstop"] or P["dtrail"]:
            s = p - 1
            eq = (ctx.pnl + self.nl * s * (1 - FEE) - self.sumb) / cap * 100
            if eq > self.peak:
                self.peak = eq
            if not self.halt and ((P["dstop"] and eq <= -P["dstop"]) or (P["dtrail"] and self.peak >= P["dtrail_act"] and eq <= self.peak - P["dtrail"])):
                self.halt = True
        if self.halt and lots and not P["halt_keep"]:
            ctx.sell_all()
            return
        # 묶음마다 파는 규칙
        if lots:
            if P["be_t"]:
                q = self.q_be
                while q and t - q[0][0] >= P["be_t"]:
                    _, lid = q.popleft()
                    if lid in lots:
                        b = lots[lid][0]
                        nb = self._be(b)
                        if lots[lid][2] is None or lots[lid][2] > nb:
                            ctx.limit_sell(lid, nb)
            if P["lo_t"]:
                q = self.q_lo
                while q and t - q[0][0] >= P["lo_t"]:
                    _, lid = q.popleft()
                    if lid in lots:
                        b = lots[lid][0]
                        nb = b + self.lo_off
                        if lots[lid][2] is None or lots[lid][2] > nb:
                            ctx.limit_sell(lid, nb)
            if P["ts_t"]:
                q = self.q_ts
                while q and t - q[0][0] >= P["ts_t"]:
                    _, lid = q.popleft()
                    if lid in lots and lots[lid][4] != ctx.i:
                        self._stop_sell(ctx, lid)
            if self.sl:
                h = self.heap
                while h and -h[0][0] >= p:
                    _, lid = heapq.heappop(h)
                    if lid in lots:
                        if lots[lid][4] == ctx.i:
                            heapq.heappush(h, (-(lots[lid][0] - self.sl), lid))
                            break
                        self._stop_sell(ctx, lid)
            if self.tr and self.trl:
                for lid in list(self.trl):
                    mx = self.trl[lid]
                    if p > mx:
                        self.trl[lid] = p
                    elif lid in lots and mx >= lots[lid][0] + self.tr_act and p <= mx - self.tr and lots[lid][4] != ctx.i:
                        ctx.sell(lid)
                        if lid not in lots:
                            del self.trl[lid]
        # 힘이 꺾인 내림(직전 mc_L분 mc_X% 넘게 빠지고 60분 효율 > mc_E)이면 물린 묶음을 판다
        if P["mc_L"] and newmin and lots and len(self.cl) > max(P["mc_L"], 60):
            cl = self.cl
            r = (cl[-1] / cl[-1 - P["mc_L"]] - 1) * 100
            if r <= -P["mc_X"]:
                path = sum(abs(cl[j] - cl[j - 1]) for j in range(len(cl) - 60, len(cl)))
                er = abs(cl[-1] - cl[-61]) / path if path else 0.0
                if er >= P["mc_E"]:
                    for lid, L in list(lots.items()):
                        if p - 1 < L[0] and L[4] != ctx.i:
                            ctx.sell(lid)
                    self.cool_until = max(self.cool_until, t + P["mc_cool"] * 60)
        # 사는 자리(처음 규칙). entry="dip"이면 신호가 난 뒤 arm_t초 안의 첫 내림 체결에서 산다
        if self.low is None:
            self.low = self.prev = p
            return
        sig = False
        if p - self.low >= self.up:
            sig = True
            self.low = p
        elif p < self.low:
            self.low = p
        if P["entry"] == "up":
            go = sig
        else:
            if sig:
                self.arm = t
            go = self.arm is not None and p < self.prev and t - self.arm <= P["arm_t"]
            if go or (self.arm is not None and t - self.arm > P["arm_t"]):
                self.arm = None
        self.prev = p
        if go and not self.halt and len(lots) < min(P["maxl"], ctx.max_lots) and self._may_buy(ctx, t):
            b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
            if all(L[0] != b for L in lots.values()):
                lid = ctx.buy()
                if lid is not None:
                    self.sumb += lots[lid][0]
                    if self.g:
                        ctx.limit_sell(lid, lots[lid][0] + self.g)
                    if P["be_t"]:
                        self.q_be.append((t, lid))
                    if P["lo_t"]:
                        self.q_lo.append((t, lid))
                    if P["ts_t"]:
                        self.q_ts.append((t, lid))
                    if self.sl:
                        heapq.heappush(self.heap, (-(lots[lid][0] - self.sl), lid))
                    if self.tr:
                        self.trl[lid] = p

    def _may_buy(self, ctx, t):
        P = self.P
        if t < self.cool_until:
            return False
        tod = (t - self.t0) / 60
        if P["late"] and tod >= P["late"]:
            return False
        if P["ptake"] and ctx.pnl / (ctx.max_lots * self.lv0) * 100 >= P["ptake"]:
            return False
        if self.conds:
            f = ctx.feats()
            for fn, op, x in self.conds:
                if (f[fn] >= x) if op == ">=" else (f[fn] <= x):
                    return False
        return True


def make(prm):
    s = Exit(prm)
    if s.P["flat"]:
        return _Flat(s)
    return s


class _Flat:
    """flat분이 되면 모두 판다(그 뒤로는 사지 않는다)."""
    def __init__(self, s):
        self.s = s

    def start(self, day):
        self.s.start(day)

    def on(self, ctx):
        s = self.s
        if (ctx.t - s.t0) / 60 >= s.P["flat"]:
            s.halt = True
            if ctx._lots:
                ctx.sell_all()
            return
        s.on(ctx)
