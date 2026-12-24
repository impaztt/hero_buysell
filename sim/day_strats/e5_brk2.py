"""!! 결과로 치지 않는다(뒤의 정보가 섞임, e5_model.py 맨 위). 거래가 많은 종목만 세는 판은 e5_brk2_liq.py.
e5 시험 B(모델 없음): 지금 규칙(오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭) 또는 (오를 가능성 ≥ a2 그리고 아침 분위기 br_up ≥ b).

br_up = 국내 시장지수 · 업종 · 테마 ETF(구분 1 · 2) 가운데 오늘 시가가 어제 종가보다 0.1% 넘게 높게 열린 비율(e5_brk.py의 br_up).
시험대 안에서 그날 시가와 어제 종가로만 계산한다(밖의 파일 없음). b = 9면 지금 규칙만. 넣는 돈은 출렁임에 맞춤(vt).
"""
from sim.day_eval import Buy
from sim.day_strats.e5_brk import br_up

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a": 0.58, "g": 0.5, "a2": 0.52, "b": 0.7, "liq": 0.0, "nmin": 30}
GRID = {"a": [0.55, 0.58], "g": [0.5, 0.8, 99.0], "a2": [0.50, 0.52], "b": [0.6, 0.7, 9.0]}


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        go = P["pup2"] >= self.p["a"] or gz >= self.p["g"]
        if not go and self.p["b"] < 5 and P["pup2"] >= self.p["a2"]:
            bu = br_up(V, self.p["liq"], self.p["nmin"])
            go = bu is not None and bu >= self.p["b"]
        if not go:
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5brk2")]


def make(p):
    return S(p)
