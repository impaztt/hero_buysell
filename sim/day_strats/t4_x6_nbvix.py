"""x6 후보 1(일반): 지금 규칙 + 밤 층 B의 크기를 국면(앞날 VIX)에 따라 두 단으로.

코스닥 지수가 직전 5일 폭의 nb_k배 넘게 빠진 날, 앞날 VIX가 20 미만이면 안 하고, 20 ~ 25면 f1, 25 이상이면 f2만큼(× 출렁임 비율)
장 끝에 233740을 사서 다음 날 시가 단일가에 판다. f1 = f2 = 0.5가 지금 추천이다. a · g · nb_k · f1 · f2는 --wf가 해마다 앞의 해로 고른다.
근거(2025-06까지): 내린 날 밤의 반등은 코스피200 지수 2007 ~ 2018년에 VIX 20 ~ 25에서 0, 25 이상에서 +0.6%/밤(2배)이었고 2018 ~ 2025년 ETF에서도 25 이상이 두 배쯤 컸다.
  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t4_x6_nbvix.py --wf --procs 3
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x6_lib as L

PARAMS = dict(L.BASE, f1=0.5, f2=1.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2], "f1": [0.0, 0.5], "f2": [0.5, 1.0]}
make = L.make
