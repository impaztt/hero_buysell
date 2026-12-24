"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
e5 후보: e5_ridge와 같은 규칙, 모델만 ridge_ng(이 종목 · 122630의 시가 간격이 들어간 재료를 모두 뺀 판, e5_model.py 설명)."""
from sim.day_strats.e5_ridge import GRID, S  # noqa: F401

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "ridge_ng", "c": 0.3, "mode": "only"}


def make(p):
    return S(p)
