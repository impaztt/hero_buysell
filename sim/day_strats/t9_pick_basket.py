"""팀 9 · pick: 판정은 지금 규칙(base_cal2) 그대로, 그날 '무엇을' 사는지만 바꾼다. 9시 1분쯤 사서 종가 단일가에 판다. 주문 없음.

  codes   "233740,122630" 처럼 쉼표로 이은 종목
  shares  "0.5,0.5" 종목마다의 몫(합 = frac에 곱해진다). 비우면 똑같이 나눔
  frac    계좌에서 낮 층에 쓰는 비율(일반 1.0, 퇴직연금 0.7)
  vt      True면 종목마다 자기 출렁임 비율(V.vw)을 곱한다
  leg_g   판정이 '간격만'(G)인 날에 대신 살 종목(비우면 codes 그대로). leg_p는 '오를 가능성만'(P)인 날
  살 수 없는 종목(자료 없음 · 거래대금 미달)의 몫은 쉰다(다른 종목으로 옮기지 않는다).

  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_pick_basket.py --params '{"codes":"233740,122630","shares":"0.5,0.5"}'
  … --account pen --params '{"codes":"229200,091160,305720,139260,244580","frac":0.7}'

첫 바퀴 결과(2022-01 ~ 2025-06, sim/t9/pick_run1.py): 미리 정한 묶음 어느 것도 233740(일반) · 229200(퇴직연금) 하나를 이기지 못했다.
"""
from sim.day_eval import Buy

PARAMS = {"codes": "233740", "shares": "", "frac": 1.0, "vt": True, "a": None, "g": None, "leg_g": "", "leg_p": ""}
GRID = {}


class S:
    def __init__(self, p):
        self.p = p
        self.codes = [c for c in str(p["codes"]).split(",") if c]
        sh = [float(x) for x in str(p["shares"]).split(",") if x]
        self.shares = sh if len(sh) == len(self.codes) else [1.0 / len(self.codes)] * len(self.codes)

    def leg(self, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return None
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return None
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        p, q = P["pup2"] >= a, (g is not None and gz >= g)
        return ("PG" if p and q else "P" if p else "G") if (p or q) else None

    def at_open(self, day, V):
        leg = self.leg(V)
        if not leg:
            return []
        alt = self.p["leg_g"] if leg == "G" else self.p["leg_p"] if leg == "P" else ""
        pairs = [(alt, 1.0)] if alt else list(zip(self.codes, self.shares))
        return [Buy(c, self.p["frac"] * s * (V.vw(c) if self.p["vt"] else 1.0), "close", tag="t9pick") for c, s in pairs]


def make(p):
    return S(p)
