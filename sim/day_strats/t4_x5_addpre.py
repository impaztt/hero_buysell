"""x5 후보 2 '오르면 더 산다 + 확실한 날은 9시 전에 미리 산다'(일반 계좌): 후보 1(t4_x5_add.py)에, 장 시작 전에 아는 것만으로 낸 '산다가 될 확률' P(go) ≥ pre인 날은
시가 단일가에 사고(늦게 사는 비용 없음) 9시 판정이 '쉰다'면 9시 1분쯤 되판다. P(go)는 collect/data/team4/x5/pgo.json(t4_x5_pgo.py로 만든다)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x5_core as K

PARAMS = dict(K.BASE, ag="rec", nb_k=0.8, add_k=0.4, pre=0.7)
GRID = {"add_k": [0.2, 0.3, 0.4, 0.5, 0.75, 99.0], "add_vk": [99.0, 2.0], "pre": [0.6, 0.7, 0.8, 1.01]}


def make(p):
    return K.make(p)
