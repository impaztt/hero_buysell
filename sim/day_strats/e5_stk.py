"""e5 후보(깨끗한 재료만): 지금 규칙(오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭) 또는 쌓은 모델의 확률 ≥ p 이면 9시 1분쯤 사서 종가에 판다.

쌓은 모델 stk4 = 로지스틱(pup2, 233740의 최근 60일 장중 등락 평균 oc60, 간격 ÷ 하루 폭, 전날 밤 VIX 변화) → 그날 순수익 > 0 확률.
Y년의 확률은 Y년 1월 1일 앞의 날(2017년부터)로만 배운 모델(sim/day_strats/e5_model.py → pred_<LOCK>.json).
재료 넷은 2020 ~ 2025-06의 해마다 계수 부호가 같았던 것을 보고 골랐다(맞춘 기간에서 고름). p = 99면 지금 규칙만. 넣는 돈은 출렁임에 맞춤.
"""
from sim.day_eval import Buy
from sim.day_strats.e5_ridge import preds

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "stk4", "p": 0.58, "a": 0.58, "g": 0.5}
GRID = {"p": [0.55, 0.58, 0.60, 0.62, 99.0], "a": [0.55, 0.58], "g": [0.5, 0.8, 99.0]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        x = preds(self.p["model"]).get(day)
        go = P["pup2"] >= self.p["a"] or gz >= self.p["g"] or (x is not None and x >= self.p["p"])
        if not go:
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5stk")]


def make(p):
    return S(p)
