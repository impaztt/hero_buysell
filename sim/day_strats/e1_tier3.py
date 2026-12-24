"""e1 변형: e1_tier3 (e1_core 설명 참고)"""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {'w2': 0.3}
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "a2": [0.50, 0.52, 0.55, 9.0], "g2": [0.3, 0.4, 99.0]}


def make(p):
    return _make(p)
