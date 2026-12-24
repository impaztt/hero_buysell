"""e1 변형: e1_cal_901_pen — 달력 날도 9시 1분쯤 산다(시가 단일가 대신, 비용을 낸다)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'pre': 'wk2', 'tom': True, 'cal_at': 'open', 'code': '229200', 'frac': 0.7}
GRID = dict(BASE_GRID)


def make(p):
    return _make(p)
