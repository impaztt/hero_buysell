"""지금 규칙 + 쉬는 날(그리고 밤)의 남는 돈을 CD금리 ETF(TIGER CD금리투자KIS 357870)에 맡김. 하는 날 9시 1분에 팔고 남은 돈은 다시 맡긴다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, park=C.CDPOOL)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0]}


def make(p):
    return C.S(dict(C.BASE, **p))
