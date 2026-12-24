"""e3 후보(일반 계좌): 기본 규칙(낮, 233740) + '늦게 닫는 시장' 밤 들기.
한국 장이 끝날 때 아직 열려 있는 시장(홍콩 · 중국 본토 · 인도)을 따르는 ETF가 오늘 한국 낮에 올랐으면 종가에 사서
다음 날 아침 시가 단일가에 판다(무리마다 거래대금이 가장 큰 ETF 하나, 레버리지 · 커버드콜 · 선물 뺌). 자세한 것은 e3_lagcore.
무리 · 기준 · 켜고 끄기는 --wf로 해마다 앞의 해들로 고른다."""
from sim.day_strats.e3_lagcore import DEFAULT, make  # noqa: F401
PARAMS = dict(DEFAULT, a=0.58, g=0.5, lag_groups=["hkt"], lag_up=0.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "lag": [False, True],
        "lag_groups": [["hkt"], ["hkt", "hscei"], ["hkt", "hscei", "csi", "ind"]], "lag_up": [0.0, 0.3]}
