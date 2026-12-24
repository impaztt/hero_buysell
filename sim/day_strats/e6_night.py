"""e6 곁가지: 하는 날 산 것을 종가에 팔지 않고 다음 날 시가 단일가에 판다(nx=1) — 분봉에서 찾기 −0.38% · 확인 +1.64%로 갈려 일봉으로 2022 ~ 2025-06을 잰다.
nx = 0이면 base_cal2와 같다(--wf가 해마다 고른다)."""
from sim.day_eval import Buy

PARAMS = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True, "nx": 1}
GRID = {"a": [0.50, 0.55, 0.58, 0.60, 1.01], "g": [0.5, 0.6, 0.8, 99.0], "nx": [0, 1]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None or V.positions():
            return []
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if P["pup2"] >= a or gz >= g:
            w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
            return [Buy(self.p["code"], w, "close" if not self.p["nx"] else ("open", 1), tag="night")]
        return []


def make(p):
    return S(p)
