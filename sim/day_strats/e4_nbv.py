"""지금 규칙 + 밤 반등(미국이 불안할 때만): 코스닥 지수가 그날 크게 빠지고(종가 ÷ 어제 종가 − 1 < −k × 지수의 직전 5일 하루 폭)
그날 앞의 미국 장 VIX 종가가 v 이상이면, 장 끝에 233740을 사서(출렁임 비율) 다음 날 시가 단일가에 판다.
하는 날 base는 9시 1분에 사므로 시간이 겹치지 않는다. k · v · base의 a · g는 --wf가 해마다 그 앞의 해들로 고른다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0, 25.0]}


def make(p):
    return C.S(dict(C.BASE, **p))
