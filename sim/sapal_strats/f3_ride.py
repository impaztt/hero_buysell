"""f3_ride — 크게 한쪽으로 움직인 뒤 따라 타고, 파는 규칙으로 빠져나온다(묶음 다루기 계열의 '들고 가기' 쪽).

끝난 1분의 종가(그 분 마지막 체결)로 판단한다. 새 분의 첫 체결에서:
  직전 L분 수익 > X% 이고 직전 60분 효율(ER = |60분 순 움직임| ÷ 1분 움직임 절댓값 합) > E 이면 n묶음을 시장가로 산다(들고 있지 않을 때만).
파는 규칙(먼저 오는 것)
  H분이 지나면 시장가로 판다(시간 손절 겸 시간 익절). sl%: 산 값에서 sl% 내려가면 판다. tr%: 산 뒤 가장 높았던 값에서 tr% 내려오면 판다.
  fade: 끝난 1분 기준으로 직전 L분 수익이 0 아래로 떨어지면(힘이 꺾이면) 판다.
  late분 뒤로는 새로 사지 않는다. 장 끝에 남은 것은 시험대가 정리한다.
  minsp: 한 칸이 그날 첫 값의 minsp% 넘는 종목은 하지 않는다(사고팔 때 한 칸씩 잃는 비용이 기대 움직임보다 크다). 0이면 안 본다.
결정에는 지금까지의 체결값만 쓴다(끝난 분의 종가, 지금 값).
"""
PARAMS = {"L": 20, "X": 1.0, "E": 0.2, "H": 15, "n": 100, "sl": 0, "tr": 0, "fade": 0, "late": 360, "minsp": 0.03, "start": 60, "cool": 0}


class Ride:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        self.t0 = day.secs[0] - day.secs[0] % 60
        self.lv0 = day.lv[0]
        self.off = bool(self.P["minsp"]) and 100.0 / self.lv0 > self.P["minsp"]
        self.cl = []               # 끝난 분의 종가(칸)
        self.cur_m = None
        self.last = None
        self.entry_t = None
        self.peak = None
        self.buy_px = None
        self.next_ok = 0

    def _new_minute(self, m):
        while len(self.cl) < m:                    # 체결이 없던 분은 앞 값으로 채운다
            self.cl.append(self.last if self.last is not None else self.lv0)

    def _sig(self):
        P = self.P
        cl = self.cl
        k = len(cl)
        if k <= max(P["L"], 60):
            return None
        r = (cl[-1] / cl[-1 - P["L"]] - 1) * 100
        path = sum(abs(cl[j] - cl[j - 1]) for j in range(k - 60, k))
        er = abs(cl[-1] - cl[-61]) / path if path else 0.0
        return r, er

    def on(self, ctx):
        if self.off:
            return
        P = self.P
        p, t = ctx.p, ctx.t
        m = (t - self.t0) // 60
        newmin = self.cur_m is not None and m != self.cur_m
        if newmin:
            self._new_minute(m)
        self.cur_m = m
        lots = ctx._lots
        # 들고 있을 때: 파는 규칙
        if lots:
            if self.peak is None or p > self.peak:
                self.peak = p
            out = False
            if P["H"] and t - self.entry_t >= P["H"] * 60:
                out = True
            if P["sl"] and p <= self.buy_px * (1 - P["sl"] / 100):
                out = True
            if P["tr"] and p <= self.peak * (1 - P["tr"] / 100):
                out = True
            if P["fade"] and newmin and len(self.cl) > P["L"] and self.cl[-1] < self.cl[-1 - P["L"]]:
                out = True
            if out:
                ctx.sell_all()
                if not ctx._lots:
                    self.next_ok = t + P["cool"] * 60
        elif newmin and t >= self.next_ok and (t - self.t0) / 60 >= P["start"] and (t - self.t0) / 60 < P["late"]:
            s = self._sig()
            if s and s[0] > P["X"] and s[1] > P["E"]:
                for _ in range(P["n"]):
                    ctx.buy()
                if ctx._lots:
                    self.entry_t = t
                    self.buy_px = max(L[0] for L in ctx._lots.values())
                    self.peak = p
        self.last = p                              # 다음 분이 시작될 때 이 값이 끝난 분의 종가가 된다


def make(prm):
    return Ride(prm)
