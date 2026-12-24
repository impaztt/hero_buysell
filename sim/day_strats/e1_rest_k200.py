"""e1 변형: e1_rest_k200 — 쉬는 날의 자리(e1_rest 설명 참고)"""
from sim.day_strats.e1_rest import make as _make, GRID as _G

PARAMS = dict({"rcode": "360750", "rw": 1.0, "lots": 4, "ma": 0, "cap": 1.0, "pre": "wk2", "tom": True}, **{'rcode': '069500'})
GRID = dict(_G)


def make(p):
    return _make(p)
