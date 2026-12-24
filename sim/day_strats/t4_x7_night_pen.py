"""x7 밤 모멘텀의 퇴직연금판: 229200 70% + CD 30% + 밤 모멘텀(레버리지 빼고 위 5개, 코스닥 > 20일 평균일 때만). --account pen"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x7_night as N

PARAMS = dict(N.PARAMS, code="229200", frac=0.7, nb_code="229200", nb_k=99.0, nb_frac=1.0, keep=0.3, nm_frac=0.35)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [99.0], "keep": [0.0, 0.3]}


def make(p):
    return N.S(dict(PARAMS, **p))
