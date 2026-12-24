"""k2 2바퀴 후보 1(2026-12-22): 깊게 털린 과매도(k3_deep)를 사되, 장 시작 30분 안에는 '직전 10분 폭' 조건을 보지 않는다.

까닭(2025-12 ~ 2026-06 1분봉, 레버리지 셋): 폭 조건(직전 10분 1분봉 폭 평균 ≥ 0.6%)은 9:30 뒤에 천천히 흘러내리는 하락을 거른다
(9:30 뒤 · 폭 < 0.6 · 깊이 z ≥ 0.4인 자리는 04 ~ 06 묶음 평균 −0.7 ~ −1.2%). 그런데 장 시작 30분 안에 30분 고점에서 0.4 × 직전 5일 하루 폭
넘게 빠졌다면 그것만으로 이미 빠른 털림이라, 폭이 작아도(조용한 시기) 반등했다. 나머지(RSI14 ≤ 25 · z ≥ 0.4 · 0.1% 반등 신호 · +0.5% 지정가 ·
장 끝 정리)는 k3_deep와 같다. 계산은 k2_r2_flush.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k2_r2_flush as _F  # noqa: E402

PARAMS = dict(_F.PARAMS, vola_from=30)


def make(p):
    return _F.make(dict(PARAMS, **p))
