"""x5 후보 1 '산 날 오르면 더 산다'(일반 계좌): 추천 구성(지금 규칙 + 밤 층 B 절반)과 산 날 · 밤은 똑같다. 산 날 233740이 9시 1분 값 + add_k × 직전 5일 하루 폭에 닿으면
그날 놀던 돈(1 − 출렁임 비율)으로 더 사서 같이 종가에 판다. 익절하지 않고 오르는 날에만 돈을 더 쓴다. 까닭 · 셈은 t4_x5_core.py.
add_k(99 = 안 함) · add_vk(더 산 뒤 합 한도 = add_vk × 출렁임 비율, 99 = 있는 돈 전부)는 --wf가 해마다 앞의 해들로 고른다. 산 날의 기준은 ag="rec"(기준선이 해마다 고른 값)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x5_core as K

PARAMS = dict(K.BASE, ag="rec", nb_k=0.8, add_k=0.4)
GRID = {"add_k": [0.2, 0.3, 0.4, 0.5, 0.75, 99.0], "add_vk": [99.0, 2.0]}


def make(p):
    return K.make(p)
