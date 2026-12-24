"""e1 변형: 퇴직연금 229200 70% + 달력 + 약하게 끝난 날 밤 들기"""
from sim.day_strats.e1_night import make as _make, GRID as _G

PARAMS = {"cp": 0.2, "nw": 1.0, "pre": "wk2", "tom": True, "code": "229200", "frac": 0.7}
GRID = dict(_G)


def make(p):
    return _make(p)
