"""f1 장세 가리기 + 사는 자리 거르기(처음 규칙 바탕).

처음 규칙: 체결가가 직전 저점에서 up칸 오르면 한 묶음 사고 산 값 + g칸에 지정가 매도(같은 값에는 한 묶음).
여기에 더하는 것(모두 그 순간까지의 값만 쓴다. 분 단위 값은 ctx.feats() = sim.sapal.Feats.at)
  pct        참이면 up · g를 그날 첫 값의 %로 받아 칸으로 바꾼다(종목마다 한 칸 크기가 달라서)
  cap        한꺼번에 들고 있는 묶음 수 한도(이미 든 묶음이 많으면 더 안 산다)
  t0 · t1    장 시작 뒤 t0분부터 t1분까지만 산다
  gates      사는 조건 [(지표, 연산, 값)] — 모두 맞아야 산다(예: ("vwap", "<=", 0))
  kill       그날 그만두는 조건 [(지표, 연산, 값)] — 하나라도 맞으면 든 묶음을 모두 팔고 그날은 더 안 산다
  pause      쉬는 조건 — 맞는 동안은 안 산다(이미 든 것은 그대로)
  flat_t     장 시작 뒤 flat_t분에 모두 팔고 그만둔다(0이면 장 끝 정리만)
  g_late · t_late   t_late분 뒤에 산 묶음은 익절 g_late칸(남은 시간이 짧으면 가까이)
"""
PARAMS = {"up": 3, "g": 5, "pct": False, "cap": 100, "t0": 0, "t1": 999, "gates": [], "kill": [], "pause": [], "flat_t": 0, "g_late": 0, "t_late": 999}


def _ok(f, conds):
    for k, op, x in conds:
        v = f[k]
        if op == ">=" and not v >= x:
            return False
        if op == "<=" and not v <= x:
            return False
        if op == ">" and not v > x:
            return False
        if op == "<" and not v < x:
            return False
    return True


def _any(f, conds):
    for k, op, x in conds:
        v = f[k]
        if (op == ">=" and v >= x) or (op == "<=" and v <= x) or (op == ">" and v > x) or (op == "<" and v < x):
            return True
    return False


class Regime:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        P = self.P
        self.low = None
        self.dead = False
        self.min = -1
        self.minf = None
        if P["pct"]:
            # 그날 첫 값은 첫 체결 때 정한다
            self.up = self.g = self.gl = None
        else:
            self.up, self.g, self.gl = P["up"], P["g"], P["g_late"] or P["g"]

    def on(self, ctx):
        P = self.P
        p = ctx.p
        if self.low is None:
            self.low = p
            self.t_open = ctx.t
            if P["pct"]:
                self.up = max(1, round(p * P["up"] / 100))
                self.g = max(1, round(p * P["g"] / 100))
                self.gl = max(1, round(p * P["g_late"] / 100)) if P["g_late"] else self.g
            return
        if self.dead:
            return
        tod = (ctx.t - self.t_open) / 60
        if P["flat_t"] and tod >= P["flat_t"]:
            ctx.sell_all()
            self.dead = True
            return
        if P["kill"] or P["pause"]:
            m = int(tod)
            if m != self.min:                      # 분이 바뀔 때 한 번 센다
                self.min = m
                self.minf = ctx.feats()
                if P["kill"] and _any(self.minf, P["kill"]):
                    ctx.sell_all()
                    self.dead = True
                    return
        if p - self.low >= self.up:
            self.low = p
            if not (P["t0"] <= tod < P["t1"]):
                return
            lots = ctx.lots()
            if len(lots) >= min(P["cap"], ctx.max_lots):
                return
            b = max(p + 1, ctx.day.hi[ctx.i])      # base.py와 같은 중복 확인 용도로만
            if any(L["buy"] == b for L in lots):
                return
            if P["gates"] or P["pause"]:
                f = ctx.feats()
                if P["gates"] and not _ok(f, P["gates"]):
                    return
                if P["pause"] and _any(f, P["pause"]):
                    return
            lid = ctx.buy()
            if lid is not None:
                ctx.limit_sell(lid, b + (self.gl if tod >= P["t_late"] else self.g))
        elif p < self.low:
            self.low = p


def make(prm):
    return Regime(prm)
