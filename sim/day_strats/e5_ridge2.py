"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
e5 후보 A: 지금 규칙(오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭) 또는 모델 예측 > c 이면 9시 1분쯤 사서 종가에 판다.

모델은 e5_ridge.py와 같은 파일을 읽는다(Y년 예측은 Y년 1월 1일 앞의 날들로만 배운 Ridge, sim/day_strats/e5_model.py).
a · g도 GRID에 넣어 지금 규칙 자체도 해마다 다시 고른다(base_cal2의 GRID 가운데 고른 적 있는 값 둘 · 셋). c = 99면 지금 규칙만.
넣는 돈은 출렁임에 맞춤(vt). 2020년은 모델 예측이 없어 지금 규칙만.
"""
from sim.day_eval import Buy
from sim.day_strats.e5_ridge import preds

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "ridge", "c": 0.4, "a": 0.58, "g": 0.5}
GRID = {"c": [0.2, 0.4, 0.7, 1.0, 99.0], "a": [0.55, 0.58], "g": [0.5, 0.8, 99.0]}


class S:
    def __init__(self, p):
        self.p = p

    def go(self, day, V):
        x = preds(self.p["model"]).get(day)
        if x is not None and x > self.p["c"]:
            return True
        P = V.pup()
        if not P or P.get("pup2") is None:
            return False
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        return P["pup2"] >= self.p["a"] or gz >= self.p["g"]

    def at_open(self, day, V):
        if not self.go(day, V):
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5r2")]


def make(p):
    return S(p)
