"""f2 팀 후보: 오르는 날의 급한 눌림을 사서 직전 고점으로 되돌아오면 판다(되돌림 + 칼날 막기).

생각
  평균가(VWAP)에서 멀리 벌어진 값을 거꾸로 사는 전형적인 되돌림은 이 자료(2026-11 ~ 12월, 찾는 날)에서 모두 손실이었다:
  평균가 아래로 벌어진 값은 15 ~ 60분 동안 더 내려갔다(추세가 이어진다). 그래서 '아래로 벌어지면 산다'를 버리고,
  추세는 평균가로 확인하고(평균가보다 충분히 위 = 오르는 날), 되돌림은 짧은 눌림에서만 잡는다.
규칙(체결마다 판단, 그 순간까지의 값만 쓴다)
  출렁임 vola = 끝난 10분 동안 1분 (고 − 저) ÷ 종가의 평균 %(sim.sapal.Feats와 같은 정의).
  평균가 = 끝난 분까지의 누적 VWAP. 최근 고점 = 지난 pb_win초 동안의 가장 높은 체결가.
  살 때: 지금 값이 평균가보다 va × vola % 이상 위에 있고(칼날 막기: 평균가 아래로 떨어지는 길에서는 사지 않는다),
         최근 고점보다 pb_k × vola % 이상 밀렸으면, 지금 값에 지정가 매수 L묶음(lim_ttl초 뒤 안 됐으면 거둔다).
         신호 사이 cd초, 동시에 npos번까지(눌림이 이어지면 cd초마다 한 번씩 더 산다).
  팔 때: max(산 값 + g_pct %, 신호 때의 최근 고점)에 지정가 매도(직전 고점으로의 되돌림).
         T초가 지나면 시장가로 판다. 장 시작 flat분 뒤에는 모두 판다(장 끝 정리 전에).
  새로 사는 것은 장 시작 t_start ~ t_end분.
  entry = market이면 지정가 대신 시장가로 산다(같은 신호, 체결 가정에 덜 기대는 판).
미래를 보지 않는다: 분 값은 끝난 분(m − 1까지)만, 체결은 지금(i)까지만. ctx._lots · ctx._orders는 이 전략이 낸 주문 장부를 읽기만 한다(속도 때문, 값은 ctx.lots() · ctx.orders()와 같다).
"""
import collections
import math

PARAMS = {"va": 4.0, "pb_k": 3.5, "pb_win": 1200, "g_pct": 0.75, "T": 10800, "entry": "limit", "lim_ttl": 30,
          "L": 33, "npos": 3, "cd": 60, "t_start": 5, "t_end": 350, "flat": 378}


def _vola(day):
    """vola[m] = 끝난 분 m−10 .. m−1의 1분 (고 − 저) ÷ 종가 평균 % (한 번만 센다)"""
    v = getattr(day, "_f2v", None)
    if v is not None:
        return v
    rg = day.F.rg
    n = len(rg)
    v = [rg[0] if n else 0.0] + [0.0] * n
    s = 0.0
    for m in range(1, n + 1):
        s += rg[m - 1]
        if m > 10:
            s -= rg[m - 11]
        v[m] = s / min(m, 10)
    day._f2v = v
    return v


class Pullback:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        P = self.P
        self.vol = _vola(day)
        self.cvw = day.F.cvw
        self.t0 = day.F.t0
        self.open = self.t0 // 3600 * 3600          # 09:00(수능일 10:00)
        self.g = max(1, round(day.lv[0] * P["g_pct"] / 100))
        self.dq = collections.deque()               # 최근 고점(단조 감소 큐)
        self.m = -1
        self.vw = self.vo = 0.0
        self.groups = []                            # [묶음 id들, 산 초, 산 칸]
        self.pend = {}                              # 지정가 매수 주문 id → 건 초
        self.last = -10 ** 9
        self.sig_hi = None

    def _sell_target(self, b):
        return max(b + self.g, self.sig_hi)

    def on(self, ctx):
        P = self.P
        t, p = ctx.t, ctx.p
        m = (t - self.t0) // 60
        if m != self.m:
            self.m = m
            self.vw = self.cvw[m - 1] if m >= 1 else p
            self.vo = self.vol[m] if m < len(self.vol) else self.vol[-1]
        dq = self.dq
        while dq and dq[0][0] < t - P["pb_win"]:
            dq.popleft()
        while dq and dq[-1][1] <= p:
            dq.pop()
        dq.append((t, p))
        L = ctx._lots
        if self.pend:                               # 지정가 매수: 체결된 것에 매도를 건다, 오래된 것은 거둔다
            for oid, tp in list(self.pend.items()):
                if oid not in ctx._orders:
                    del self.pend[oid]
                elif t - tp >= P["lim_ttl"]:
                    ctx.cancel_buy(oid)
                    del self.pend[oid]
            mine = set(l for g in self.groups for l in g[0])
            byb = {}
            for lid, v in L.items():
                if v[2] is None and lid not in mine:
                    byb.setdefault(v[0], []).append(lid)
            for b, lids in byb.items():
                tgt = self._sell_target(b)
                for lid in lids:
                    ctx.limit_sell(lid, tgt)
                self.groups.append([lids, t, b])
        tod = (t - self.open) / 60
        if self.groups:                             # 시간 손절 · 장 끝 전에 정리
            keep = []
            for g in self.groups:
                live = [l for l in g[0] if l in L]
                if not live:
                    continue
                g[0] = live
                if tod >= P["flat"] or t - g[1] >= P["T"]:
                    for l in live:
                        ctx.sell(l)
                    live = [l for l in live if l in L]
                    if live:
                        g[0] = live
                        keep.append(g)
                else:
                    keep.append(g)
            self.groups = keep
        if tod < P["t_start"] or tod >= P["t_end"] or m < 1:
            return
        vo = self.vo
        if vo <= 0 or (p / self.vw - 1) * 100 < P["va"] * vo:
            return
        hi = dq[0][1]
        if (hi - p) / p * 100 < P["pb_k"] * vo:
            return
        if t - self.last < P["cd"] or self.pend or len(self.groups) >= P["npos"]:
            return
        self.sig_hi = hi
        if P["entry"] == "market":
            lids = []
            for _ in range(P["L"]):
                lid = ctx.buy()
                if lid is None:
                    break
                lids.append(lid)
            if lids:
                b = L[lids[0]][0]
                tgt = self._sell_target(b)
                for lid in lids:
                    ctx.limit_sell(lid, tgt)
                self.groups.append([lids, t, b])
                self.last = t
        else:
            for _ in range(min(P["L"], ctx.max_lots - len(L))):
                self.pend[ctx.limit_buy(p)] = t
            self.last = t


def make(prm):
    return Pullback(prm)
