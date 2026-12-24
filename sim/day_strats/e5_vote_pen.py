"""e5_vote를 퇴직연금 KODEX 코스닥150(229200) 70%로(판단 · GRID는 같다)."""
from sim.day_strats.e5_vote import GRID, S  # noqa: F401

PARAMS = {"code": "229200", "frac": 0.7, "vt": True, "a": 0.58, "g": 0.5, "v": 0.55}


def make(p):
    return S(p)
