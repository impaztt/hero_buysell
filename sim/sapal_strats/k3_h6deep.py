"""k3 후보 2(2026-12-22): 사용자의 고정 판(h6 · m_base: RSI14 ≤ 30 + 직전 10분 폭 ≥ 0.6%, 저점에서 3칸 반등에 사서 + 5칸)에
'칼 거르기' 하나만 더한 것: 30분 고점에서 내려온 폭 ≥ 0.4 × 이 종목 직전 5일 하루 폭 평균일 때만 산다.
122630은 한 칸(0.003 ~ 0.01%)이 수수료보다 작아 5칸 익절이 수수료를 못 넘으므로 반등 0.1% · 익절 0.2%로 둔다(m_base도 같은 문제).
계산은 k3_knife.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_knife as _K  # noqa: E402

PARAMS = dict(_K.PARAMS, rsi_max=30.0, vola_min=0.6, up=3, g=5, dd30_z=0.4, vol_src="own", per={"122630": {"g_pct": 0.2, "up_pct": 0.1}})


def make(p):
    return _K.make(dict(PARAMS, **p))
