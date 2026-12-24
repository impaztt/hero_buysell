"""비교용: 지금 규칙(base_cal2)을 퇴직연금 KODEX 코스닥150(229200) 70%로. GRID도 같다."""
from sim.day_strats.base_cal2 import GRID, S  # noqa: F401

PARAMS = {"code": "229200", "a": None, "g": None, "frac": 0.7, "vt": True}


def make(p):
    return S(p)
