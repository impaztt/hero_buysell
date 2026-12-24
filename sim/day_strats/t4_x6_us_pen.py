"""x6 후보 3(퇴직연금): 229200 70% 낮 층 + 늘 30% CD + 밤 층(VIX 두 단) + 노는 위험자산 한도의 50%를 국면 문이 열린 동안 S&P500 ETF에.

문 · 순서는 t4_x6_us와 같다. 위험자산 합은 늘 0.7 이하(낮 · 밤 층에 자리가 모자라면 S&P500 조각을 먼저 판다).
  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t4_x6_us_pen.py --wf --account pen --procs 3
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x6_lib as L

PARAMS = dict(L.BASE, code="229200", frac=0.7, nb_code="229200", keep_cd=0.3, f1=0.5, f2=1.0, hold="360750", gate="wf", hold_w=0.5, slices=4)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2], "f1": [0.0, 0.5], "f2": [0.5, 1.0]}
make = L.make
