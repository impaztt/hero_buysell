"""!! 결과로 치지 않는다: 아침 분위기를 모든 ETF로 세면 거래가 적은 ETF의 '시가'(9시 뒤 첫 체결)에 뒤의 정보가 섞인다(e5_model.py 맨 위).
e5 시험: 지금 규칙 + '아침 분위기가 넓게 좋은 날'을 더한다(모델 없음, 시험대 안에서 바로 계산).

아침 분위기 br_up = 국내 시장지수 · 업종 · 테마 ETF(구분 1 · 2) 가운데 오늘 시가가 어제 종가보다 0.1% 넘게 높게 열린 비율
  (그날 자료가 있는 것만, 간격이 ±15%를 넘으면 뺌, 30개 미만이면 없음). 그날의 값은 시가뿐이다.
산다: 지금 규칙(오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭, a · g는 rethink.json의 그해 값)
      또는 (오를 가능성 ≥ a2 그리고 br_up ≥ b).  b = 9면 더하지 않음(= 지금 규칙).
      skip_lo: 지금 규칙의 날이라도 br_up < skip_lo면 쉰다(0이면 쓰지 않음).
"""
import math

from sim.day_eval import Buy

PARAMS = {"code": "233740", "frac": 1.0, "vt": True, "a2": 0.52, "b": 0.7, "skip_lo": 0.0}
GRID = {"a2": [0.50, 0.52, 0.55], "b": [0.6, 0.7, 0.8, 9.0]}


def br_up(V, liq=0.0, nmin=30):
    """liq: 직전 20일 평균 거래대금(억 원)이 이만큼 넘는 종목만 센다(0이면 전부 — 거래가 적은 종목의 '시가'는 9시 뒤 첫 체결이라 뒤의 정보가 섞인다)."""
    n = up = 0
    for c in V.D.meta:
        if V.D.meta[c]["tab"] not in (1, 2):
            continue
        if liq > 0 and (V.amt(c) or 0) < liq:
            continue
        b = V.bar(c, 0)
        if not b:
            continue
        pc = V.hist(c, 1, "c")[-1]
        if not pc:
            continue
        g = math.log(b[0] / pc) * 100
        if abs(g) > 15:
            continue
        n += 1
        up += g > 0.1
    return up / n if n >= nmin else None


class S:
    def __init__(self, p):
        self.p = p

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        plan = V.plan() or {}
        a, g = plan.get("a"), plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        base = P["pup2"] >= a or gz >= g
        need = (self.p["b"] < 5 and P["pup2"] >= self.p["a2"]) or (base and self.p["skip_lo"] > 0)
        bu = br_up(V) if need else None
        go = base
        if base and self.p["skip_lo"] > 0 and bu is not None and bu < self.p["skip_lo"]:
            go = False
        if not go and bu is not None and P["pup2"] >= self.p["a2"] and bu >= self.p["b"]:
            go = True
        if not go:
            return []
        w = self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="e5brk")]


def make(p):
    return S(p)
