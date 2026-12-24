"""e5 시험: 시장 국면(코스닥 지수 20일 출렁임이 지난 1년의 가운데 값보다 큰가)에 따라 오를 가능성 기준을 바꾼다.

출렁이는 국면이면 a_hv, 잠잠한 국면이면 a_lv(1.01이면 그 국면에서는 오를 가능성으로 사지 않음). 간격 ≥ g × 하루 폭은 그대로.
국면은 어제까지의 지수 종가로만 정한다(V.index). 넣는 돈은 출렁임에 맞춤(vt).
"""
import math
import statistics as st

from sim.day_eval import Buy

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a_hv": 0.55, "a_lv": 0.62, "g": 0.5}
GRID = {"a_hv": [0.52, 0.55, 0.58], "a_lv": [0.58, 0.62, 1.01], "g": [0.5, 0.8]}
_RV = {}


def high_vol(V):
    k = V.day
    if k in _RV:
        return _RV[k]
    cl = []
    for j in range(1, 272):
        t = V.index("KOSDAQ", j)
        cl.append(t[3] if t else None)
    cl = [x for x in cl if x][::-1]          # 오래된 것부터
    if len(cl) < 271:
        _RV[k] = None
        return None
    lr = [math.log(cl[i] / cl[i - 1]) for i in range(1, len(cl))]
    rv = [st.pstdev(lr[i - 20:i]) for i in range(20, len(lr) + 1)]
    _RV[k] = rv[-1] >= st.median(rv[-250:])
    return _RV[k]


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        hv = high_vol(V)
        a = self.p["a_hv"] if hv else self.p["a_lv"]
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if not (P["pup2"] >= a or gz >= self.p["g"]):
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5reg")]


def make(p):
    return S(p)
