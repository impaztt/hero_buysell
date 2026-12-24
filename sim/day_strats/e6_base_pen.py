"""비교용: base_cal2를 퇴직연금 KODEX 코스닥150(229200) 70%로(--wf는 --params를 쓰지 않아 PARAMS를 바꾼 판)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base_cal2 as B  # noqa: E402

PARAMS = dict(B.PARAMS, code="229200", frac=0.7)
GRID = B.GRID
make = B.make
