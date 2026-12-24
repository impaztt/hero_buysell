"""t4_x3 후보 1 — 퇴직연금: 지금 규칙(KODEX 코스닥150 229200, 70% × 출렁임) + 늘 30% CD금리 ETF + 노는 위험자산 자리(최대 70%)에 미국 S&P500 원화 ETF를 늘 들고 있기.
S&P 몫은 us_c × min(1, 10% ÷ 직전 20일 1년 환산 출렁임). 하는 날 9시 1분에 모자란 만큼만 S&P를 팔아 229200을 사고, 장 끝에 다시 S&P를 산다(낮은 코스닥, 밤은 미국).
위험자산 합은 늘 70% 안이다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x3_core as X

PARAMS = dict(X.DEF, code="229200", frac=0.7, nb_k=99.0, nb_code="229200", keep=0.3, us_c=0.7, swap=True)
# a · g는 주지 않는다 = 그해의 기준(collect/data/rethink.json, 그해 앞의 자료로 고른 값). 코어를 얹은 합으로 a · g를 다시 고르면 낮 층의 기준이 코어의 우연에 흔들린다.
GRID = {"us_c": [0.7, 0.35, 0.0]}


def make(p):
    return X.S(dict(X.DEF, **p))
