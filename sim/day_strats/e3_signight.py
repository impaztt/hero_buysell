"""e3 후보: 기본 규칙 + 산 날 종가가 그날 범위 아래쪽(nclv 이하)이면 종가에 다시 사서 다음 날 아침 시가 단일가에 판다(하룻밤).
근거: 코스닥 쪽 ETF는 종가가 범위 위쪽인 밤이 꾸준히 마이너스, 아래쪽인 밤은 최근 몇 해 플러스(2018 ~ 2021은 아님)."""
from sim.day_strats.e3_core import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, a=0.58, g=0.5, night="sig_weak", nclv=0.33)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "night": [None, "sig_weak"], "nclv": [0.33, 0.5]}
