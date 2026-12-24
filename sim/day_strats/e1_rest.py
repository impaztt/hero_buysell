"""e1 변형: 지금 규칙(+ 달력)이 쉬는 날에는 다른 자산 R을 들고 있는다(쉬는 날의 자리).

R은 rw만큼을 lots개 묶음으로 나눠 든다. 지금 규칙이 사는 날 자리가 모자라면 9시 1분에 R 묶음을 필요한 만큼 판다(그 비용을 낸다).
장 끝에 빠진 묶음을 종가 무렵에 다시 산다. ma > 0이면 R의 종가가 그 ma일 평균 위일 때만 산다(아래면 장 끝에 모두 판다).
"""
from sim.day_strats.e1_core import S as _S, BASE, BASE_GRID, is_pre, is_tom
from sim.day_eval import Buy, Sell

PARAMS = {"rcode": "360750", "rw": 1.0, "lots": 4, "ma": 0, "cap": 1.0, "pre": "wk2", "tom": True}
GRID = dict(BASE_GRID, ma=[0, 60, 120, 200])


class R(_S):
    def _rpos(self, V):
        return [q for q in V.positions() if q["code"] == self.p["rcode"]]

    def _trend_ok(self, V, include_today):
        n = self.p["ma"]
        if not n:
            return True
        h = [x for x in V.hist(self.p["rcode"], n) if x is not None]
        c = V.close(self.p["rcode"]) if include_today else None
        if c is None:
            c = h[-1] if h else None
        if c is None or len(h) < n * 0.8:
            return False
        return c > sum(h) / len(h)

    def _make_room(self, V, need):
        """need만큼 자리가 나도록 R 묶음을 판다(자리 한도 cap: 일반 1, 퇴직연금에서 R이 위험자산이면 0.7)."""
        held = self._rpos(V)
        lw = self.p["rw"] / self.p["lots"]
        free = self.p["cap"] - len(held) * lw
        out = []
        while held and free + 1e-9 < need:
            q = held.pop()
            out.append(Sell(q["id"]))
            free += lw
        return out

    def at_preopen(self, day, V):
        out = []
        b = super().at_preopen(day, V)
        if b:
            out += self._make_room(V, b[0].w)
            out += b
        return out

    def at_open(self, day, V):
        b = super().at_open(day, V)
        if not b:
            return []
        need = sum(x.w for x in b if isinstance(x, Buy))
        return self._make_room(V, need) + b

    def at_close(self, day, V):
        p = self.p
        held = self._rpos(V)
        if not self._trend_ok(V, True):
            return [Sell(q["id"]) for q in held]
        if V.amt(p["rcode"]) is None:
            return []
        lw = p["rw"] / p["lots"]
        # 오늘 다른 자리(지금 규칙 자리)는 장 끝에 이미 팔렸다
        others = [q for q in V.positions() if q["code"] != p["rcode"]]
        free = min(1.0 - sum(q["w"] for q in others), self.p["cap"]) - len(held) * lw
        out = []
        k = p["lots"] - len(held)
        while k > 0 and free + 1e-9 >= lw:
            out.append(Buy(p["rcode"], lw, None, tag="rest"))
            free -= lw
            k -= 1
        return out


def make(p):
    return R(dict(BASE, **p))
