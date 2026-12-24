"""x5 후보 3 퇴직연금판: 229200 70% × 출렁임 비율 + 늘 30% CD(기준선 e4_pen_cdonly와 산 날이 같다)에, 산 날 오르면 위험자산 한도 70%까지 더 산다 + 확실한 날은 시가 단일가에 미리 산다.
까닭 · 셈은 t4_x5_core.py. --account pen으로 돌린다."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x5_core as K

PARAMS = dict(K.BASE, ag="pen", code="229200", nb_code="229200", frac=0.7, nb_k=99.0, keep=0.3, add_k=0.4, pre=0.7)
GRID = {"add_k": [0.2, 0.3, 0.4, 0.5, 0.75, 99.0], "add_vk": [99.0, 2.0], "pre": [0.6, 0.7, 0.8, 1.01]}


def make(p):
    return K.make(p)
