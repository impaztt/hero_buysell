"""x2(과매도 반등) 후보, 퇴직연금판: 229200 70%(지금 규칙) + CD 30%는 그대로, 쉬는 날 노는 70% 가운데 절반으로 나스닥100의 며칠짜리 과매도(TIGER 미국나스닥100 133690)를 산다.
규칙은 t4_x2_usdip.py와 같다(사흘 연속 하락 또는 RSI(2) < 10 → 다음 한국 시가에 사고, 나스닥100이 5일 평균 위로 오면 다음 한국 시가에 판다. 하는 날에는 9시 1분에 모자라는 만큼 판다). 밤 층 없음.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x2_usdip as U  # noqa: E402

PARAMS = dict(U.PARAMS, code="229200", frac=0.7, keep=0.3, nb_k=99.0, sw_code=["133690"], sw_frac=0.5)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0]}
make = U.make
