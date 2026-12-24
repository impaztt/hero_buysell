"""x4 참고용(후보 아님 — 2022-01 ~ 2025-06 wf에서 줄어든 폭 −14.2%, 2022 · 2025 상반기 마이너스). 퇴직연금, 시장에 맡기기: 지금 추천(229200 70% + 늘 30% CD) + 쉬는 날 · 밤에 노는 위험자산 70%를 TIGER 미국S&P500(360750)에 맡김.
  신호가 아니라 미국 시장에 돈을 두는 것(베타)이라 미국이 내리면 같이 내린다(2022년 −4 ~ −8%). 하는 날 9시 1분에 팔고 229200을 산다. 다음 날 시가 단일가에 다시 산다.
  park_trend > 0이면 그 ETF가 n일 평균 위일 때만. night=True면 후보 2의 밤 층도 같이."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x4_core as X

PARAMS = dict(X.BASE, code="229200", frac=0.7, nb_code="229200", nb_k=99.0, nb_frac=0.35, u_code="229200", u_frac=0.7, keep=0.3, park="360750", us_boost=2.0)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "park_trend": [0, 200], "nb_k": [0.8, 99.0]}


def make(p):
    return X.S(dict(X.BASE, **p))
