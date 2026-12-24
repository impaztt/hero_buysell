"""k3 2바퀴 후보 1(2026-12-22): k3_deep(깊게 빠진 과매도) + 무너지는 날 대책 둘. 계산은 k3_r2_core.py.
  ① 간격: 들고 있는 묶음 가운데 가장 낮게 산 값보다 0.05 × vol5(직전 5일 하루 폭) % 넘게 아래일 때만 또 산다(같은 높이에 겹쳐 물리지 않기).
  ② 본전 낮추기: 산 뒤 10분 안에 +0.5%에 안 팔리면 지정가를 본전(산 값 + 수수료를 넘는 첫 칸)으로 낮춘다. 손절 · 시간 정리는 없다(넣으면 나빠짐).
묶음 크기 기본 20(묶음 하나 = 계좌 20%, 동시에 5묶음까지 = 계좌 100%)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_r2_core as _C  # noqa: E402
PARAMS = dict(_C.PARAMS, sp_z=0.05, be=10, size=20.0)
def make(p):
    return _C.make(dict(PARAMS, **p))
