"""e5 시험: e5_stk와 같은 규칙, 쌓은 모델만 stk10(pup2 · pupk2 · oc60 · on20 · kq_r60 · turn1 · vix_chg · gapz · kq_rv20 · kb10_r20)."""
from sim.day_strats.e5_stk import GRID, S  # noqa: F401

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "stk10", "p": 0.58, "a": 0.58, "g": 0.5}


def make(p):
    return S(p)
