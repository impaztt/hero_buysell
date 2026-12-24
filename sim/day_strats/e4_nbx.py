"""지금 규칙 + 밤 반등(넓은 판): 장 끝에 '시장이 크게 빠진 날'이면 233740을 사서(출렁임 비율) 다음 날 시가 단일가에 판다.
'크게 빠진 날' = 코스닥 지수(nb_src KOSDAQ) 또는 코스닥 · 코스피 둘 다(BOTH)가 그날 −k × 지수의 직전 5일 하루 폭보다 더 빠짐,
nb_vix > 0이면 그날 앞의 미국 장 VIX 종가가 그 이상일 때만. 기준 · base의 a · g는 --wf가 해마다 그 앞의 해들로 고른다(144조합)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="BOTH", nb_vix=0.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0], "nb_src": ["KOSDAQ", "BOTH"]}


def make(p):
    return C.S(dict(C.BASE, **p))
