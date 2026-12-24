"""e1 변형: e1_alt (e1_core 설명 참고)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'alt_code': '229200'}
GRID = dict(BASE_GRID, a2=[0.50, 0.52, 0.55, 9.0])


def make(p):
    return _make(p)
