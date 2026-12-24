"""h3 장중 국면에 따라 켜고 끄기(r3, 2026-12-22). 처음 규칙(직전 저점에서 up 오르면 한 묶음 사고 산 값 + g에 지정가 매도) 위에
'지금이 사팔사팔이 통하는 구간인가'를 그 순간까지의 값으로 가려 사기를 켜고 끄고, 국면이 깨지면 든 묶음을 판다.
목표는 하루 결과가 '+N% 이상' 아니면 '안 함(0)'에 가깝게 되는 것(lock · kill).

매개변수
  up · g · unit     신호 · 익절. unit="tick"이면 칸, "pct"이면 그날 첫 값의 %(칸으로 바꿔 적어도 1칸)
  on                사는 조건 [(값, 연산, 기준)] — 모두 맞아야 산다(국면이 '켜짐')
  off               국면이 깨지는 조건 [(값, 연산, 기준)] — 하나라도 맞으면 든 묶음을 모두 시장가로 팔고 cool분 동안 안 산다
  off_hold          off가 묶음을 팔지 않고 사기만 멈추게 하려면 True
  off_day           off가 한 번 맞으면 그날은 그만둔다(True)
  off_armed         True면 off는 그날 첫 묶음을 산 뒤부터만 본다(아직 안 샀으면 국면이 깨져도 그날을 끝내지 않는다)
  lock              그날 평가 손익(실현 + 든 묶음을 지금 값 − 1칸에 판다고 친 값, 수수료 뺌)이 lock% 이상이면 모두 팔고 그날 그만둔다(0이면 안 함)
  kill              그날 평가 손익이 −kill% 이하면 모두 팔고 그날 그만둔다(0이면 안 함)
  t0 · t1           첫 체결 뒤 t0분부터 t1분까지만 산다
  maxl              동시에 드는 묶음 상한(손익의 분모는 시험대의 100묶음 그대로)
  minsp             한 칸이 그날 첫 값의 minsp%보다 큰 종목은 하지 않는다(0이면 안 봄)
  per               종목마다 바꿀 값 {종목: {매개변수: 값}}(예: 122630은 한 칸이 작아 unit="pct")
값(모두 그 순간까지 알 수 있는 것. 분 값은 끝난 분까지 + 지금 값)
  vwap  누적 평균가 대비 %      hi_gap  그날 지금까지의 고점에서 몇 % 아래      lo_gap  그날 저점에서 몇 % 위
  from_open  첫 체결 대비 %      ema20  1분 종가 20분 EMA 대비 %      eslope  EMA20의 10분 기울기 %
  ret5 · ret10 · ret30  n분 전 1분 종가 대비 %      boxN · posN  직전 N분(10 · 20 · 30 · 60) 고저 폭 % · 그 안의 자리(0 ~ 1)
  hhN · hlN  직전 N분 고점(저점) − 그 앞 N분 고점(저점), %(+면 높아짐)
  brkloN · brkhiN  지금 값 − 직전 N분(끝난 분) 저점(고점), %(brklo가 음수면 상자 아래로 깨짐)
  erN  직전 N분 1분 종가의 효율(순 움직임 ÷ 움직임 합, −1 ~ 1. 0 근처면 출렁이는 상자, ±1이면 한쪽으로)      since_hi  그날 고점을 찍은 뒤 몇 분
  vola  직전 10분 1분봉 (고 − 저) 평균 %      macd  MACD 히스토그램 ÷ 값 %      tod  첫 분 뒤 몇 분
  x_from_open · x_ret5 · x_ret30 · x_hi_gap  다른 레버리지(122630 ↔ 233740, 233160은 122630)의 같은 순간 값. 지금 초보다 앞선 체결만 쓴다.
         그날 다른 종목 자료가 없으면 x_ 조건은 맞은 것으로 친다.
  mtm · real  그날 평가 손익 % · 실현 손익 %      nlots  든 묶음 수
ctx.day.hi는 시험대의 시장가 매수 값과 맞춰 같은 값 중복을 막는 데만 쓴다(base.py와 같다).
"""
import bisect

from sim import sapal as SP
from sim import signal_sim as SS
from sim import ticks as T

