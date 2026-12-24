"""e1 변형: e1_kospi200 (e1_core 설명 참고)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'kcode': '069500'}
GRID = dict(BASE_GRID, ka=[None, 0.55, 0.58, 0.62])


def make(p):
    return _make(p)
