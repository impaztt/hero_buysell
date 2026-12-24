"""r5(2026-12-22) 종목 · 칸 · 크기 맞춤 + 하루 목표 / 하루 한도. 처음 규칙(base) 바탕.

사기: 체결가가 직전 저점에서 up칸(또는 up_pct%) 오르면 k묶음 산다(같은 값에는 k묶음까지, 들고 있는 묶음은 n개까지).
팔기: 산 값 + g칸(또는 g_pct%)에 지정가 매도. 장 끝에 남은 것은 시험대가 정리한다.
하루 단위(모두 그 순간까지의 값만)
  N  그날 손익(판 것 + 들고 있는 것을 지금 값 − 1칸에 판다고 친 값, 수수료 뺌)이 N% 이상이면 모두 팔고 그날은 그만(None이면 끔)
  L  그날 손익이 −L% 이하이면 모두 팔고 그날은 그만(None이면 끔)
  lock  None이면 N에 닿을 때 판다. 숫자면 N에 닿아도 팔지 않고 바닥(N × lock, trail이 있으면 그 뒤 최고 − trail과 높은 쪽)을 건다.
        그 아래로 오면 모두 팔고 그만, 안 오면 장 끝까지(위로 열어 둔다). 바닥을 건 뒤에는 새로 사지 않는다.
  hi_gap  그날 지금까지의 고점에서 이 % 넘게 내려와 있으면 안 삼(None이면 끔, §4-51)
  t0 · t1  첫 체결 뒤 t0분 ~ t1분에만 새로 산다
  tick_max  한 칸이 그날 첫 값의 이 %보다 크면 그날은 아무것도 안 한다(0이면 끔)
  gate  그날 할지: "none"(늘 함) · "b"(ETF 매매 대시보드의 새 기본 판정 sim.rethink.go_b, 코스닥150레버리지로 낸 판단 값
        collect/data/pup_233740.json의 pup2 · gap · vol5와 collect/data/rethink.json의 그해 a · g. 9시 시가 뒤에 정해지므로 t0 ≥ 1분과 같이 쓴다)
        · "b_own"(같은 판정을 그 종목의 pup_<종목>.json으로, 없으면 233740) · "not_b"(b의 반대, 비교용)
  entry  "accum"(위의 신호마다 사기) · "open"(t0분이 지난 첫 체결에 n묶음을 한꺼번에 시장가로 사서 N · L · 장 끝까지 든다)
by_code: {종목: {바꿀 값}} — 종목마다 다른 값(종목 맞춤).
손익 %는 시험대와 같다: 최대 묶음 수(시험대의 100) × 그날 첫 값 대비. 한 묶음 = 계좌의 1%.
"""
PARAMS = {"up": 3, "g": 5, "up_pct": None, "g_pct": None, "k": 1, "n": 100, "N": None, "L": None, "lock": None, "trail": None,
          "hi_gap": None, "t0": 0, "t1": 999, "tick_max": 0, "gate": "none", "entry": "accum", "by_code": {}}

FEE = 0.00015
_PUP = {}
_PLAN = None


def _go(code, d, mode):
    """그날의 판단(9시 시가 뒤에 정해지는 값만). 판단 값이 없는 날은 하지 않는다."""
    global _PLAN
    import json, os
    from sim import rethink
    if _PLAN is None:
        _PLAN = rethink.load_plan()
    src = code if mode == "b_own" and os.path.exists(os.path.join(rethink.DATA, "pup_%s.json" % code)) else "233740"
    if src not in _PUP:
        _PUP[src] = json.load(open(os.path.join(rethink.DATA, "pup_%s.json" % src), encoding="utf-8"))
    p = _PUP[src].get(d)
    if not p:
        return False
    g = rethink.go_b(p, _PLAN.get(d[:4]))
    return (not g) if mode == "not_b" else g


class Fit:
    def __init__(self, prm):
        self.base = dict(PARAMS, **prm)

    def start(self, day):
        P = dict(self.base)
        P.update(self.base.get("by_code", {}).get(day.code, {}))
        self.P = P
        self.low = None
        self.done = False
        self.t_first = None
        self.off = False
        self.opened = False
        self.armed = False
        self.peak = None
        self.skip = P["gate"] != "none" and not _go(day.code, day.d, "b" if P["gate"] == "b" else P["gate"])

    def equity(self, ctx):
        q = ctx.p - 1
        s = ctx.pnl
        for v in ctx._lots.values():
            s += (q - v[0]) - q * FEE
        return s / (ctx.max_lots * ctx.day.lv[0]) * 100

    def on(self, ctx):
        if self.done or self.skip:
            return
        P = self.P
        p = ctx.p
        if self.low is None:
            self.low = p
            self.t_first = ctx.t
            p0 = ctx.day.lv[0]
            self.off = bool(P["tick_max"]) and 100.0 / p0 > P["tick_max"]
            self.up = P["up"] if P["up_pct"] is None else max(1, round(P["up_pct"] / 100 * p0))
            self.g = P["g"] if P["g_pct"] is None else max(1, round(P["g_pct"] / 100 * p0))
            return
        if self.off:
            return
        if P["N"] is not None or P["L"] is not None:
            e = self.equity(ctx)
            if self.armed:
                self.peak = max(self.peak, e)
                fl = P["N"] * P["lock"]
                if P["trail"] is not None:
                    fl = max(fl, self.peak - P["trail"])
                if e <= fl:
                    ctx.sell_all()
                    self.done = True
                return
            if P["lock"] is not None and P["N"] is not None and e >= P["N"]:
                for o in ctx.orders():
                    ctx.cancel_buy(o["id"])
                self.armed, self.peak = True, e
                return
            if (P["N"] is not None and e >= P["N"]) or (P["L"] is not None and e <= -P["L"]):
                for o in ctx.orders():
                    ctx.cancel_buy(o["id"])
                ctx.sell_all()
                self.done = True
                return
        if P["entry"] == "open":
            if not self.opened and (ctx.t - self.t_first) / 60 >= P["t0"]:
                self.opened = True
                for _ in range(min(P["n"], ctx.max_lots)):
                    if ctx.buy() is None:
                        break
            return
        if p - self.low >= self.up:
            m = (ctx.t - self.t_first) / 60
            ok = P["t0"] <= m < P["t1"]
            if ok and P["hi_gap"] is not None and ctx.feats()["hi_gap"] >= P["hi_gap"]:
                ok = False
            if ok:
                b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                have = sum(1 for v in ctx._lots.values() if v[0] == b)
                for _ in range(P["k"] - have):
                    if len(ctx._lots) >= min(P["n"], ctx.max_lots):
                        break
                    lid = ctx.buy()
                    if lid is None:
                        break
                    ctx.limit_sell(lid, b + self.g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return Fit(prm)
