"""지금 규칙 + 쉬는 날 · 밤의 남는 돈을 국내 상장 미국 S&P500 ETF(TIGER 미국S&P500 360750)에 맡김(신호가 아니라 미국 시장에 돈을 두는 것).
하는 날 9시 1분에 팔고 base를 산다. 남은 돈은 CD에. 다음 날 시가 단일가에 다시 산다. park_trend > 0이면 그 ETF가 n일 평균 위일 때만."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C

PARAMS = dict(C.BASE, code="233740", frac=1.0, park="360750", park2=C.CDPOOL)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "park_trend": [0, 100, 200]}


def make(p):
    return C.S(dict(C.BASE, **p))
