"""t4_x3 후보 3(지켜볼 것) — 퇴직연금: 후보 1 + 공포 뒤 들기(앞날 VIX ≥ 30이면 장 끝에 KODEX 200을 fear_c만큼, 마지막으로 30 이상이던 날부터 40거래일 뒤 아침 시가에 판다).
코스피 지수 1990 ~ 2025-06에서는 뚜렷했지만(26번 중 22번 이익) 시험대 2022 ~ 2025-06에서는 더해도 위험조정 성적이 낫지 않았다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x3_core as X

PARAMS = dict(X.DEF, code="229200", frac=0.7, nb_k=99.0, nb_code="229200", keep=0.3, us_c=0.7, fear_c=0.35, fear_tgt=None, swap=True)
# a · g는 주지 않는다 = 그해의 기준(collect/data/rethink.json, 그해 앞의 자료로 고른 값). 코어를 얹은 합으로 a · g를 다시 고르면 낮 층의 기준이 코어의 우연에 흔들린다.
GRID = {"us_c": [0.7, 0.35, 0.0], "fear_c": [0.35, 0.0]}


def make(p):
    return X.S(dict(X.DEF, **p))
