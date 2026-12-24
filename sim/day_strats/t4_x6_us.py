"""x6 후보 2(일반): 후보 1 + 노는 돈의 절반을 '미국 시장이 잠잠하게 오르는 국면'에만 S&P500 ETF(TIGER 미국S&P500 360750)에.

국면 문(gate "wf"): 늘 · 200일 평균 위 · 20일 변동이 지난 1년의 80% 아래 · 둘 다 — 넷 가운데 그 앞의 해들(1972 ~)에서 샤프가 가장 높은 것을 해마다 고른다
(2008 ~ 2018년은 200일 평균 위, 2019년부터는 둘 다). 문이 닫히면 다음 시가 단일가에 모두 팔고 현금으로 둔다.
낮 층 · 밤 층이 우선이다: 돈이 모자라면 9시 1분(또는 장 끝)에 모자란 조각만 팔고, 다음 날 시가에 다시 채운다. 같은 돈을 두 번 쓰지 않는다.
  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t4_x6_us.py --wf --procs 3
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x6_lib as L

PARAMS = dict(L.BASE, f1=0.5, f2=1.0, hold="360750", gate="wf", hold_w=0.5, slices=4)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2], "f1": [0.0, 0.5], "f2": [0.5, 1.0]}
make = L.make
