"""k3 후보 3(2026-12-22): 후보 1의 깊이를 종목 자신의 값 대신 '같은 지수 1배 ETF × 2'의 30분 등락으로 잰다
(122630 ↔ KODEX 200 069500, 233740 · 233160 ↔ KODEX 코스닥150 229200). 시장 전체가 30분 동안 0.3 × (이 종목 직전 5일 하루 폭) 넘게
빠진 뒤의 과매도만 산다. 1분 종가 한 번의 체결 잡음(특히 거래가 적은 233160)에 덜 흔들리는 대신, 이 종목만의 하락은 놓친다.
나머지(RSI14 ≤ 25, 폭 ≥ 0.6%, 반등 0.1%, 익절 0.5%, 장 끝 정리)는 후보 1과 같다. 계산은 k3_knife.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_knife as _K  # noqa: E402

PARAMS = dict(_K.PARAMS, rsi_max=25.0, vola_min=0.6, broad_src="rf", broad_z=0.3, vol_src="own", up_pct=0.1, g_pct=0.5)


def make(p):
    return _K.make(dict(PARAMS, **p))
