"""퇴직연금판 밤 반등(넓은 판, e4_nbx와 같은 판정): 지금 규칙(KODEX 코스닥150 229200, 70% × 출렁임) + 늘 30%를 CD금리 ETF에(keep)
+ 장 끝에 '시장이 크게 빠진 날'이면 229200을 70% × 출렁임만큼 사서 다음 날 시가 단일가에 판다.
'크게 빠진 날' = 코스닥 지수(KOSDAQ) 또는 코스닥 · 코스피 둘 다(BOTH)가 −k × 지수의 직전 5일 하루 폭보다 더 빠짐, nb_vix > 0이면 VIX도 그 이상.
기준 · base의 a · g는 --wf가 해마다 그 앞의 해들로 고른다(144조합)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="229200", frac=0.7, nb_k=0.8, nb_code="229200", keep=0.3, nb_src="BOTH", nb_vix=0.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0], "nb_src": ["KOSDAQ", "BOTH"]}


def make(p):
    return C.S(dict(C.BASE, **p))
