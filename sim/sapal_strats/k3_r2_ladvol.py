"""k3 2바퀴 후보 2: 후보 1(k3_r2_ladder) + 묶음 크기를 출렁임에 맞춤(size × min(1, 앞 60일 하루 폭 가운데 값 ÷ vol5)), 본전 낮추기 30분."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_r2_core as _C  # noqa: E402
PARAMS = dict(_C.PARAMS, sp_z=0.05, be=30, size=20.0, size_mode="vol")
def make(p):
    return _C.make(dict(PARAMS, **p))
