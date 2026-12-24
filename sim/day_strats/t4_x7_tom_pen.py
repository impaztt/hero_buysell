"""x7 후보 1의 퇴직연금판: KODEX 코스닥150(229200) 70% + 30%는 늘 CD금리 ETF + 월말 창(월말-2 종가 -> 월초 2번째 종가). 밤 층은 없음.

  python3 -m sim.day_eval sim/day_strats/t4_x7_tom_pen.py --account pen --wf
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x7_tom as T

PARAMS = dict(T.PARAMS, code="229200", frac=0.7, nb_code="229200", nb_k=99.0, nb_frac=1.0, keep=0.3, tom_frac=0.35)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [99.0], "keep": [0.0, 0.3]}


def make(p):
    return T.S(dict(PARAMS, **p))
