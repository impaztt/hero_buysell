"""x4 탐색용(후보 아님): 값을 --params로 바꿔 보는 판."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x4_core as X
PARAMS = dict(X.BASE)
def make(p):
    return X.S(dict(X.BASE, **p))
