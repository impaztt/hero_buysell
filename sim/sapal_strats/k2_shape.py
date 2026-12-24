"""k2(2026-12-22) 캔들 · 흐름 모양으로 바닥을 가려 사기. 1분봉 시험대(sim/sapal_min.py)용.

사기 신호 둘 중 하나(sig):
  "base"  m_base와 같다: 그날 저점(신호마다 다시 잼)에서 up칸 반등한 분, RSI14 ≤ rsi_max, 직전 10분 폭 ≥ vola_min
  "shape" 모양만 본다: 아래 모양(shape) 가운데 하나가 지금 분에 나오면(그리고 rsi_max · vola_min · dz_max · op_max를 만족하면)
모양(shape, 하나라도 맞으면): k2_lib.Feat의 값으로
  cap 투매 끝 · dv RSI 다이버전스 · hl 높은 저점 · db 이중 바닥 · ham 긴 아래꼬리(lw > 0.5, lwv > 1)
  dec 하락 속도 줄어듦(dnp ≥ 3, shr < 0.5, 지금 분 오름) · vwr 평균가 되찾음 · opr 시가 되찾음 · rev 연속 하락(dnp ≥ 3) 뒤 첫 오름 · up 지금 분 종가 > 앞 분 종가
  shape가 빈 목록이면 모양을 보지 않는다(sig "base"면 m_base와 같다).
그날 거르기(gate): "none" · "go" ETF 매매 대시보드의 '산다'(코스닥150레버리지로 낸 판정, 9시 시가 뒤라 m ≥ 1에서만)
때(t0 ~ t1, hhmm): 이 사이의 분에서만 산다. once: 하루 첫 신호 하나만(True) 또는 신호마다(False).
팔기: 산 값 + g칸(g_pct가 있으면 산 값 × (1 + g_pct%)를 칸에 올림) 지정가. T분이 지나면 시장가(None이면 장 끝).
  stop: None · "lo"(산 때까지의 그날 저점 − stop_k칸 아래로 종가가 내려가면 시장가) · 숫자(산 값보다 그 % 아래로 종가가 내려가면 시장가)
size: 한 번에 사는 묶음 수(묶음 하나 = 계좌의 1%).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_lib  # noqa: E402

PARAMS = {"sig": "base", "up": 3, "g": 5, "g_pct": None, "rsi_max": 30.0, "vola_min": 0.6, "dz_max": None, "op_max": None,
          "shape": [], "gate": "none", "t0": 0, "t1": 1519, "once": False, "T": None, "stop": None, "stop_k": 1, "size": 1}

_GO = {}


def go_day(d):
    if d not in _GO:
        sys.path.insert(0, os.path.join(HERE, "..", ".."))
        from sim.sapal_strats import h6_user
        _GO[d] = h6_user.day_ok("233740", d, "go", 0.55)
    return _GO[d]


def shape_ok(f, names):
    for s in names:
        if s == "cap" and f["cap"]:
            return True
        if s == "dv" and f["dv"]:
            return True
        if s == "hl" and f["hl"]:
            return True
        if s == "db" and f["db"]:
            return True
        if s == "ham" and f["lw"] > 0.5 and f["lwv"] > 1:
            return True
        if s == "dec" and f["dnp"] >= 3 and f["shr"] < 0.5 and f["up"]:
            return True
        if s == "vwr" and f["vwr"]:
            return True
        if s == "opr" and f["opr"]:
            return True
        if s == "rev" and f["dnp"] >= 3 and f["up"]:
            return True
        if s == "up" and f["up"]:
            return True
    return False


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.F = k2_lib.Feat()
        self.low = None
        self.dlo = None
        self.done = False
        self.ok = True if self.p["gate"] == "none" else go_day(day.d)
        self.meta = {}

    def on_bar(self, ctx):
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        f = self.F.update(ctx.bar)
        self.dlo = l if self.dlo is None else min(self.dlo, l)
        # 팔기(시간 · 손절)
        for L in ctx.lots():
            mt = self.meta.get(L["id"])
            if mt is None or L["m"] >= m:
                continue
            if p["T"] is not None and m - L["m"] >= p["T"]:
                ctx.sell(L["id"])
                continue
            if mt["stop"] is not None and c <= mt["stop"]:
                ctx.sell(L["id"])
        # 사기
        self.low = l if self.low is None else min(self.low, l)
        hmi = int(hm)
        if p["sig"] == "base":
            trig = c - self.low >= p["up"] * t and m >= 1
            if trig:
                self.low = c
        else:
            trig = m >= 1 and (shape_ok(f, p["shape"]) if p["shape"] else True)
        if not trig or not self.ok or self.done or not (p["t0"] <= hmi <= p["t1"]):
            return
        if p["gate"] != "none" and m < 1:
            return
        if p["sig"] == "base" and p["shape"] and not shape_ok(f, p["shape"]):
            return
        if f["rsi14"] > p["rsi_max"] or f["vola"] < p["vola_min"]:
            return
        if p["dz_max"] is not None and f["dz"] > p["dz_max"]:
            return
        if p["op_max"] is not None and f["op"] > p["op_max"]:
            return
        b = c + t
        if any(L["buy"] == b for L in ctx.lots()):
            return
        lid = ctx.buy(p["size"])
        if lid is None:
            return
        if p["g_pct"] is not None:
            tgt = -(-b * (1 + p["g_pct"] / 100) // t) * t
        else:
            tgt = b + p["g"] * t
        ctx.limit_sell(lid, tgt)
        st = None
        if p["stop"] == "lo":
            st = self.dlo - p["stop_k"] * t
        elif isinstance(p["stop"], (int, float)):
            st = b * (1 - p["stop"] / 100)
        self.meta[lid] = {"stop": st}
        if p["once"]:
            self.done = True


def make(p):
    return S(p)
