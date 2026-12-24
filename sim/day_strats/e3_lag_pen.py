"""e3 후보(퇴직연금): 기본 규칙(낮, KODEX 코스닥150 229200 70%) + '늦게 닫는 시장' 밤 들기 70%. 설명은 e3_lag · e3_lagcore."""
from sim.day_strats.e3_lagcore import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, code="229200", frac=0.7, nfrac=0.7, a=0.58, g=0.5, lag_groups=["hkt"], lag_up=0.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "lag": [False, True],
        "lag_groups": [["hkt"], ["hkt", "hscei"], ["hkt", "hscei", "csi", "ind"]], "lag_up": [0.0, 0.3]}
