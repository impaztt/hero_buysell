"""k4 2바퀴(2026-12-22): 깊이로 거른 과매도(k3_deep 진입) + 묶음 관리(간격 · 크기) + 상태에 맞춘 파는 법. 1분봉 시험대(sim/sapal_min.py)용.

진입(k3_deep과 같은 계산, k3_feat.Track): 지금까지의 저점에서 up_pct% 반등한 분(칸 단위로 올림, 적어도 1칸)에
  RSI14 ≤ rsi_max · 직전 10분 1분봉 폭 평균 ≥ vola_min · 30분 고점에서 내려온 폭 ≥ dd30_z × (이 종목 1분봉으로 센 직전 5일 하루 폭 평균, vol5)이면
  그 분 종가 + 1칸에 산다(같은 값 묶음을 들고 있으면 안 삼).
묶음 관리(k4가 더한 것):
  sp      0보다 크면, 안 팔린 묶음이 있을 때 새 묶음은 '지금 값 ≤ 안 팔린 묶음 가운데 가장 싼 산 값 × (1 − sp × vol5%)'일 때만 산다
          (하루 폭에 맞춘 간격. 정답지 기간 12 ~ 03의 넓은 판에서, 앞 묶음이 아직 0 ~ 0.1 × 하루 폭만 물려 있을 때 더 산 묶음이 물림의 대부분이었다).
  max_open 0보다 크면 안 팔린 묶음이 이만큼이면 더 안 삼.
  size    묶음 크기(계좌의 size%). add_mult: 앞 묶음이 sp 넘게 물린 뒤 더 사는 묶음(더 깊은 자리)의 크기 배수(기본 1).
파는 법:
  g_pct   산 값 + g_pct%(칸 올림)에 지정가. gv > 0이면 대신 산 값 + gv × (직전 10분 폭 평균)%.
  K1      0보다 크면 산 뒤 K1분이 지나도 안 팔린 묶음의 지정가를 본전(산 값 + 수수료를 넘는 첫 칸)으로 내린다. 지금 값이 그보다 1칸 넘게 위면 바로 시장가.
  K2      0보다 크면 K1 뒤 K2분이 더 지나도 안 팔리면 시장가.
  s5      0보다 크면 종가가 산 값 × (1 − s5 × vol5%) 아래면 시장가(가격 손절, 기본 끔).
  late    0보다 크면 이 분 번호부터 새로 안 삼.
  bk      1이면 '한꺼번에 탈출': 안 팔린 묶음이 둘 이상이고 가장 먼저 산 묶음이 K1분을 넘겼을 때, 지금 팔면(종가 − 1칸) 묶음 전체의
          손익(수수료 포함, 크기 가중)이 0 이상이면 모두 시장가로 판다(사용자의 '물 타서 한꺼번에 탈출', §4-8).
  max_add 0보다 크면 하루에 더 사는 묶음(간격을 넘어 산 것)은 이만큼까지.
  max_units 0보다 크면 안 팔린 묶음 크기 합이 max_units × size를 넘게 되는 매수는 안 함(무너지는 날의 꼬리를 막는 난간.
          15는 2025-12 ~ 2026-06에 한 번도 닿지 않은 값이라 그 기간 성적을 바꾸지 않는다: 그 기간 하루 가장 많이 든 크기 합은 13).
  못 판 묶음은 장 끝에 시험대가 정리한다.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_feat as K  # noqa: E402

PARAMS = {"rsi_max": 25.0, "vola_min": 0.6, "dd30_z": 0.4, "up_pct": 0.1,
          "sp": 0.1, "max_open": 0, "size": 1.0, "add_mult": 1.0,
          "g_pct": 0.5, "gv": 0.0, "K1": 0, "K2": 0, "s5": 0.0, "late": 0, "bk": 0, "max_add": 0, "max_units": 0}
FEE = 0.00015


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.low = None
        self.T = K.Track(day.code, day.d)
        self.rsi = K._Rsi(14)
        self.rg = []
        self.info = {}
        self.v5 = None
        self.nadd = 0

    def _manage(self, ctx, c, t):
        p = self.p
        live = {L["id"]: L for L in ctx.lots()}
        for lid in list(self.info):
            if lid not in live:
                del self.info[lid]
        if p["bk"] and len(self.info) >= 2 and p["K1"] > 0:
            first = min(self.info.values(), key=lambda x: x[1])
            if ctx.m - first[1] >= p["K1"]:
                s_ = c - t
                tot = sum((s_ - b - (b + s_) * FEE) / b * live[lid]["size"] for lid, (b, m0, st) in self.info.items())
                if tot >= 0 and all(ctx.m > m0 for (b, m0, st) in self.info.values()):
                    for lid in list(self.info):
                        ctx.sell(lid)
                    return
        for lid, (b, m0, st) in list(self.info.items()):
            dt = ctx.m - m0
            if dt <= 0:
                continue
            if p["s5"] > 0 and c <= b * (1 - p["s5"] * self.v5 / 100):
                ctx.sell(lid)
                continue
            if st == 1 and p["K1"] > 0 and dt >= p["K1"]:
                be = b + (int(b * 2 * FEE / t) + 1) * t
                if be < c - t:
                    ctx.sell(lid)
                    continue
                ctx.limit_sell(lid, be)
                self.info[lid][2] = 2
            elif st == 2 and p["K2"] > 0 and dt >= p["K1"] + p["K2"]:
                ctx.sell(lid)

    def on_bar(self, ctx):
        p = self.p
        m, bar = ctx.m, ctx.bar
        hm, o, h, l, c, v = bar
        t = ctx.day.tick
        self.T.add(bar)
        self.rsi.add(c)
        if self.v5 is None:
            self.v5 = self.T.ext["vol5own"]
        if self.info:
            self._manage(ctx, c, t)
        rsi = self.rsi.val
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t)
        if c - self.low >= need and m >= 1:
            ok = vola >= p["vola_min"] and rsi <= p["rsi_max"] and not (p["late"] > 0 and m >= p["late"])
            if ok:
                f = self.T.feats()
                ok = f["dd30"] <= -p["dd30_z"] * self.v5
            lots = ctx.lots()
            add = False
            if ok and lots:
                if p["max_open"] > 0 and len(lots) >= p["max_open"]:
                    ok = False
                elif p["sp"] > 0:
                    ok = c <= min(L["buy"] for L in lots) * (1 - p["sp"] * self.v5 / 100)
                    add = ok
                    if ok and p["max_add"] > 0 and self.nadd >= p["max_add"]:
                        ok = False
            sz = p["size"] * (p["add_mult"] if add else 1.0)
            if ok and p["max_units"] > 0 and sum(L["size"] for L in lots) + sz > p["max_units"] * p["size"] + 1e-9:
                ok = False
            if ok and (c + t) not in {L["buy"] for L in lots}:
                lid = ctx.buy(sz)
                if lid is not None:
                    self.nadd += 1 if add else 0
                    b = c + t
                    g = p["gv"] * vola if p["gv"] > 0 else p["g_pct"]
                    ctx.limit_sell(lid, b + max(1, -(-b * g / 100 // t)) * t)
                    self.info[lid] = [b, m, 1]
            self.low = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(dict(PARAMS, **p))
