"""k5 2바퀴 후보: 날마다 다시 배우는 릿지 회귀로 '깊이 빠진 반등 신호'를 고른다(1분봉 시험대용, 공용 계산은 k5_r2_core.py).

생각: 'RSI 30 이하'처럼 하나로 박지 않는다. 넓게 거른 신호(RSI14 ≤ 35 · 직전 10분 폭 ≥ 0.4% · 30분 고점에서 그 종목 직전 5일 하루 폭의
0.2배 넘게 빠짐)마다, 세 종목의 그날 앞의 신호들이 실제로 어떻게 끝났는지(+2% 지정가 아니면 20분 뒤 시장가, 비용 뺌)를 릿지 회귀로 배우고,
오늘 그 신호의 예측 손익이 thr% 이상일 때만 산다. 5거래일마다 다시 배운다(처음 20거래일은 배울 자료만 모음).
배운 '정답지'(2025-12 ~ 2026-03으로 배운 계수, 표준화 기준): 직전 10분 폭이 클수록 · 그날 범위의 아래쪽일수록 · 평소 하루 폭이 클수록 ·
지수가 30분 동안 더 빠졌을수록 · 이른 시각일수록 낫다. 날마다 다시 배우므로 계수는 바뀐다.
thr: 12 ~ 03 결과로 0.4를 정해 04 ~ 06에 처음 대 봤고(233740 −0.00%), 04 ~ 06의 이웃 값(0.3 ~ 0.6)을 본 뒤 두 기간 모두 세 종목 플러스인
0.4 ~ 0.6의 가운데 0.5로 바꿨다. 그래서 thr 0.5의 04 ~ 06은 깨끗한 첫 대보기가 아니다(collect/data/sapal_team3/k5/r2/t20.py).
  SAPAL_MIN_LOCK=20260630 uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.sapal_min sim/sapal_strats/k5_r2_ridge.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k5_r2_core as C  # noqa: E402

FEATS = ["rsi14", "rsi5", "z_dd30", "z_leg", "z_r_open", "z_dd_hi", "z_vola10", "vola10", "tod", "since_hi30", "pos", "i_r30", "rs_10", "vol5own"]
PARAMS = {"feats": FEATS, "pre": {"rsi_max": 35.0, "vola_min": 0.4, "z_max": -0.2}, "g": 2.0, "K": 20, "model": "ridge", "thr": 0.5,
          "W": 999, "R": 5, "mt": 20, "maxday": 0, "size": 1.0, "min_rows": 200, "codes": C.CODES}


def make(p):
    return C.make(dict(PARAMS, **p))
