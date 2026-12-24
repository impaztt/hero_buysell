"""e6 곁가지(날 늘리기): 지금 규칙(base_cal2) + '아까운 날'(오를 가능성 ≥ a2, 기준 a 미만)에는 넣는 돈 h배로 9시 1분에 사서 종가.

분봉에서 아까운 날(pup2 ≥ 0.55)의 반만 사기가 찾기 · 확인 두 기간 모두 플러스여서 일봉 시험대로 2022 ~ 2025-06을 잰다.
a2 = 1.01이면 지금 규칙과 같다(--wf가 해마다 고를 수 있게 넣어 둠).
"""
from sim.day_eval import Buy

PARAMS = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True, "a2": 0.55, "h": 0.5}
GRID = {"a2": [0.50, 0.52, 0.55, 1.01], "h": [0.5, 1.0]}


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
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        if P["pup2"] >= a or gz >= g:
            return [Buy(self.p["code"], w, "close", tag="cal2")]
        if P["pup2"] >= self.p["a2"]:
            return [Buy(self.p["code"], w * self.p["h"], "close", tag="near")]
        return []


def make(p):
    return S(p)
