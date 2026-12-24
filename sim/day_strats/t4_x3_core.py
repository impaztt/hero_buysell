"""t4_x3 공통 틀: 지금 규칙(낮 층 + 밤 층 B, e4_common) 위에 '늘 들고 있는 몫(코어)'을 얹는다. 쉬는 날에도 돈이 일하게 하는 것이 목적이다.

코어 두 가지(둘 다 장 끝에 정하고, 판정에는 그날 아침까지의 미국 종가와 그날 종가까지만 쓴다)
  us    미국 S&P500 원화 ETF(360750 TIGER 미국S&P500, 못 사면 us_alt)를 us_c만큼. 출렁임에 맞춤: 비중 = us_c × min(1, us_tgt ÷ 직전 us_win일 1년 환산 출렁임).
        us_n조각으로 나눠 들고, 목표와 0.6조각 넘게 어긋날 때만 사고판다.
  fear  공포 뒤 들기: 앞날 미국 VIX 종가가 fear_v 이상이면 그날 장 끝에 코스피200 ETF(069500)를 fear_c × min(1, fear_tgt ÷ 그 ETF의 20일 출렁임)만큼 사서,
        VIX가 마지막으로 fear_v 이상이던 날부터 fear_h거래일이 지난 날 아침 시가 단일가에 판다(fear_tgt None이면 출렁임을 안 봄).
돈이 겹치지 않게: 넣는 비율의 합은 1(퇴직연금은 위험자산 합 0.7) 안. fear가 먼저, 그다음 us. 낮 층 · 밤 층은 남은 자리만큼만 산다(시험대가 자른다).
  swap=True이면(바꿔 들기) 하는 날 9시 1분에 코어 조각을 낮 층이 모자란 만큼만 팔아 자리를 만들고 장 끝에 다시 산다. 밤 층이 걸린 날 장 끝에도 모자란 만큼만 판다.
  미국 ETF는 한국의 밤(미국 장)에 움직이고 낮 층은 한국의 낮에 움직이므로 같은 돈이 낮과 밤에 따로 일한다. 비용은 그대로 낸다.
시험대는 60거래일이 지나면 종가에 강제로 팔므로 그날 장 끝에 다시 산다(비용을 낸다 = 분기마다 다시 맞추는 셈).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C
from sim.day_eval import Buy, Sell

CORE = {"us_c": 0.0, "us_code": "360750", "us_alt": None, "us_tgt": 10.0, "us_win": 20, "us_n": 5, "us_ma": 0,
        "fear_c": 0.0, "fear_n": 5, "fear_code": "069500", "fear_v": 30.0, "fear_h": 40, "fear_tgt": 15.0, "fear_buy": "close", "swap": False, "base": True}
DEF = dict(C.BASE, **CORE)


class S(C.S):
    def _mine(self, V, tag):
        return [q for q in V.positions() if q["tag"] == tag]

    def _wt(self, V, q):
        p = V.book.pos[q["id"]]
        return p["qty"] * V.book._q(p, V.i, V.phase) / V.equity()

    def _cap(self, V):
        return 0.7 if V.account == "pen" else 1.0

    def fear_on(self, V):
        if self.p["fear_c"] <= 0:
            return False
        ds = V.D.days
        for j in range(max(0, V.i - int(self.p["fear_h"]) + 1), V.i + 1):
            x = C.vix_before(ds[j])
            if x is not None and x >= self.p["fear_v"]:
                return True
        return False

    def us_code(self, V):
        ok = set(V.codes())
        for c in (self.p["us_code"], self.p["us_alt"]):
            if c and c in ok:
                return c
        return None

    def vol_ratio(self, V, code, tgt):
        """min(1, tgt ÷ 직전 us_win일 1년 환산 출렁임 %). 장 끝에(오늘 종가까지)."""
        if not tgt:
            return 1.0
        n = int(self.p["us_win"])
        x = [v for v in V.hist(code, n) + [V.close(code)] if v]
        if len(x) < n * 0.8:
            return 1.0
        r = [x[i] / x[i - 1] - 1 for i in range(1, len(x))]
        m = sum(r) / len(r)
        sd = math.sqrt(sum((v - m) ** 2 for v in r) / len(r)) * math.sqrt(245) * 100
        return min(1.0, tgt / sd) if sd > 0 else 1.0

    def us_target(self, V, code):
        w = self.p["us_c"] * self.vol_ratio(V, code, self.p["us_tgt"])
        if self.p["us_ma"]:
            y = [v for v in V.hist(code, self.p["us_ma"]) + [V.close(code)] if v]
            if len(y) >= self.p["us_ma"] * 0.8 and y[-1] < sum(y) / len(y):
                w = 0.0
        return w

    # ------------------------------------------------ 세 때
    def at_preopen(self, day, V):
        out = super().at_preopen(day, V)
        f = self._mine(V, "fear")
        on = self.fear_on(V)
        if f and not on:
            out += [Sell(q["id"]) for q in f]
        if not f and on and self.p["fear_buy"] == "open":
            out.append(Buy(self.p["fear_code"], self.p["fear_c"], None, tag="fear"))
        return out

    def make_room(self, V, need):
        """코어 조각을 need만큼 판다(us 먼저, 그다음 fear). → Sell 목록"""
        out = []
        for q in self._mine(V, "us") + self._mine(V, "fear"):
            if need <= 0.02:
                break
            need -= self._wt(V, q)
            out.append(Sell(q["id"]))
        return out

    def _used(self, V):
        return sum(self._wt(V, q) for q in V.positions() if q["tag"] not in ("keep", "park", "park2"))

    def at_open(self, day, V):
        if not self.p["base"]:
            return []
        out = super().at_open(day, V)
        if out and self.p["swap"]:
            out = self.make_room(V, self.base_w(V) - (self._cap(V) - self._used(V))) + out
        return out

    def at_close(self, day, V):
        out = []
        nb = super().at_close(day, V) if self.p["base"] else []          # 밤 층
        wn = sum(b.w for b in nb if isinstance(b, Buy) and b.tag == "nb") if self.p["swap"] else 0.0
        cap = max(0.0, self._cap(V) - wn)
        # 공포 뒤 들기(조각 fear_n개)
        fl = self._mine(V, "fear")
        fw = sum(self._wt(V, q) for q in fl)
        fbuy = []
        if self.fear_on(V) and V.bar(self.p["fear_code"]) and self.p["fear_c"] > 0:
            unit = self.p["fear_c"] / self.p["fear_n"]
            ftgt = min(cap, self.p["fear_c"] * self.vol_ratio(V, self.p["fear_code"], self.p["fear_tgt"]))
            while fl and fw - ftgt > 0.6 * unit:
                q = fl.pop()
                fw -= self._wt(V, q)
                out.append(Sell(q["id"]))
            miss = ftgt - fw
            while miss > 0.6 * unit:
                fbuy.append(Buy(self.p["fear_code"], min(unit, miss), None, tag="fear"))
                fw += min(unit, miss)
                miss -= unit
        # us 조각 맞추기
        lots = self._mine(V, "us")
        ubuy = []
        if self.p["us_c"] > 0:
            code = self.us_code(V)
            unit = self.p["us_c"] / self.p["us_n"]
            tgt = min(self.us_target(V, code) if code else 0.0, max(0.0, cap - fw))
            cur = sum(self._wt(V, q) for q in lots)
            while lots and cur - tgt > 0.6 * unit:
                q = lots.pop(0)
                cur -= self._wt(V, q)
                out.append(Sell(q["id"]))
            k = 0
            while code and tgt - cur > 0.6 * unit and k < self.p["us_n"]:
                ubuy.append(Buy(code, min(unit, tgt - cur), None, tag="us"))
                cur += min(unit, tgt - cur)
                k += 1
        return out + (nb + fbuy + ubuy if self.p["swap"] else fbuy + ubuy + nb)


PARAMS = dict(DEF, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5, us_c=0.5, fear_c=0.3)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "us_c": [0.0, 0.3, 0.5], "fear_c": [0.0, 0.3, 0.5]}


def make(p):
    return S(dict(DEF, **p))
