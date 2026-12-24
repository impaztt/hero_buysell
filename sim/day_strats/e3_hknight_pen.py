"""e3 후보(퇴직연금): 기본 규칙(낮, KODEX 코스닥150 229200 70%) + 밤마다 홍콩 기술주 ETF 70%(종가 → 다음 날 시가 단일가). 설명은 e3_hknight."""
from sim.day_strats.e3_core import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, code="229200", frac=0.7, a=0.58, g=0.5, night="all", ncode="371160", nfrac=0.7, nvt=True)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "night": [None, "all"], "ncode": ["371160", "372330", ["371160", "372330"]]}
