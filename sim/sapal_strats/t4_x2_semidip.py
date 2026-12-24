"""x2(과매도 반등) 후보: 쉬는 날 아침, 코스피가 급하게 밀린 자리에서 반도체 레버리지를 사서 30분 뒤에 판다.

방아쇠: KODEX 레버리지(122630)가 직전 30분 고점에서 내려온 폭 ÷ 직전 5일 평균 하루 폭 ≥ z(0.4)가 그날 처음 나온 분(9:01 ~ t1 11:00, 하루 한 번).
산다: 그 분 종가 + 1칸에 이 종목(기본 494310 KODEX 반도체레버리지)을 size(계좌의 %)만큼.
판다: hold분 뒤 종가 − 1칸. 장 끝까지 들지 않는다(들면 이점이 사라진다).
언제: 쉬는 날만(지금 규칙이 사는 날은 돈이 233740에 있다). 판정은 9시 시가로 정해지므로 9:01 뒤에 안다. 밤 층은 시가에 팔리고 장 끝에 사므로 돈이 겹치지 않는다.
쓰는 값은 지금 분까지의 1분봉과 앞날까지의 하루 폭뿐이다.
  SAPAL_MIN_LOCK=20260930 python3 -m sim.sapal_min sim/sapal_strats/t4_x2_semidip.py --codes 494310
"""
import json
import os

from sim import sapal_min as SM

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "collect", "data")
PARAMS = {"trig": "122630", "z": 0.4, "win": 30, "t1": "1100", "hold": 30, "size": 100, "days": "rest", "n": 1}
SKIP = {"20251119", "20261119", "20260102"}      # 10시에 여는 날
_GO = {}


def go_days():
    """날 → 지금 규칙(해마다의 a · g, collect/data/rethink.json)이 그날 사는가. 값이 없는 날은 빠진다(그날은 아무것도 하지 않는다)."""
    if not _GO:
        with open(os.path.join(DATA, "rethink.json"), encoding="utf-8") as f:
            T = json.load(f)["params"]["B"]
        with open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8") as f:
            P = json.load(f)
        for d, p in P.items():
            t = T.get(d[:4])
            if t and p.get("pup2") is not None:
                _GO[d] = p["pup2"] >= t["a"] or (p["gap"] / p["vol5"] if p.get("vol5") else 0) >= t["g"]
    return _GO


class S:
    def __init__(self, p):
        self.p, self.go = p, go_days()

    def start(self, day):
        self.day, self.n, self.t = day, 0, None
        ok = {"all": True, "rest": self.go.get(day.d) is False, "go": self.go.get(day.d) is True}[self.p["days"]]
        T = SM.load_code(self.p["trig"])
        past = [T[d] for d in sorted(T) if d < day.d][-5:]
        self.ok = ok and day.d in T and day.d not in SKIP and len(past) == 5
        if not self.ok:
            return
        self.v5 = sum((max(b[2] for b in B) - min(b[3] for b in B)) / B[0][1] * 100 for B in past) / 5
        self.T = {b[0]: b for b in T[day.d]}
        self.hist, self.last = [], None

    def on_bar(self, ctx):
        if not self.ok:
            return
        t = ctx.bar[0]
        b = self.T.get(t)                         # 방아쇠 종목의 같은 분(그 분까지만)
        if b:
            self.hist.append((ctx.m, b[2]))
            self.last = b[4]
        for q in ctx.lots():
            if ctx.m - q["m"] >= self.p["hold"]:
                ctx.sell(q["id"])
        if ctx.m < 1 or t >= self.p["t1"] or self.last is None or ctx.lots() or self.n >= self.p["n"]:
            return
        hi = max(h for m, h in self.hist if m > ctx.m - self.p["win"])
        if (1 - self.last / hi) * 100 / self.v5 >= self.p["z"]:
            self.n += 1
            ctx.buy(self.p["size"])


def make(p):
    return S(p)
