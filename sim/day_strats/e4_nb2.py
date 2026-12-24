"""지금 규칙 + 밤 반등(e4_nb)에서 '크게 빠진 날'의 기준을 코스닥150레버리지 자체 / 코스닥 지수 가운데 해마다 고르게 한 판.
코스닥 지수판: 오늘 코스닥 지수 종가 ÷ 어제 종가 − 1 < −k × 지수의 직전 5일 하루 폭이면 장 끝에 233740을 사서 다음 날 시가 단일가에 판다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ")
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_src": ["self", "KOSDAQ"]}


def make(p):
    return C.S(dict(C.BASE, **p))
