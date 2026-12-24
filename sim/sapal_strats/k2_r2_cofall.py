"""k2 2바퀴 후보 3(2026-12-22): 후보 2(k2_r2_basket) + 코스닥 레버리지 둘은 '다른 시장(KODEX 레버리지 122630)도 30분 동안 같이 빠졌을 때만' 산다.

까닭: 깊은 과매도 가운데 장 끝까지 물린 묶음은 코스닥만 빠지고 코스피 레버리지는 버티거나 오르던 때에 많았다(넓은 깊은 묶음에서
'다른 시장 30분 등락'의 AUC 0.59 ~ 0.64, 두 기간 · 두 종목 모두 같은 방향, 2026-05-28이 그 예). 시장 전체가 털린 뒤는 되돌아오고,
한 시장만 빠지는 하락(자금이 옮겨 가는 중)은 이어지기 쉽다. 122630에는 쓰지 않는다(다른 시장 = 233740, 효과 없음).
다른 시장 값은 같은 시각까지의 1분봉만 쓴다(없는 분은 앞 값). 계산은 k2_r2_flush.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k2_r2_flush as _F  # noqa: E402

PARAMS = dict(_F.PARAMS, vola_from=30, basket_g=0.5, per={"233740": {"other_max": 0.0}, "233160": {"other_max": 0.0}})


def make(p):
    return _F.make(dict(PARAMS, **p))
