"""팀 9 · scale S7(§ 등록부 collect/data/team9/scale/registry.md): 연달아 잃은 · 번 뒤의 돈 크기. 주문 없음.

지금 규칙(base_cal2)과 같은 날에 같은 값으로 산다. 다만 앞의 '산다'인 날 n번이 연달아 손실(kind "L") · 이익("W")이면
이번 산 날의 넣는 비율에 m을 곱한다(한도 frac 안. m = 0이면 그날은 안 산다. 안 산 날의 결과도 '샀다면'으로 이어서 센다).
m = 1.0이면 지금 규칙과 같다.

찾는 기간(일봉 2021-01 ~ 2025-06, 233740 132일) 결과: 13가지 가운데 같은 돈 기준선을 t 1.5 넘게 이긴 것은 하나
(연달아 두 번 이긴 뒤 절반, +9.6%p · t 1.5, base보다는 −9.8%p)이고 122630에서는 반대 부호다. 올릴 근거 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_scale_streak.py --from 20210101 --params '{"kind": "L", "n": 2, "m": 0.0}'
  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_scale_streak.py --wf
"""
from sim.day_eval import FEE, SLIP_K, Buy, half_tick

PARAMS = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True, "kind": "L", "n": 2, "m": 1.0}
GRID = {"kind": ["L", "W"], "n": [1, 2, 3], "m": [0.0, 0.5, 1.5, 1.0]}


class S:
    def __init__(self, p):
        self.p = p
        self.hist = []          # 앞의 '산다'인 날들의 결과(샀다면, 종가에 팔았을 때의 비율)
        self.pend = None        # 오늘 산 값(모델)

    def at_open(self, day, V):
        p = self.p
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        plan = V.plan() or {}
        a = p["a"] if p["a"] is not None else plan.get("a")
        g = p["g"] if p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if not (P["pup2"] >= a or (g is not None and gz >= g)):
            return []
        w = p["frac"] * (V.vw(p["code"]) if p["vt"] else 1.0)
        n = int(p["n"])
        if len(self.hist) >= n and all((x <= 0) if p["kind"] == "L" else (x > 0) for x in self.hist[-n:]):
            w = min(p["frac"], w * p["m"])
        o = V.open(p["code"])
        if o:
            v5 = V.vol5(p["code"]) or 3.0
            self.pend = o * (1 + (SLIP_K * v5 + half_tick(o)) / 100)
        return [Buy(p["code"], w, "close", tag="streak")] if w > 1e-9 else []

    def at_close(self, day, V):
        if self.pend:
            c = V.close(self.p["code"])
            if c:
                self.hist.append(c * (1 - FEE / 100) / (self.pend * (1 + FEE / 100)) - 1)
            self.pend = None
        return []


def make(p):
    return S(p)
