"""!! 결과로 치지 않는다: 모델 재료의 아침 분위기(br_*)에 거래가 적은 ETF의 9시 뒤 첫 체결 '시가'가 섞여 뒤의 정보가 들어갔다(e5_model.py 맨 위). 깨끗한 판은 e5_ridge2_nb.py · e5_stk.py · e5_vote.py.
e5 후보: 아침 분위기(상장 ETF 전체의 시가 간격) · 국면 재료를 더한 모델로 날을 고른다.

판단: 9시 시가가 찍힌 뒤 모델의 '그날 9시 1분에 사서 종가에 팔면 남는 몫'(%, 비용 · 수수료 뺀 값의 예측) > c 이면 산다.
  mode "only"     모델만
  mode "or_base"  모델 또는 지금 규칙(오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭, a · g는 rethink.json의 그해 값)
넣는 돈은 지금 규칙과 같이 출렁임에 맞춤(vt).
모델의 예측은 sim/day_strats/e5_model.py가 미리 낸 파일(pred_<LOCK>.json)을 읽는다: Y년의 예측은 Y년 1월 1일 앞의 날들로만 배웠다.
2020년은 배울 날이 모자라 예측이 없다(그해는 'only'면 사지 않음, 'or_base'면 지금 규칙만).
DAY_EVAL_LOCK가 20250630 이하면 잠근 판(pred_20250630.json), 아니면 pred_99999999.json(검증하는 사람이 E5_LOCK=99999999로 만든 것)을 쓴다.
"""
import json
import os

from sim.day_eval import Buy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "model": "ridge", "c": 0.3, "mode": "only"}
GRID = {"c": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0], "mode": ["only", "or_base"]}
_P = {}


def preds(model):
    if model not in _P:
        lock = os.environ.get("DAY_EVAL_LOCK", "")
        tag = "20250630" if lock and lock <= "20250630" else "99999999"
        path = os.path.join(ROOT, "collect", "data", "day_team", "e5", "pred_%s.json" % tag)
        if not os.path.exists(path):
            raise SystemExit("예측 파일이 없다: %s (E5_LOCK=%s 로 e5_feat.py · e5_model.py를 먼저)" % (path, tag))
        _P.update(json.load(open(path)))
    return _P[model]


def base_go(V):
    P = V.pup()
    if not P or P.get("pup2") is None:
        return False
    plan = V.plan() or {}
    a, g = plan.get("a"), plan.get("g")
    if a is None:
        return False
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    return P["pup2"] >= a or gz >= g


class S:
    def __init__(self, p):
        self.p = p

    def go(self, day, V):
        x = preds(self.p["model"]).get(day)
        m = x is not None and x > self.p["c"]
        if self.p["mode"] == "or_base":
            return m or base_go(V)
        if self.p["mode"] == "and_base":
            return m and base_go(V)
        return m

    def at_open(self, day, V):
        if not self.go(day, V):
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5")]


def make(p):
    return S(p)
