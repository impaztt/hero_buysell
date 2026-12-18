"""되돌림(평균으로 돌아오기) 매매의 여러 모양을 한 파일에 담은 실험용 전략(f2 팀).

모양(mode)
  band   평균가(그날 끝난 분까지의 누적 VWAP) − bk × 출렁임 아래로 벌어지면 산다(전형적인 되돌림).
  pull   평균가 위(va × 출렁임 이상, trend = open이면 그날 첫 값, ema면 EMA20 기준. va_pct · pb_pct이면 출렁임 대신 %)에 있는 동안, 최근 pb_win초의 고점에서 pb_k × 출렁임(그리고 pb_ticks칸) 넘게 밀리면 산다(오르는 날의 눌림).
  bb     볼린저 %B(끝난 20분 종가)가 bb 이하이면 산다.
  ema    1분 EMA20 대비 −ek × 출렁임 아래면 산다.
  always 신호 없이 cd초마다 산다(비교 기준: 신호가 없을 때 체결 · 수수료로 잃는 몫).
출렁임(vola) = 끝난 10분 동안 1분 (고 − 저) ÷ 종가의 평균 %(sim.sapal.Feats와 같은 정의).
떨어지는 칼날 막기
  knife5 / knife30   직전 5분 · 30분 종가 대비 등락이 −knife × 출렁임 아래면 사지 않는다.
  confirm            신호 뒤 그 사이 저점에서 confirm칸 올라야 산다(신호는 confirm_ttl초 동안 유효).
  pb_max             pull에서 고점 대비 밀린 폭이 pb_max × 출렁임보다 크면 사지 않는다(급락).
  vfloor             평균가보다 vfloor × 출렁임 넘게 아래면 사지 않는다(pull의 추세 깨짐).
  day_stop           그날 실현 손익이 −day_stop%(최대 묶음 × 첫 값 대비)보다 나빠지면 그날 그만둔다.
사는 방법: entry = market(시장가) / limit(지금 값 − lim_off칸에 지정가, lim_off_v이면 출렁임 × lim_off_v만큼 아래, lim_ttl초 뒤 거둠).
파는 방법: 산 값 + g칸 지정가(g_pct이면 그날 첫 값의 %를 칸으로 바꾼다. stop_pct도 같다). exit = vwap이면 max(산 값 + g, 평균가)로 분마다 다시 건다. exit = high이면 max(산 값 + g, 신호 때의 최근 고점 − hi_off칸). 시간 손절 T초, 손절 stop칸 · stop_v(평균가 − stop_v × 출렁임 아래).
사다리(ladder = [출렁임 배수, …]): 신호가 나면 지금 값에서 각 배수 × 출렁임 아래에 L묶음씩 지정가 매수를 한꺼번에 건다(lim_ttl초 뒤 거둠, 들고 있는 것이 없을 때만).
돈: 신호 한 번에 L묶음, 동시에 npos번까지, 신호 사이 cd초. 새로 사는 것은 장 시작 t_start분 ~ t_end분, flat분에 모두 판다.
미래를 보지 않는다: 분 값은 끝난 분(m − 1까지)만, 체결은 지금(i)까지만 읽는다. ctx._lots · ctx._orders는 자기 주문 장부를 읽기만 한다.
"""
import collections
import math

PARAMS = {"mode": "pull", "va": 0.5, "va_max": None, "pb_win": 300, "pb_k": 1.0, "pb_ticks": 2, "bk": 2.0, "bb": 0.0, "ek": 2.0,
          "knife5": None, "knife30": None, "pb_max": None, "lim_off_v": None, "trend": "vwap", "va_pct": None, "pb_pct": None, "ladder": None, "confirm": 0, "confirm_ttl": 60, "vfloor": None, "min_vola": 0.0, "max_vola": None,
          "entry": "market", "lim_off": 0, "lim_ttl": 30,
          "g": 3, "g_pct": None, "stop_pct": None, "exit": "ticks", "hi_off": 0, "T": 900, "stop": None, "stop_v": None,
          "L": 10, "npos": 3, "cd": 60, "t_start": 5, "t_end": 350, "flat": 378, "day_stop": None}


