"""k4 2바퀴 후보 1: 출렁임에 비례한 익절(3 × 직전 10분 폭) · 30분 뒤 본전 · 하루 폭에 맞춘 간격(0.05 × 하루 폭) · 더 깊이 사는 묶음 2배.
진입은 k3_deep(RSI14 ≤ 25 · 직전 10분 폭 ≥ 0.6% · 30분 고점에서 0.4 × 직전 5일 하루 폭 넘게 빠짐 · 0.1% 반등). 계산과 설명은 k4_r2_space.py.
파는 법 · 묶음 관리 값은 2025-12 ~ 2026-03에 깊이 조건 없는 넓은 진입(RSI ≤ 30)으로 골랐다(collect/data/sapal_team3/k4/r2/의 mg_broad · tg_broad)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k4_r2_space as _S  # noqa: E402

PARAMS = dict(_S.PARAMS, **{"sp": 0.05, "add_mult": 2.0, "gv": 3.0, "K1": 30, "max_units": 15})


def make(p):
    return _S.make(dict(PARAMS, **p))
