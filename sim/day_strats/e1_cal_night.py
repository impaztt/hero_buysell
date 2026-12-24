"""e1 변형: 달력(긴 연휴 앞날 + 그달 첫 거래일) + 약하게 끝난 날 밤 들기"""
from sim.day_strats.e1_night import make as _make, GRID as _G

PARAMS = {"cp": 0.2, "nw": 1.0, "pre": "wk2", "tom": True}
GRID = dict(_G)


def make(p):
    return _make(p)
