"""후보 A의 g 5칸판, 국면 깨짐을 사기 전부터 봄(아직 안 켜졌는데 고점에서 2.5% 빠지면 그날은 안 함, r3 후보 C). 바탕은 sim/sapal_strats/h3_regime.py(매개변수 설명은 그 파일).

사기(켜짐): 그날 첫 체결보다 2% 넘게 올라 있고(from_open >= 2) 누적 평균가 위(vwap >= 0)일 때만 처음 규칙의 신호(직전 저점에서 3칸 오름)로 한 묶음, 산 값 + 5칸에 지정가 매도.
끄기: 그날 고점에서 2.5% 넘게 내려오면 든 묶음을 모두 시장가로 팔고 그날은 그만둔다.
122630은 한 칸이 0.009%라 칸 대신 %(신호 0.38% · 익절 0.63%, 코스닥150레버리지 4천 원대의 3칸 · 5칸과 같은 폭)로 바꾼다.
찾는 날(train)만 보고 골랐다(collect/data/sapal_team2/r3/). 결정에는 그 순간까지의 값만 쓴다.
"""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location("h3_regime", os.path.join(os.path.dirname(os.path.abspath(__file__)), "h3_regime.py"))
H3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H3)

PARAMS = dict(H3.PARAMS, up=3, g=5, on=[["from_open", ">=", 2.0], ["vwap", ">=", 0.0]] + [], off=[["hi_gap", ">=", 2.5]],
              off_day=True, off_armed=False, per={"122630": {"unit": "pct", "up": 0.38, "g": 0.63}})


def make(prm):
    return H3.make(dict(PARAMS, **prm))
