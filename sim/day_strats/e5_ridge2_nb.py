"""e5 후보(깨끗한 판): e5_ridge2와 같은 규칙(지금 규칙 또는 모델 예측 > c), 모델만 ridge_nb(아침 분위기 br_* 없음).
br_*는 거래가 적은 ETF의 '시가'가 9시 뒤 첫 체결이라 뒤의 정보가 섞여 버렸다(e5_model.py 맨 위).
"""
from sim.day_strats.e5_ridge2 import GRID, S  # noqa: F401

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "ridge_nb", "c": 0.4, "a": 0.58, "g": 0.5}


def make(p):
    return S(p)
