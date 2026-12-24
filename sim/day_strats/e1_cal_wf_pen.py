"""e1 변형: e1_cal_wf_pen (e1_core 설명 참고)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'pre': 'wk2', 'tom': True, 'code': '229200', 'frac': 0.7}
GRID = dict(BASE_GRID, pre=[None, "wk2"], tom=[False, True])


def make(p):
    return _make(p)
