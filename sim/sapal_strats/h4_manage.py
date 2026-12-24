"""h4_manage — 물린 묶음 처리와 파는 법(사팔사팔 팀 2, 역할 r4). 사는 자리는 처음 규칙(직전 저점에서 up칸 오르면 한 묶음, 같은 값에는 한 묶음).

사는 쪽(선택)
  nb_hg      그날 지금까지의 고점에서 nb_hg% 넘게 내려와 있으면 사지 않음(§4-51 g1_trend 'hi_gap' 1등). 0이면 안 봄
  nobuy      sim.sapal.NOBUY 이름 → 기준값(그 순간의 지표 ctx.feats())
  maxl       동시에 들고 있는 묶음 상한(손익의 분모는 그대로 100묶음)
  late       장 시작 late분 뒤부터 새로 사지 않음(0이면 안 봄)
파는 쪽
  g          익절 칸(산 값 + g). g_unit="pct"이면 그날 첫 값의 %(적어도 1칸)
  inv_n, g_inv   들고 있는 묶음이 inv_n개 이상일 때 새로 사는 묶음의 익절을 g_inv칸으로(0이면 안 함)
  cut_t, cut_y   산 뒤 cut_t초가 지났고 지금 값 − 1칸이 산 값 − cut_y%보다 낮으면 시장가로 판다(묶음 늦은 손절. cut_y 0이면 시간만)
  cut_lim    1이면 손절을 시장가 대신 '지금 값'에 지정가로 건다(다음 체결이 그 위로 찍히면 판다. cut_lim_x칸 더 내려가면 시장가)
  be_t, be_x 산 뒤 be_t초가 지나면 익절 주문을 '본전(산 값 + 수수료) + be_x칸'으로 내린다
  cool       손절(cut · 국면 정리) 뒤 cool초 동안 사지 않음
  rf_d       국면 정리: 그날 고점에서 rf_d% 넘게 내려오면 물린 묶음(지금 값 − 1칸 < 산 값)을 모두 판다. rf_all 1이면 이익인 것도
             정리한 뒤에는 rf_back: 그날 고점에서 rf_back% 안으로 돌아오거나 rf_cool초가 지날 때까지 사지 않는다(rf_back 0이면 시간만)
  vw_d       국면 정리 2: 지금 값이 그날 평균가(끝난 분까지)보다 vw_d% 넘게 아래이면 물린 묶음을 판다(0이면 안 봄). 정리한 뒤 평균가 위로 올 때까지 사지 않음
  bk_n, bk_x 들고 있는 묶음이 bk_n개 이상이면, 익절 값이 '든 묶음 평균 본전 + bk_x칸'보다 높은 묶음의 지정가 매도를 그 값으로 내린다(한꺼번에 빠져나오기)
  flat       장 시작 flat분 뒤에 모두 팔고 그날 멈춤(0이면 안 함)
  g2_t, g2   장 시작 g2_t분 뒤에 사는 묶음은 익절 g2(g_unit 단위, 0이면 안 함)
  sq_t, sq_x 장 시작 sq_t분 뒤에는 든 묶음의 지정가 매도를 '지금 값 + sq_x칸'까지 내린다(반등에 팔아 장 끝까지 들지 않기, 0이면 안 함)
  tr, tr_act 산 뒤 가장 높았던 값이 산 값 + tr_act%를 넘은 묶음은 그 값에서 tr% 내려오면 시장가로 판다(따라 올라가는 손절, 0이면 안 함).
             g 0이면 익절 지정가 없이 이것만으로 판다(이긴 것을 길게 들기)
하루 단위
  lock       그날 평가 손익(정리 값 = 지금 값 − 1칸, 수수료 뺌)이 lock% 이상이면 모두 팔고 멈춤(0이면 안 함)
  dstop      그날 평가 손익이 −dstop% 아래면 모두 팔고 멈춤(0이면 안 함)
  ltrail     lock에 닿은 뒤 바로 팔지 않고, 그 뒤 평가 손익의 꼭대기에서 ltrail%p 내려오면 판다(0이면 lock에서 바로)
번 돈으로만 늘리기
  hm_n0, hm_step   들고 있을 수 있는 묶음 = hm_n0 + (그날 평가 이익 ÷ hm_step%)의 정수 부분(평가 손익 0 아래면 hm_n0). 0이면 안 씀(maxl만)
결정에는 지금까지의 값만 쓴다. ctx.day.hi는 시험대의 시장가 매수 값과 맞춰 같은 값 중복을 막는 데만 쓴다(base.py와 같다).
"""
import heapq
import math
from collections import deque

from sim import sapal as SP

