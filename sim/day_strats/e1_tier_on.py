"""e1 변형: 확신에 따라 나누기를 켠 채로(오를 가능성 ≥ 0.52 또는 간격 ≥ 0.4 × 하루 폭이면 절반)."""
from sim.day_strats.e1_core import make as _make, BASE_GRID

PARAMS = {"a2": 0.52, "g2": 0.4, "w2": 0.5}
GRID = dict(BASE_GRID)


def make(p):
    return _make(p)
