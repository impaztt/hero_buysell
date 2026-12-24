"""e1 변형: e1_tom (e1_core 설명 참고)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'tom': True}
GRID = dict(BASE_GRID)


def make(p):
    return _make(p)
