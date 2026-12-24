"""비교용: 지금 규칙(base_cal2)을 퇴직연금판(KODEX 코스닥150 229200, 70% × 출렁임)으로. GRID는 base_cal2와 같다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="229200", frac=0.7)
GRID = {"a": [0.50, 0.52, 0.55, 0.58, 0.60, 1.01], "g": [0.4, 0.5, 0.6, 0.8, 99.0]}


def make(p):
    return C.S(dict(C.BASE, **p))
