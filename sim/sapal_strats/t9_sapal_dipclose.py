"""팀 9 · sapal S8: 하루 0 ~ n번, 깊은 눌림에서만 사서 종가까지 든다(1분봉 시험대 sim/sapal_min.py). 주문 없음.

사팔사팔을 '덜 파는' 쪽으로 끝까지 밀고(§4-64), 사는 자리는 §4-52가 가른 것(RSI가 아니라 깊이)만 남긴 꼴이다.
k_final.py와 다른 점: RSI · 직전 10분 폭 조건이 없다. 바구니 · 익절이 없다(exit "close"). 사는 날에만 한다(only_go). 하루 n번까지, 다시 사려면 gap_min분 뒤.

규칙(1분봉이 끝날 때마다 그 분까지의 값만 쓴다):
  날     only_go면 날 고르기 규칙(sim/rethink.py의 go_b, collect/data/pup_233740.json · rethink.json)이 '산다'인 날에만. 판정은 시가 뒤에 나오므로 m ≥ 1부터.
  신호   그날 지금까지의 저점에서 up_pct%(칸 올림, 적어도 1칸) 반등한 분. 신호가 나면 저점을 그 분 종가로 다시 잡는다(k_final과 같다).
  깊이   30분 고점(지금 분 포함 30개 봉의 고가)에서 지금 분 종가까지 내려온 폭 ≥ z × vol5.
         vol5 = 이 종목의 직전 5거래일 하루 폭((고 − 저) ÷ 첫 분 시가 %) 평균. 5일이 안 되면 pup 파일의 vol5, 그것도 없으면 5.0.
  산다   신호 + 깊이를 만족하고, 오늘 산 횟수 < n, 마지막으로 산 뒤 gap_min분이 지났고, 15시 전이면 그 분 종가 + 1칸에 lots ÷ n묶음.
  판다   exit "close": 팔지 않는다(시험대가 마지막 분 종가 − 1칸에 정리). exit "limit": 산 값 + g_pct%(칸 올림)에 지정가, 못 팔면 장 끝.

결과(찾는 기간 2025-12-01 ~ 2026-06-30)는 sim/t9/sapal_s8.py와 collect/data/team9/sapal/에 있다. 통과를 선언한 것이 아니다.
자료 없이도 import된다(판정 파일은 start()에서 처음 읽고, 없으면 그날은 하지 않는다).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")

PARAMS = {"z": 0.4, "n": 2, "up_pct": 0.1, "gap_min": 30, "exit": "close", "g_pct": 0.5, "only_go": True, "lots": 100.0, "last_hm": "1500"}

_GO = None
_PUP = {}


def _go(d):
    global _GO
    if _GO is None:
        try:
            if ROOT not in sys.path:
                sys.path.insert(0, ROOT)
            from sim import rethink as RT
            P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
            plan = RT.load_plan(DATA)
            _GO = {k: bool(RT.go_b(v, plan.get(k[:4]))) for k, v in P.items()}
        except Exception:
            _GO = {}
    return _GO.get(d, False)


def _pup_vol5(code, d):
    k = "122630" if code == "122630" else "233740"
    if k not in _PUP:
        p = os.path.join(DATA, "pup_%s.json" % k)
        _PUP[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return (_PUP[k].get(d) or {}).get("vol5", 0.0) or 0.0


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.on = (not self.p["only_go"]) or _go(day.d)
        self.low = None
        self.vol5 = None
        self.count = 0
        self.last = -10 ** 6

    def _vol5(self, ctx):
        past = ctx.past(5)
        rg = [(max(x[2] for x in b) - min(x[3] for x in b)) / b[0][1] * 100 for _, b in past]
        if len(rg) == 5:
            return sum(rg) / len(rg)
        return _pup_vol5(ctx.day.code, ctx.day.d) or 5.0

    def on_bar(self, ctx):
        if not self.on:
            return
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        self.low = l if self.low is None else min(self.low, l)
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t)
        if not (c - self.low >= need and m >= 1):
            return
        self.low = c
        if self.count >= p["n"] or m - self.last < p["gap_min"] or hm >= p["last_hm"]:
            return
        bars = ctx.bars_so_far()
        hi30 = max(x[2] for x in bars[max(0, m - 29):m + 1])
        if self.vol5 is None:
            self.vol5 = self._vol5(ctx)
        if (c / hi30 - 1) * 100 > -p["z"] * self.vol5:
            return
        lid = ctx.buy(p["lots"] / p["n"])
        if lid is None:
            return
        self.count += 1
        self.last = m
        if p["exit"] == "limit":
            b = c + t
            ctx.limit_sell(lid, b + (-(-b * p["g_pct"] / 100 // t)) * t)


def make(p):
    return S(dict(PARAMS, **p))
