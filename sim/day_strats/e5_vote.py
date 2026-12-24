"""e5 후보(깨끗한 재료만, 밖의 파일 없음): 지금 규칙 또는 '1부 모델 둘이 같이 동의하는 날'.

산다: 오를 가능성(pup2) ≥ a 또는 간격 ≥ g × 하루 폭(지금 규칙)
      또는 (pup ≥ v 그리고 pup_gb ≥ v): pup = 비슷한 날 30일, pup_gb = 얕은 부스팅. 둘 다 pup_233740.json에 이미 있는
      장 시작 판단 값이다(sim/study_dayup.py 1부, 해마다 그 앞의 해로만 배운 값, 밖의 시장 값 없이 두 ETF의 일봉 · 요일만).
v = 99면 지금 규칙만. 넣는 돈은 출렁임에 맞춤(vt).
"""
from sim.day_eval import Buy

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a": 0.58, "g": 0.5, "v": 0.55}
GRID = {"v": [0.52, 0.55, 0.58, 99.0], "a": [0.55, 0.58], "g": [0.5, 0.8, 99.0]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        go = P["pup2"] >= self.p["a"] or gz >= self.p["g"]
        if not go and P.get("pup") is not None and P.get("pup_gb") is not None:
            go = P["pup"] >= self.p["v"] and P["pup_gb"] >= self.p["v"]
        if not go:
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5vote")]


def make(p):
    return S(p)
