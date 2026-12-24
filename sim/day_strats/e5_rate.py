"""e5 시험(국면 · 금리): 지금 규칙 또는 (금리가 내리는 국면 그리고 오를 가능성 ≥ a2).

금리 국면 = 국고채10년 ETF(148070)의 어제 종가가 20거래일 앞보다 높음(= 금리 하락). 어제까지의 종가만 쓴다.
a2 = 99면 지금 규칙만. 넣는 돈은 출렁임에 맞춤(vt).
"""
from sim.day_eval import Buy

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a": 0.58, "g": 0.5, "a2": 0.52, "bond": "148070"}
GRID = {"a2": [0.50, 0.52, 0.55, 99.0], "a": [0.55, 0.58], "g": [0.5, 0.8, 99.0]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        go = P["pup2"] >= self.p["a"] or gz >= self.p["g"]
        if not go and self.p["a2"] < 5 and P["pup2"] >= self.p["a2"]:
            h = V.hist(self.p["bond"], 21, "c")
            go = h[0] is not None and h[-1] is not None and h[-1] > h[0]
        if not go:
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5rate")]


def make(p):
    return S(p)
