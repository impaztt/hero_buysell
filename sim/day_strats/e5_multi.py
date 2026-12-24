"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
e5 시험: 종목 묶음마다 따로 맞히는 모델. 코스닥150레버리지(233740: 지금 규칙 또는 ridge > c)와
코스피 레버리지(122630: 그 종목을 맞히게 따로 배운 ridge_122630 > c2)를 각각 판정하고, 둘 다면 반씩 나눠 넣는다.
모델 예측은 e5_model.py의 파일(Y년 예측은 Y년 1월 1일 앞의 날로만 배움). 넣는 돈은 종목마다 출렁임에 맞춤(vt).
"""
from sim.day_eval import Buy
from sim.day_strats.e5_ridge import preds

PARAMS = {"code": "233740", "code2": "122630", "frac": 1.0, "vt": True, "c": 0.7, "c2": 0.5, "a": 0.58, "g": 0.5}
GRID = {"c": [0.4, 0.7, 99.0], "c2": [0.3, 0.5, 0.7, 99.0], "g": [0.5, 0.8]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        x = preds("ridge").get(day)
        x2 = preds("ridge_" + self.p["code2"]).get(day)
        go1 = P["pup2"] >= self.p["a"] or gz >= self.p["g"] or (x is not None and x > self.p["c"])
        go2 = x2 is not None and x2 > self.p["c2"] and V.open(self.p["code2"]) is not None
        out = []
        share = 0.5 if (go1 and go2) else 1.0
        for ok, code in ((go1, self.p["code"]), (go2, self.p["code2"])):
            if ok:
                w = share * self.p["frac"] * (V.vw(code) if self.p["vt"] else 1.0)
                out.append(Buy(code, w, "close", tag="e5m"))
        return out


def make(p):
    return S(p)
