"""e3 후보: 기본 규칙 + 크게 올라 시작해 산 날은 전날 종가가 tma일 평균 위일 때만 며칠 들고 간다
(N번째 날 아침 시가 단일가에 판다, 그 사이 신호가 나면 다시 센다). 그 밖에는 기본 규칙처럼 그날 종가에 판다."""
from sim.day_strats.e3_core import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, a=0.58, g=0.5, hold_gap=5, hold_pup=None, tma=60)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "hold_gap": [None, 3, 5, 8], "tma": [20, 60]}
