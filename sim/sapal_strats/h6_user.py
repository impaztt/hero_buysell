"""사용자 제안(2026-12-22): 몇 초마다 무조건 사지 말고 '살 만한 때'에만 산다. 처음 규칙(신호 up칸 · 익절 g칸) 바탕.

살 만한 때 = 아래를 모두 만족할 때(모두 그 순간까지의 값만, ctx.feats() = sim.sapal.Feats.at)
  ① 오늘 오를 것 같은가(day): "none" 안 봄 · "go" ETF 매매 대시보드의 '산다'(코스닥150레버리지 판정, 모든 종목에 하나)
        · "own" 그 종목의 오를 가능성 pup2 ≥ day_p(122630은 pup_122630.json, 코스닥 쪽은 pup_233740.json)
     판정은 9시 시가가 찍힌 뒤에 나므로 장 시작 1분(tod < 1)은 사지 않는다.
  ② 위아래로 많이 움직이는가(vola_min): 직전 10분 1분봉 (고 − 저) ÷ 종가 평균(%)이 이 값 이상. 0이면 안 봄.
  ③ 과매도인가(rsi_max): 1분 RSI(rsi_n분) ≤ rsi_max. 100이면 안 봄. 신호(저점에서 up칸 반등)가 과매도에서 나올 때만 산다.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "collect", "data")
PARAMS = {"up": 3, "g": 5, "day": "none", "day_p": 0.55, "vola_min": 0.0, "rsi_max": 100.0, "rsi_n": 14}
_P = {}


def _pup(code):
    k = "122630" if code == "122630" else "233740"
    if k not in _P:
        p = os.path.join(DATA, "pup_%s.json" % k)
        _P[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _P[k]


_PLAN = None


def _plan():
    global _PLAN
    if _PLAN is None:
        p = os.path.join(DATA, "rethink.json")
        _PLAN = json.load(open(p, encoding="utf-8"))["params"]["B"] if os.path.exists(p) else {}
    return _PLAN


def day_ok(code, d, mode, day_p):
    if mode == "none":
        return True
    if mode == "go":
        P = _pup("233740").get(d) or {}
        pl = _plan().get(d[:4]) or {}
        if P.get("pup2") is None or not pl:
            return False
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        return P["pup2"] >= pl["a"] or gz >= pl["g"]
    P = _pup(code).get(d) or {}
    return P.get("pup2") is not None and P["pup2"] >= day_p


class User:
    def __init__(self, prm):
        self.p = prm

    def start(self, day):
        self.low = None
        self.ok = day_ok(day.code, day.d, self.p["day"], self.p["day_p"])

    def on(self, ctx):
        p = ctx.p
        if self.low is None:
            self.low = p
            return
        if p - self.low >= self.p["up"]:
            if self.ok:
                f = ctx.feats()
                good = (f["tod"] >= 1 or self.p["day"] == "none") \
                    and (self.p["vola_min"] <= 0 or f["vola"] >= self.p["vola_min"]) \
                    and (self.p["rsi_max"] >= 100 or f["rsi%d" % self.p["rsi_n"]] <= self.p["rsi_max"])
                if good and len(ctx.lots()) < ctx.max_lots:
                    b = max(p + 1, ctx.day.hi[ctx.i]) if ctx.cons else p
                    if all(L["buy"] != b for L in ctx.lots()):
                        lid = ctx.buy()
                        if lid is not None:
                            ctx.limit_sell(lid, b + self.p["g"])
            self.low = p
        elif p < self.low:
            self.low = p


def make(prm):
    return User(prm)
