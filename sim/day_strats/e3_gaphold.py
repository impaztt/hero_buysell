"""e3 후보: 기본 규칙 + 크게 올라 시작해 산 날은 며칠 들고 간다(N번째 날 아침 시가 단일가에 판다, 그 사이 신호가 나면 다시 센다).
오를 가능성으로만 산 날은 그날 종가(또는 하룻밤). 손절은 직전 5일 하루 폭의 배수. 매개변수는 --wf로 해마다 앞의 해들로 고른다."""
from sim.day_strats.e3_core import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, a=0.58, g=0.5, hold_gap=3, hold_pup=None)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "hold_gap": [None, 2, 3, 5, 8], "hold_pup": [None, 1], "stopk": [None, 1.5]}
