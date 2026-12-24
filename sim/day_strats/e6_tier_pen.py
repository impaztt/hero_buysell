"""e6_tier의 퇴직연금 판(KODEX 코스닥150 229200, 70%)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e6_tier as T  # noqa: E402

PARAMS = dict(T.PARAMS, code="229200", frac=0.7)
GRID = T.GRID
make = T.make
