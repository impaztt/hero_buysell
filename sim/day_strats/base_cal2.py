"""지금의 새 기본 규칙(§4-39): 시가 뒤 오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭이면 9시 1분쯤 사서 종가에 판다. 넣는 돈은 출렁임에 맞춤.

a · g를 주지 않으면(None) 그해의 기준(rethink.json, 그해 앞의 자료로 고른 값)을 쓴다. GRID는 --wf로 해마다 다시 고를 때.
"""
from sim.day_eval import Buy

PARAMS = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True}
GRID = {"a": [0.50, 0.52, 0.55, 0.58, 0.60, 1.01], "g": [0.4, 0.5, 0.6, 0.8, 99.0]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if P["pup2"] >= a or gz >= g:
            w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
            return [Buy(self.p["code"], w, "close", tag="cal2")]
        return []


def make(p):
    return S(p)
