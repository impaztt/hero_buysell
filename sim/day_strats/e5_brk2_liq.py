"""e5 확인: e5_brk2와 같은 규칙인데 아침 분위기를 직전 20일 평균 거래대금 50억 원 넘는 ETF(구분 1 · 2)만으로 센다(10개 이상일 때).
이 종목들은 9시 시가 단일가에 체결된다고 본다. 아침 분위기의 이점이 '뒤의 정보가 섞인 시가' 때문인지 확인하려고.
"""
from sim.day_strats.e5_brk2 import GRID, S  # noqa: F401

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a": 0.58, "g": 0.5, "a2": 0.52, "b": 0.7, "liq": 50.0, "nmin": 10}


def make(p):
    return S(p)
