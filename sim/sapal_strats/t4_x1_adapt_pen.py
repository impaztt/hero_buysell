"""장중에 다시 판단 A의 퇴직연금판 — t4_x1_adapt.py와 같은 계산에 레버리지를 빼고(1배 국내 주식형만) 주식형 한도 70% 안에서 한다.

uv run --with numpy==2.5.5 python sim/sapal_strats/t4_x1_adapt_pen.py [--hist] [--base <기준선 json> --cap 0.7] [--json 파일]
퇴직연금 계좌에서 그날 사서 그날 파는 것과 API 주문이 되는지는 확인되지 않았다.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x1_core as C
import t4_x1_adapt as A

PARAMS = dict(A.PARAMS, lev=False, frac=0.7)

if __name__ == "__main__":
    a = C.cli(__doc__); p = dict(PARAMS, **json.loads(a.params))
    P = C.Panel(a.delay)
    C.score(P, A.weights(P, p), a, "오후 다시 판단 A 퇴직연금판 " + json.dumps(p, ensure_ascii=False))
