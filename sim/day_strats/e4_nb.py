"""지금 규칙 + 밤 반등: 코스닥150레버리지가 그날 크게 빠진 날(종가 − 어제 종가 < −k × 직전 5일 하루 폭) 장 끝에 사서 다음 날 시가 단일가에 판다.
하는 날 base는 9시 1분에 사므로 시간이 겹치지 않는다. 넣는 돈은 출렁임에 맞춤."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740")
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0]}


def make(p):
    return C.S(dict(C.BASE, **p))
