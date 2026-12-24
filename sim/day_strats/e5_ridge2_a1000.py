"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
튼튼함 확인용: e5_ridge2와 같은 규칙, 모델만 ridge_a1000(세기만 다름)."""
from sim.day_strats.e5_ridge2 import GRID, S  # noqa: F401

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "ridge_a1000", "c": 0.4, "a": 0.58, "g": 0.5}


def make(p):
    return S(p)
