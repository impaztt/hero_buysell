"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
e5_ridge2_ng를 퇴직연금 KODEX 코스닥150(229200) 70%로(판단 · GRID는 같다)."""
from sim.day_strats.e5_ridge2 import GRID, S  # noqa: F401

PARAMS = {"code": "229200", "frac": 0.7, "vt": True, "model": "ridge_ng", "c": 0.4, "a": 0.58, "g": 0.5}


def make(p):
    return S(p)
