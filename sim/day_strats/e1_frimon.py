"""e1 곁가지: 지금 규칙 + 월요일 휴장 앞의 금요일은 쉰다 + 달력 두 가지."""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {"pre": "wk2", "tom": True, "skip_frimon": True}
GRID = dict(BASE_GRID)


def make(p):
    return _make(p)
