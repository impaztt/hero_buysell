"""e1 변형: 지금 규칙 + 약하게 끝난 날 밤 들기(종가 무렵에 사서 다음 날 시가 단일가에 판다).

장 끝에 그날 종가가 (고가 − 저가) 범위의 아래쪽 cp 안에 있으면 산다(종가 ± 반 칸 + 0.05% 비용). cp 9 = 안 씀.
"""
from sim.day_strats.e1_core import S as _S, BASE, BASE_GRID
from sim.day_eval import Buy

PARAMS = {"cp": 0.2, "nw": 1.0}
GRID = dict(BASE_GRID, cp=[9.0, 0.1, 0.2, 0.3])


class N(_S):
    def at_close(self, day, V):
        p = self.p
        if p["cp"] >= 1:
            return []
        if any(q["code"] == p["code"] for q in V.positions()):
            return []
        b = V.bar(p["code"], 0)
        if not b or b[1] is None or b[1] <= b[2]:
            return []
        pos = (b[3] - b[2]) / (b[1] - b[2])
        if pos <= p["cp"]:
            return [Buy(p["code"], self.w(V, p["code"]) * p["nw"], ("open", 1), tag="night")]
        return []


def make(p):
    return N(dict(BASE, **p))
