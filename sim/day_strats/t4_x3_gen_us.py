"""t4_x3 후보 2 — 일반 계좌: 지금 추천(233740 낮 층 + 밤 층 B 절반) + 노는 돈에 미국 S&P500 원화 ETF를 늘 들고 있기(us_c × min(1, 10% ÷ 직전 20일 출렁임)).
하는 날 9시 1분 · 밤 층이 걸린 장 끝에는 모자란 만큼만 S&P를 팔고, 낮 층이 끝난 장 끝에 다시 산다. S&P ETF 이익에는 15.4% 세금(손실은 깎아 주지 않음)을 시험대가 뗀다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x3_core as X

PARAMS = dict(X.DEF, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5, us_c=0.5, swap=True)
# a · g는 주지 않는다 = 그해의 기준(collect/data/rethink.json, 그해 앞의 자료로 고른 값). 코어를 얹은 합으로 a · g를 다시 고르면 낮 층의 기준이 코어의 우연에 흔들린다.
GRID = {"us_c": [1.0, 0.5, 0.0]}


def make(p):
    return X.S(dict(X.DEF, **p))
