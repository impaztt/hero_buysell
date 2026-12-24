"""퇴직연금판: 지금 규칙(KODEX 코스닥150 229200, 70% × 출렁임) + 늘 30%를 CD금리 ETF에(keep) + 밤 반등(미국이 불안할 때만, e4_nbv와 같은 판정,
장 끝에 229200을 70% × 출렁임만큼 사서 다음 날 시가 단일가에 판다)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="229200", frac=0.7, nb_k=0.8, nb_code="229200", nb_src="KOSDAQ", nb_vix=20.0, keep=0.3)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0, 25.0], "keep": [0.3]}


def make(p):
    return C.S(dict(C.BASE, **p))