def _prep(day):
    """그날의 분 값(끝난 분 기준)을 한 번만 센다 → day._f2"""
    F = day.F
    cl, rg, cvw = F.cl, F.rg, F.cvw
    n = len(cl)
    vola = [0.0] * (n + 1)
    s = 0.0
    for m in range(n + 1):           # vola[m] = 끝난 분 m−10 .. m−1의 평균
        if m >= 1:
            s += rg[m - 1]
            if m > 10:
                s -= rg[m - 11]
            vola[m] = s / min(m, 10)
        else:
            vola[m] = rg[0] if n else 0.0
    bb_mu, bb_sd = [None] * (n + 1), [None] * (n + 1)
    for m in range(20, n + 1):
        w = cl[m - 20:m]
        mu = sum(w) / 20
        bb_mu[m] = mu
        bb_sd[m] = math.sqrt(sum((v - mu) ** 2 for v in w) / 20)
    day._f2 = (cl, cvw, vola, F.ema20, bb_mu, bb_sd)
    return day._f2


class Revert:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        P = self.P = dict(self.P)
        if P["g_pct"] is not None:
            P["g"] = max(1, round(day.lv[0] * P["g_pct"] / 100))
        if P["stop_pct"] is not None:
            P["stop"] = max(1, round(day.lv[0] * P["stop_pct"] / 100))
        self.f = getattr(day, "_f2", None) or _prep(day)
        self.t0 = day.F.t0
        self.open = self.t0 // 3600 * 3600
        self.tick = day.tick
        self.lv0 = day.lv[0]
        self.dq = collections.deque()
        self.m = -1
        self.groups = []           # [lids, 산 초, 산 칸]
        self.pend = {}             # 주문 id → 건 초
        self.last_entry = -10 ** 9
        self.armed = None          # (저점, 무장 초)
        self.stopped = False
        self.cap = None

    def _minute(self, m, p):
        cl, cvw, vola, ema, mu, sd = self.f
        self.vw = cvw[m - 1] if m >= 1 else p
        self.vo = vola[m] if m < len(vola) else vola[-1]
        self.c5 = cl[m - 5] if m >= 5 else None
        self.c30 = cl[m - 30] if m >= 30 else None
        self.em = ema[m - 1] if m >= 1 else p
        self.mu = mu[m] if m < len(mu) else None
        self.sd = sd[m] if m < len(sd) else None

    def _tgt(self, b):
        P = self.P
        if P["exit"] == "vwap":
            return max(b + P["g"], int(math.ceil(self.vw)))
        if P["exit"] == "high":
            return max(b + P["g"], self.sig_hi - P["hi_off"])
        return b + P["g"]

    def on(self, ctx):
        P = self.P
        t, p = ctx.t, ctx.p
        m = (t - self.t0) // 60
        if m != self.m:
            self.m = m
            self._minute(m, p)
            if P["exit"] == "vwap":
                for g in self.groups:
                    tgt = max(g[2] + P["g"], int(math.ceil(self.vw)))
                    for lid in g[0]:
                        if lid in ctx._lots:
                            ctx.limit_sell(lid, tgt)
        tod = (t - self.open) / 60
        w = P["pb_win"]
        dq = self.dq
        while dq and dq[0][0] < t - w:
            dq.popleft()
        while dq and dq[-1][1] <= p:
            dq.pop()
        dq.append((t, p))
        L = ctx._lots
        # 걸어 둔 지정가 매수: 체결된 것에 매도를 건다, 오래된 것은 거둔다
        if self.pend:
            for oid, tp in list(self.pend.items()):
                if oid not in ctx._orders:
                    del self.pend[oid]
                elif t - tp >= P["lim_ttl"]:
                    ctx.cancel_buy(oid)
                    del self.pend[oid]
            new = [lid for lid, v in L.items() if v[2] is None and not any(lid in g[0] for g in self.groups)]
            byb = {}
            for lid in new:
                byb.setdefault(L[lid][0], []).append(lid)
            for b, lids in byb.items():
                tgt = self._tgt(b)
                for lid in lids:
                    ctx.limit_sell(lid, tgt)
                self.groups.append([lids, t, b])
        # 들고 있는 묶음: 손절 · 시간 손절 · 장 끝
        if self.groups:
            keep = []
            for g in self.groups:
                live = [lid for lid in g[0] if lid in L]
                if not live:
                    continue
                g[0] = live
                cut = tod >= P["flat"] or t - g[1] >= P["T"]
                if not cut and P["stop"] is not None and p <= g[2] - P["stop"]:
                    cut = True
                if not cut and P["stop_v"] is not None and p < self.vw * (1 - P["stop_v"] * self.vo / 100):
                    cut = True
                if cut:
                    for lid in live:
                        ctx.sell(lid)
                    live = [lid for lid in live if lid in L]
                    if live:
                        g[0] = live
                        keep.append(g)
                else:
                    keep.append(g)
            self.groups = keep
        if self.stopped:
            return
        if P["day_stop"] is not None and ctx.pnl / (ctx.max_lots * self.lv0) * 100 <= -P["day_stop"]:
            self.stopped = True
            for oid in list(self.pend):
                ctx.cancel_buy(oid)
            self.pend.clear()
            return
        if tod < P["t_start"] or tod >= P["t_end"] or m < 1:
            return
        vo = self.vo
        if vo < P["min_vola"] or (P["max_vola"] is not None and vo > P["max_vola"]):
            return
        # 신호
        anc = self.vw if P["trend"] == "vwap" else (self.lv0 if P["trend"] == "open" else self.em)
        dpct = (p / anc - 1) * 100
        dev = dpct / vo if vo > 0 else 0.0
        mode = P["mode"]
        if mode == "pull":
            hi = dq[0][1]
            pb = (hi - p) / p * 100
            up = dpct >= P["va_pct"] if P["va_pct"] is not None else dev >= P["va"]
            deep = pb >= P["pb_pct"] if P["pb_pct"] is not None else pb >= P["pb_k"] * vo
            sig = up and (P["va_max"] is None or dev <= P["va_max"]) and hi - p >= P["pb_ticks"] and deep and (P["pb_max"] is None or pb <= P["pb_max"] * vo)
        elif mode == "band":
            sig = dev <= -P["bk"]
        elif mode == "bb":
            sig = self.sd is not None and self.sd > 0 and (p - (self.mu - 2 * self.sd)) / (4 * self.sd) <= P["bb"]
        elif mode == "ema":
            sig = (p / self.em - 1) * 100 <= -P["ek"] * vo
        elif mode == "always":
            sig = True
        else:
            sig = False
        if sig:
            if P["vfloor"] is not None and dev < -P["vfloor"]:
                sig = False
            elif P["knife5"] is not None and self.c5 is not None and (p / self.c5 - 1) * 100 <= -P["knife5"] * vo:
                sig = False
            elif P["knife30"] is not None and self.c30 is not None and (p / self.c30 - 1) * 100 <= -P["knife30"] * vo:
                sig = False
        if P["confirm"]:
            if sig and self.armed is None:
                self.armed = [p, t]
            if self.armed is not None:
                if t - self.armed[1] > P["confirm_ttl"]:
                    self.armed = None
                    return
                self.armed[0] = min(self.armed[0], p)
                if p - self.armed[0] < P["confirm"]:
                    return
                self.armed = None
                sig = True
            else:
                return
        if not sig or t - self.last_entry < P["cd"]:
            return
        if P["ladder"] is not None:
            if self.pend or self.groups:
                return
            self.sig_hi = dq[0][1]
            room = ctx.max_lots - len(L)
            for k in P["ladder"]:
                off = int(round(k * vo * p / 100))
                for _ in range(min(P["L"], room)):
                    self.pend[ctx.limit_buy(p - off)] = t
                    room -= 1
            self.last_entry = t
            return
        if len(self.groups) + (1 if self.pend else 0) >= P["npos"] or self.pend:
            return
        self.sig_hi = dq[0][1]
        if P["entry"] == "market":
            lids = []
            for _ in range(P["L"]):
                lid = ctx.buy()
                if lid is None:
                    break
                lids.append(lid)
            if lids:
                b = L[lids[0]][0]
                tgt = self._tgt(b)
                for lid in lids:
                    ctx.limit_sell(lid, tgt)
                self.groups.append([lids, t, b])
                self.last_entry = t
        else:
            room = ctx.max_lots - len(L)
            off = P["lim_off"] if P["lim_off_v"] is None else int(round(P["lim_off_v"] * vo * p / 100))
            for _ in range(min(P["L"], room)):
                self.pend[ctx.limit_buy(p - off)] = t
            self.last_entry = t


def make(prm):
    return Revert(prm)