PARAMS = {"up": 3, "g": 5, "unit": "tick", "on": [], "off": [], "off_hold": False, "off_day": False, "off_armed": False, "cool": 15,
          "lock": 0, "kill": 0, "t0": 0, "t1": 999, "maxl": 100, "minsp": 0, "per": {}}

OTHER = {"122630": "233740", "233740": "122630", "233160": "122630"}
FEE = 0.00015
_XC = {}


def _other(code, d):
    o = OTHER.get(code)
    if not o:
        return None
    if o not in _XC:
        days = {}
        for dd, (_, rows) in T.load_days(SP.DATA, o).items():
            if rows and not T.broken(rows):
                tk = SP.kr_tick(rows[0][1])
                s, lv, _, _, _ = SS.prepare(rows, tk)
                mx, a = [], lv[0]
                for x in lv:
                    a = max(a, x)
                    mx.append(a)
                days[dd] = (s, lv, mx)
        _XC[o] = days
    return _XC[o].get(d)


class H3:
    def __init__(self, prm):
        self.p0 = dict(PARAMS, **prm)

    def start(self, day):
        self.p = dict(self.p0, **self.p0["per"].get(day.code, {}))
        self.day = day
        self.low = None
        self.done = False
        self.pause_until = -1
        self.t_start = None
        self.need = {k for k, _, _ in self.p["on"] + self.p["off"]}
        F = day.F
        self.F = F
        self.t0m = F.t0
        cl, hi, lo = F.cl, F.hi_m, F.lo_m
        self.cl, self.hi, self.lo = cl, hi, lo
        n = len(cl)
        self.win = {}
        for N in (10, 20, 30, 60):
            if any(k in self.need for k in ("box%d" % N, "pos%d" % N, "hh%d" % N, "hl%d" % N, "brklo%d" % N, "brkhi%d" % N)):
                rmx, rmn = [None] * (n + 1), [None] * (n + 1)      # 분 m에서: 끝난 분 [m − N, m)의 고 · 저
                for m in range(1, n + 1):
                    a = max(0, m - N)
                    rmx[m] = max(hi[a:m])
                    rmn[m] = min(lo[a:m])
                self.win[N] = (rmx, rmn)
        self.tmx = None
        if "since_hi" in self.need:
            self.tmx, a, ta = [], day.lv[0], day.secs[0]
            for tt, x in zip(day.secs, day.lv):
                if x > a:
                    a, ta = x, tt
                self.tmx.append(ta)
        self.X = _other(day.code, day.d) if any(k.startswith("x_") for k in self.need) else None
        u = self.p["unit"]
        lv0 = day.lv[0]
        if u == "pct":
            self.up = max(1, round(self.p["up"] / 100 * lv0))
            self.g = max(1, round(self.p["g"] / 100 * lv0))
        else:
            self.up, self.g = self.p["up"], self.p["g"]
        self.off_all = bool(self.p["minsp"]) and 100.0 / lv0 > self.p["minsp"]
        self.base = 100 * lv0
        self._nt, self._no, self._sb = -1, -1, 0

    # 값
    def val(self, k, ctx, m):
        p, i = ctx.p, ctx.i
        F = self.F
        if k == "vwap":
            return (p / F.cvw[m - 1] - 1) * 100 if m >= 1 else 0.0
        if k == "hi_gap":
            return (F.mx[i] - p) / p * 100
        if k == "lo_gap":
            return (p - F.mn[i]) / p * 100
        if k == "from_open":
            return (p / self.day.lv[0] - 1) * 100
        if k == "ema20":
            return (p / F.ema20[m - 1] - 1) * 100 if m >= 1 else 0.0
        if k == "eslope":
            return (F.ema20[m - 1] / F.ema20[m - 11] - 1) * 100 if m >= 11 else 0.0
        if k in ("ret5", "ret10", "ret30"):
            n = int(k[3:])
            return (p / self.cl[m - n] - 1) * 100 if m >= n else 0.0
        if k[:3] in ("box", "pos"):
            N = int(k[3:])
            if m < 3:
                return 0.0 if k[:3] == "box" else 0.5
            H, L = max(self.win[N][0][m], p), min(self.win[N][1][m], p)
            return (H - L) / p * 100 if k[:3] == "box" else ((p - L) / (H - L) if H > L else 0.5)
        if k[:5] in ("brklo", "brkhi"):
            N = int(k[5:])
            if m < 3:
                return 0.0
            return (p - (self.win[N][1][m] if k[:5] == "brklo" else self.win[N][0][m])) / p * 100
        if k[:2] == "er":
            n = int(k[2:])
            if m <= n:
                return 0.0
            w = self.cl[m - n - 1:m]
            path = sum(abs(w[j + 1] - w[j]) for j in range(n))
            return (w[-1] - w[0]) / path if path else 0.0
        if k[:2] in ("hh", "hl"):
            N = int(k[2:])
            if m < 2 * N:
                return 0.0
            a, b = self.win[N]
            return ((a[m] - a[m - N]) if k[:2] == "hh" else (b[m] - b[m - N])) / p * 100
        if k == "since_hi":
            return (ctx.t - self.tmx[i]) / 60
        if k == "vola":
            r = F.rg[max(0, m - 10):m]
            return sum(r) / len(r) if r else F.rg[0]
        if k == "macd":
            return (F.macd[m - 1] - F.sig[m - 1]) / p * 100 if m >= 1 else 0.0
        if k == "tod":
            return (ctx.t - self.t0m) / 60
        if k in ("mtm", "real", "nlots"):
            return {"mtm": self.mtm(ctx), "real": ctx.pnl / self.base * 100, "nlots": len(ctx._lots)}[k]
        if k.startswith("x_"):
            if self.X is None:
                return None
            s, lv, mx = self.X
            j = bisect.bisect_left(s, ctx.t) - 1
            if j < 0:
                return None
            q = lv[j]
            if k == "x_from_open":
                return (q / lv[0] - 1) * 100
            if k == "x_hi_gap":
                return (mx[j] - q) / q * 100
            n = int(k[5:])
            jj = bisect.bisect_left(s, ctx.t - n * 60) - 1
            return (q / lv[max(jj, 0)] - 1) * 100
        raise KeyError(k)

    def test(self, conds, ctx, m, every):
        for k, op, x in conds:
            v = self.val(k, ctx, m)
            if v is None:
                ok = every
            else:
                ok = (v >= x) if op == ">=" else (v <= x) if op == "<=" else (v > x) if op == ">" else (v < x)
            if every and not ok:
                return False
            if not every and ok:
                return True
        return every

    def mtm(self, ctx):
        L = ctx._lots
        if len(ctx.trades) != self._nt or ctx._nid != self._no:
            self._nt, self._no = len(ctx.trades), ctx._nid
            self._sb = sum(v[0] for v in L.values())
        n = len(L)
        q = ctx.p - 1
        return (ctx.pnl + n * q - self._sb - n * q * FEE) / self.base * 100

    def on(self, ctx):
        if self.done or self.off_all:
            return
        P = self.p
        p, t = ctx.p, ctx.t
        m = (t - self.t0m) // 60
        if self.t_start is None:
            self.t_start = t
        if (P["lock"] or P["kill"]) and (ctx._lots or ctx.pnl):
            v = self.mtm(ctx)
            if (P["lock"] and v >= P["lock"]) or (P["kill"] and v <= -P["kill"]):
                ctx.sell_all()
                self.done = True
                return
        if P["off"] and t >= self.pause_until and (not P["off_armed"] or ctx._nid) and self.test(P["off"], ctx, m, False):
            if not P["off_hold"]:
                ctx.sell_all()
            self.pause_until = t + P["cool"] * 60
            if P["off_day"]:
                self.done = not P["off_hold"]
                self.pause_until = 10 ** 9
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.up:
            tm = (t - self.t_start) / 60
            if t >= self.pause_until and P["t0"] <= tm <= P["t1"] and len(ctx._lots) < min(P["maxl"], ctx.max_lots):
                if not P["on"] or self.test(P["on"], ctx, m, True):
                    b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                    if all(v[0] != b for v in ctx._lots.values()):
                        lid = ctx.buy()
                        if lid is not None:
                            ctx.limit_sell(lid, b + self.g)
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return H3(prm)