PARAMS = {"up": 3, "g": 5, "g_unit": "tick", "nb_hg": 0, "nobuy": {}, "maxl": 100, "late": 0,
          "inv_n": 0, "g_inv": 1, "cut_t": 0, "cut_y": 0, "cut_lim": 0, "cut_lim_x": 2, "be_t": 0, "be_x": 0, "cool": 0,
          "rf_d": 0, "rf_all": 0, "rf_back": 0, "rf_cool": 0, "vw_d": 0, "bk_n": 0, "bk_x": 0, "flat": 0,
          "lock": 0, "dstop": 0, "ltrail": 0, "g2_t": 0, "g2": 0, "sq_t": 0, "sq_x": 0, "tr": 0, "tr_act": 0, "hm_n0": 0, "hm_step": 0.05}
FEE = SP.KR_FEE


class Manage:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        P = self.P
        self.lv0 = day.lv[0]
        self.t0 = day.secs[0]
        self.g = (max(1, round(P["g"] / 100 * self.lv0)) if P["g_unit"] == "pct" else int(P["g"])) if P["g"] else 0
        self.g_inv = max(1, round(P["g_inv"] / 100 * self.lv0)) if P["g_unit"] == "pct" else int(P["g_inv"])
        self.g2 = (max(1, round(P["g2"] / 100 * self.lv0)) if P["g_unit"] == "pct" else int(P["g2"])) if P["g2"] else 0
        self.tr = max(1, round(P["tr"] / 100 * self.lv0)) if P["tr"] else 0
        self.tr_act = round(P["tr_act"] / 100 * self.lv0) if P["tr"] else 0
        self.trl = {}              # 묶음 id → [산 값, 산 뒤 가장 높았던 값]
        self.sq_done = -1
        self.eq = 0.0
        self.low = None
        self.hi = None
        self.halt = False
        self.sumb, self.ntr = 0, 0
        self.q_cut, self.q_be = deque(), deque()
        self.heap = []
        self.cool_until = -1
        self.rf_block = False
        self.rf_until = -1
        self.vw_block = False
        self.peak = None
        self.cutting = {}          # 지정가로 손절 중인 묶음 id → 건 값
        self.bk_dirty = False
        self.conds = [(SP.NOBUY[k][0], SP.NOBUY[k][1], v) for k, v in (P["nobuy"] or {}).items()]
        self.need_vw = bool(P["vw_d"])
        if self.need_vw:
            F = day.F
            self.cvw, self.ft0 = F.cvw, F.t0

    # 들고 있는 묶음의 산 값 합: 살 때 더하고, 사고판 기록이 늘면 뺀다
    def _sync(self, ctx):
        if len(ctx.trades) != self.ntr:
            for x in ctx.trades[self.ntr:]:
                self.sumb -= x[1]
            self.ntr = len(ctx.trades)
            self.bk_dirty = True
            if self.cutting:
                for lid in list(self.cutting):
                    if lid not in ctx._lots:
                        del self.cutting[lid]

    def _mkt(self, ctx, lid):
        L = ctx._lots.get(lid)
        if L is not None and L[4] != ctx.i:
            ctx.sell(lid)

    def _dump(self, ctx, only_under):
        p = ctx.p
        for lid, L in list(ctx._lots.items()):
            if only_under and p - 1 >= L[0]:
                continue
            self._mkt(ctx, lid)

    def on(self, ctx):
        P = self.P
        p, t = ctx.p, ctx.t
        lots = ctx._lots
        self._sync(ctx)
        if self.hi is None or p > self.hi:
            self.hi = p
        if self.halt:
            if lots:
                ctx.sell_all()
                self._sync(ctx)
            return
        tod = (t - self.t0) / 60
        if P["flat"] and tod >= P["flat"]:
            self.halt = True
            ctx.sell_all()
            return
        # 하루 단위: 평가 손익
        if P["lock"] or P["dstop"] or P["hm_n0"]:
            cap = ctx.max_lots * self.lv0
            nl = len(lots)
            eq = (ctx.pnl + nl * (p - 1) * (1 - FEE) - self.sumb) / cap * 100
            self.eq = eq
            if P["dstop"] and eq <= -P["dstop"]:
                self.halt = True
            elif P["lock"]:
                if self.peak is None:
                    if eq >= P["lock"]:
                        if P["ltrail"]:
                            self.peak = eq
                        else:
                            self.halt = True
                else:
                    if eq > self.peak:
                        self.peak = eq
                    elif eq <= self.peak - P["ltrail"]:
                        self.halt = True
            if self.halt:
                ctx.sell_all()
                self._sync(ctx)
                return
        hg = (self.hi - p) / p * 100
        # 국면 정리
        if P["rf_d"]:
            if not self.rf_block and hg >= P["rf_d"]:
                self._dump(ctx, not P["rf_all"])
                self.rf_block = True
                self.rf_until = t + P["rf_cool"] if P["rf_cool"] else 10 ** 9
                self._sync(ctx)
            elif self.rf_block:
                back = P["rf_back"] and hg <= P["rf_back"]
                if back or t >= self.rf_until:
                    self.rf_block = False
        if self.need_vw:
            m = (t - self.ft0) // 60
            if m >= 1:
                vw = self.cvw[m - 1]
                r = (p / vw - 1) * 100
                if not self.vw_block and r <= -P["vw_d"]:
                    self._dump(ctx, True)
                    self.vw_block = True
                    self._sync(ctx)
                elif self.vw_block and r > 0:
                    self.vw_block = False
        if lots:
            # 묶음 늦은 손절
            if P["cut_t"]:
                q, h = self.q_cut, self.heap
                while q and t - q[0][0] >= P["cut_t"]:      # cut_t초가 지난 묶음은 손절 값 줄(가장 높은 손절 값이 맨 앞)에 넣는다
                    _, lid = q.popleft()
                    L = lots.get(lid)
                    if L is not None:
                        lim = L[0] - (max(1, round(P["cut_y"] / 100 * self.lv0)) if P["cut_y"] else 0)
                        heapq.heappush(h, (-lim, lid))
                while h and -h[0][0] > p - 1 - (0 if P["cut_y"] else 10 ** 9):
                    item = heapq.heappop(h)
                    lid = item[1]
                    L = lots.get(lid)
                    if L is None or lid in self.cutting:
                        continue
                    if L[4] == ctx.i:
                        heapq.heappush(h, item)
                        break
                    if P["cut_lim"]:
                        ctx.limit_sell(lid, p)
                        self.cutting[lid] = p
                    else:
                        self._mkt(ctx, lid)
                    if P["cool"]:
                        self.cool_until = t + P["cool"]
                if self.cutting:
                    for lid, px in list(self.cutting.items()):
                        if lid in lots and p <= px - P["cut_lim_x"]:
                            self._mkt(ctx, lid)
            if P["be_t"]:
                q = self.q_be
                while q and t - q[0][0] >= P["be_t"]:
                    _, lid = q.popleft()
                    L = lots.get(lid)
                    if L is not None and lid not in self.cutting:
                        nb = L[0] + max(1, math.ceil(2 * FEE * L[0])) + P["be_x"]
                        if L[2] is None or L[2] > nb:
                            ctx.limit_sell(lid, nb)
            if self.tr and self.trl:
                for lid in list(self.trl):
                    L = lots.get(lid)
                    if L is None:
                        del self.trl[lid]
                        continue
                    x = self.trl[lid]
                    if p > x[1]:
                        x[1] = p
                    elif x[1] >= x[0] + self.tr_act and p <= x[1] - self.tr and L[4] != ctx.i:
                        ctx.sell(lid)
                        del self.trl[lid]
            if P["sq_t"] and tod >= P["sq_t"] and p != self.sq_done:
                cap_px = p + P["sq_x"]
                for lid, L in lots.items():
                    if lid not in self.cutting and (L[2] is None or L[2] > cap_px):
                        ctx.limit_sell(lid, cap_px)
                self.sq_done = p
            if P["bk_n"] and self.bk_dirty and len(lots) >= P["bk_n"]:
                n = len(lots)
                avg = self.sumb / n
                pb = math.ceil(avg * (1 + 2 * FEE)) + P["bk_x"]
                for lid, L in lots.items():
                    if lid in self.cutting:
                        continue
                    if L[2] is None or L[2] > pb:
                        if pb > p:
                            ctx.limit_sell(lid, pb)
                self.bk_dirty = False
        # 사는 자리(처음 규칙)
        if self.low is None:
            self.low = p
            return
        if p - self.low >= P["up"]:
            self.low = p
            if self._may_buy(ctx, t, tod, hg):
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                if all(L[0] != b for L in lots.values()):
                    lid = ctx.buy()
                    if lid is not None:
                        bb = lots[lid][0]
                        self.sumb += bb
                        g = self.g_inv if P["inv_n"] and len(lots) > P["inv_n"] else self.g
                        if self.g2 and tod >= P["g2_t"]:
                            g = self.g2
                        if g:
                            ctx.limit_sell(lid, bb + g)
                        if self.tr:
                            self.trl[lid] = [bb, p]
                        if P["cut_t"]:
                            self.q_cut.append((t, lid))
                        if P["be_t"]:
                            self.q_be.append((t, lid))
                        self.bk_dirty = True
        elif p < self.low:
            self.low = p

    def _may_buy(self, ctx, t, tod, hg):
        P = self.P
        if len(ctx._lots) >= min(P["maxl"], ctx.max_lots):
            return False
        if P["hm_n0"] and len(ctx._lots) >= P["hm_n0"] + int(max(0.0, self.eq) / P["hm_step"]):
            return False
        if t < self.cool_until or self.rf_block or self.vw_block:
            return False
        if P["late"] and tod >= P["late"]:
            return False
        if P["nb_hg"] and hg >= P["nb_hg"]:
            return False
        if self.conds:
            f = ctx.feats()
            for fn, op, x in self.conds:
                if (f[fn] >= x) if op == ">=" else (f[fn] <= x):
                    return False
        return True


def make(prm):
    return Manage(prm)
