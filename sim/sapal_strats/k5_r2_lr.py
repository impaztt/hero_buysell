"""k5 2바퀴 후보: 날마다 다시 배우는 로지스틱으로 'k3 깊은 과매도'의 기준을 박지 않고 고른다(1분봉 시험대용, 공용 계산은 k5_r2_core.py).

생각: k3_deep는 RSI14 ≤ 25 · 폭 ≥ 0.6 · 깊이 ≥ 0.4 × 하루 폭으로 기준을 박았다. 여기서는 더 넓게 거른 신호(RSI14 ≤ 35 · 폭 ≥ 0.4 ·
깊이 ≥ 0.15 × 하루 폭)마다 '+0.5% 지정가에 팔리나(못 팔면 장 끝 정리)'를 세 종목의 그날 앞의 신호로 로지스틱으로 배우고,
기댓값 = P(팔림) × (배운 자료의 이긴 평균) + (1 − P) × (진 평균) ≥ thr%일 때만 산다. 5거래일마다 다시 배운다.
  SAPAL_MIN_LOCK=20260630 uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.sapal_min sim/sapal_strats/k5_r2_lr.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k5_r2_core as C  # noqa: E402

FEATS = ["rsi14", "rsi5", "z_dd30", "z_leg", "z_r_open", "z_dd_hi", "z_vola10", "vola10", "tod", "since_hi30", "pos", "i_r30", "rs_10", "vol5own"]
PARAMS = {"feats": FEATS, "pre": {"rsi_max": 35.0, "vola_min": 0.4, "z_max": -0.15}, "g": 0.5, "K": None, "model": "lr", "thr": 0.35,
          "W": 999, "R": 5, "mt": 20, "maxday": 0, "size": 1.0, "min_rows": 200, "codes": C.CODES}


def make(p):
    return C.make(dict(PARAMS, **p))
