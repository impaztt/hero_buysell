"""x4 후보 1의 가장 단순한 판(일반 계좌): 지금 추천에서 ①만 — B 밤인데 미국도 단기 과매도(RSI2 < 20)면 넣는 돈을 절반 → 전부(× 출렁임 비율). 새 거래는 하나도 없다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x4_core as X

PARAMS = dict(X.BASE, us_boost=2.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "us_boost": [2.0, 1.0]}


def make(p):
    return X.S(dict(X.BASE, **p))
