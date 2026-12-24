"""k2 2바퀴(2026-12-22): 깊게 빠진 과매도(k3_deep) 위에 캔들 · 흐름 모양으로 '아직 빠지는 중'을 거르고, 무너지는 날의 나가기를 더한다.
1분봉 시험대(sim/sapal_min.py)용. 모든 값은 그 분까지의 오늘 1분봉과 앞날 1분봉(직전 5일 하루 폭)만 쓴다.

바탕(k3_deep와 같음, 기본값이면 k3_deep와 매매가 같다):
  지금까지의 저점에서 up_pct%(칸 올림, 적어도 1칸) 반등한 분(신호 뒤 저점을 그 분 종가로) · RSI14 ≤ rsi_max · 직전 10분 폭 평균 ≥ vola_min
  · 30분 고점에서 내려온 폭 ≥ dd30_z × vol5(이 종목 1분봉으로 센 직전 5일 하루 폭 평균 %) → 종가 + 1칸에 size묶음, + g_pct%(칸 올림) 지정가.
  vola_from: 장 시작 뒤 vola_from분 안(m < vola_from)에는 폭 조건을 보지 않는다(장 초반에 30분 낙폭 ≥ dd30_z × vol5면 이미 빠른 하락이다). 0이면 늘 본다.
모양 거르기(0 또는 음수면 안 봄):
  skip_first  그날 바탕 조건을 처음 만족한 신호부터 skip_first개는 안 산다(급락 첫 칼).
  wait_first  그날 바탕 조건을 처음 만족한 분부터 wait_first분 동안은 안 산다.
  vr_max      직전 10분(지금 포함) 거래량 ÷ 직전 20분 평균의 가장 큰 값이 vr_max 이상이면 안 산다(거래량 실린 하락이 진행 중).
  lh_max      20분 단위 고점이 낮아진 횟수(0 ~ 2, 계단식 하락)가 lh_max보다 크면 안 산다.
  vola30_min  직전 30분 폭 평균이 이 값보다 작으면 안 산다(천천히 흘러내리는 하락).
  flush_z     직전 5분 등락 ≤ −flush_z × vol5일 때만 산다(빠르게 털린 뒤).
  ret5d_max   이 종목 직전 5거래일 등락(%)이 이 값보다 크면 안 산다(오른 뒤 첫 급락). 999면 안 봄.
  other_max   다른 시장 레버리지(122630 ↔ 233740, 233160은 122630)의 30분 등락(%)이 이 값보다 크면 안 산다
              (0이면 '다른 시장도 같이 빠질 때만' = 시장 전체가 털린 뒤. 한 시장만 빠지는 하락은 이어지기 쉬움). 99면 안 봄.
더 깊은 자리(alt_z > 0): 바탕 조건을 못 넘어도 RSI14 ≤ alt_rsi · 폭 ≥ alt_vola · 30분 낙폭 ≥ alt_z × vol5면 바탕과 같이 산다
  (깊이가 충분하면 RSI · 폭 기준을 늦춘다).
나가기(0이면 안 봄):
  stop_z      종가가 산 값 × (1 − stop_z × vol5 / 100) 아래면 시장가(묶음별, 산 때의 vol5).
  brk_z       종가가 산 때까지의 그날 저점 × (1 − brk_z × vol5 / 100) 아래면 시장가(직전 저점을 크게 깨면).
  late_T, late_z  산 뒤 late_T분이 지났는데 아직 안 팔렸고 종가가 그날 시가 대비 −late_z × vol5보다 아래면 시장가.
  uw_z        들고 있는 묶음 가운데 산 값보다 uw_z × vol5 넘게 빠진 것이 있으면 그날 더 사지 않는다.
  max_day     하루에 사는 묶음 수 한도(0이면 없음).
바구니 나가기(basket_g > 0): 들고 있는 묶음이 있을 때 새로 사면, 들고 있는 것 모두와 새 묶음을 평균 산 값 × (1 + basket_g%)(칸 올림)에
  한꺼번에 지정가로 다시 건다(깊이에 맞춘 물타기 뒤 한꺼번에 탈출). 들고 있는 것이 없을 때는 늘 산 값 + g_pct%.
묶음 크기: size_mode ""(늘 size) · "z"(size × min(size_cap, (z ÷ dd30_z)^size_k), 깊을수록 크게)
  · "nq"(size × min(size_cap, 1 + (그날 몇 번째 바탕 신호 − 1) × size_step), 같은 날 빠질수록 크게 = 깊이에 맞춘 물타기).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k2_lib  # noqa: E402
import k3_feat as K  # noqa: E402

PARAMS = {"rsi_max": 25.0, "vola_min": 0.6, "vola_from": 0, "dd30_z": 0.4, "up_pct": 0.1, "g_pct": 0.5, "size": 1.0,
          "skip_first": 0, "wait_first": 0, "vr_max": 0.0, "lh_max": -1, "vola30_min": 0.0, "flush_z": 0.0, "ret5d_max": 999.0, "other_max": 99.0,
          "alt_rsi": 35.0, "alt_vola": 0.3, "alt_z": 0.0,
          "stop_z": 0.0, "brk_z": 0.0, "late_T": 0, "late_z": 0.0, "uw_z": 0.0, "max_day": 0, "per": {},
          "basket_g": 0.0, "size_mode": "", "size_cap": 3.0, "size_k": 1.0, "size_step": 0.5}


class S:
    def __init__(self, p):
        self.base = p

    def start(self, day):
        self.p = dict(self.base, **(self.base.get("per") or {}).get(day.code, {}))
        self.F = k2_lib.Feat()
        self.T = K.Track(day.code, day.d)
        self.low = None
        self.dlo = None
        self.nq = 0
        self.first_m = None
        self.stopped = False
        self.nbuy = 0
        self.meta = {}
        self.vrs = []
        self.o0 = None

    def on_bar(self, ctx):
        p = self.p
        m, bar = ctx.m, ctx.bar
        hm, o, h, l, c, v = bar
        t = ctx.day.tick
        if self.o0 is None:
            self.o0 = o
        f = self.F.update(bar)
        self.T.add(bar)
        self.vrs.append(f["vr"])
        self.dlo = l if self.dlo is None else min(self.dlo, l)
        lots = ctx.lots()
        # 나가기
        for L in lots:
            mt = self.meta.get(L["id"])
            if mt is None or L["m"] >= m:
                continue
            vv = mt["vol5"]
            if p["uw_z"] > 0 and c <= L["buy"] * (1 - p["uw_z"] * vv / 100):
                self.stopped = True
            if p["stop_z"] > 0 and c <= L["buy"] * (1 - p["stop_z"] * vv / 100):
                ctx.sell(L["id"])
                continue
            if p["brk_z"] > 0 and c <= mt["dlo"] * (1 - p["brk_z"] * vv / 100):
                ctx.sell(L["id"])
                continue
            if p["late_T"] > 0 and m - L["m"] >= p["late_T"] and c <= self.o0 * (1 - p["late_z"] * vv / 100):
                ctx.sell(L["id"])
                continue
        # 사기
        self.low = l if self.low is None else min(self.low, l)
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t)
        if not (c - self.low >= need and m >= 1):
            return
        self.low = c
        g = None
        ok = f["rsi14"] <= p["rsi_max"] and (f["vola"] >= p["vola_min"] or m < p["vola_from"])
        if ok:
            g = self.T.feats()
            ok = g["dd30"] <= -p["dd30_z"] * g["vol5own"]
        if not ok and p["alt_z"] > 0 and f["rsi14"] <= p["alt_rsi"] and f["vola"] >= p["alt_vola"]:
            g = g or self.T.feats()
            ok = g["dd30"] <= -p["alt_z"] * g["vol5own"]
        if not ok:
            return
        vv = g["vol5own"]
        # 바탕 조건을 만족한 신호
        self.nq += 1
        if self.first_m is None:
            self.first_m = m
        if self.stopped:
            return
        if p["skip_first"] > 0 and self.nq <= p["skip_first"]:
            return
        if p["wait_first"] > 0 and m - self.first_m < p["wait_first"]:
            return
        if p["vr_max"] > 0 and max(self.vrs[-10:]) >= p["vr_max"]:
            return
        if p["lh_max"] >= 0 and g["lh"] > p["lh_max"]:
            return
        if p["vola30_min"] > 0 and g["vola30"] < p["vola30_min"]:
            return
        if p["flush_z"] > 0 and g["ret5"] > -p["flush_z"] * vv:
            return
        if p["ret5d_max"] < 999 and g["ret5d"] > p["ret5d_max"]:
            return
        if p["other_max"] < 99 and g["o_r30"] > p["other_max"]:
            return
        if p["max_day"] > 0 and self.nbuy >= p["max_day"]:
            return
        b = c + t
        if any(L["buy"] == b for L in lots):
            return
        sz = p["size"]
        if p["size_mode"] == "z":
            sz *= min(p["size_cap"], max(1.0, (-g["dd30"] / vv) / p["dd30_z"]) ** p["size_k"])
        elif p["size_mode"] == "nq":
            sz *= min(p["size_cap"], 1 + (self.nq - 1) * p["size_step"])
        lid = ctx.buy(sz)
        if lid is None:
            return
        self.nbuy += 1
        if p["basket_g"] > 0 and lots:
            # 들고 있는 묶음 + 새 묶음을 한 바구니로: 평균 산 값 × (1 + basket_g%)(칸 올림)에 모두 지정가
            tot = sum(L["size"] for L in lots) + sz
            avg = (sum(L["buy"] * L["size"] for L in lots) + b * sz) / tot
            lim = -(-avg * (1 + p["basket_g"] / 100) // t) * t
            for L in lots:
                ctx.limit_sell(L["id"], lim)
            ctx.limit_sell(lid, lim)
        else:
            ctx.limit_sell(lid, b + (-(-b * p["g_pct"] / 100 // t)) * t)
        self.meta[lid] = {"vol5": vv, "dlo": self.dlo}


def make(p):
    return S(dict(PARAMS, **p))
