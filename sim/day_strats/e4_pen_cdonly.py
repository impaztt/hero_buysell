"""퇴직연금판 나눠 보기: 지금 규칙 + 늘 30%를 CD금리 ETF에(keep)만, 밤 반등 없음."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="229200", frac=0.7, nb_k=0.8, nb_code="229200", nb_src="KOSDAQ", keep=0.3)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [99.0], "keep": [0.0, 0.3]}


def make(p):
    return C.S(dict(C.BASE, **p))
