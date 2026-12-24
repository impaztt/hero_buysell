"""k3: 더 빠질 과매도(떨어지는 칼)를 미리 가려내기. 1분봉 시험대(sim/sapal_min.py)용.

바탕은 m_base(저점에서 up칸 반등한 분에 사서 + g칸 지정가, 장 끝 정리) + 과매도(RSI14 ≤ rsi_max) + 출렁임(직전 10분 폭 ≥ vola_min).
그 위에 '칼' 조건(모두 그 분까지 알 수 있는 값, sim/sapal_strats/k3_feat.py):
  uw      들고 있는 묶음 가운데 산 값보다 uw% 넘게 빠진 것이 있으면 새로 안 삼(칼에 꽂힌 중). 0이면 안 봄.
  uw_stop 그런 일이 한 번이라도 있었으면 그날 더는 안 삼(True/False).
  warm    장 시작 뒤 warm분 동안은 안 삼(RSI가 몇 분치로만 계산돼 과매도가 아니라 '그날 첫 하락'인 때).
  near    그날 고점에서 near% 안쪽(아직 꼭대기 근처)이면 안 삼. 0이면 안 봄.
  broad   'o_r30 ≤ −broad'(다른 레버리지도 30분 동안 broad% 넘게 빠짐) 또는 지수가 그만큼 빠질 때만 삼. 0이면 안 봄.
  deep    칼 상태(cf: 지수 1배 × 2의 30분 등락 ≤ −deep_cf)에서는 RSI 기준을 deep으로 낮춤. 100이면 안 봄.
  pup_min 그날 오를 가능성 pup2가 이보다 낮으면 안 삼(9시 시가 뒤 값). 0이면 안 봄.
  vh      거래량 실린 하락(직전 10분 내린 분의 거래량 몫 ≥ vh, 직전 5분 거래량 ≥ 직전 30분의 1.5배)이면 안 삼. 0이면 안 봄.
  g_pct   0보다 크면 익절을 칸 대신 산 값의 g_pct%로(122630처럼 한 칸이 작은 종목).
  size    묶음 크기(계좌의 size%).
  idx_turn  True면 같은 분에 지수 1배 × 2(rf_1)도 올랐을 때만(지수가 아직 내리는 중이면 이 종목만의 반짝 반등으로 봄).
  co_max    다른 레버리지 · 지수 1배 × 2의 30분 등락이 둘 다 −co_max% 아래(같이 빠지는 중)면 안 삼. 0이면 안 봄.
  idio      0보다 크면 이 종목이 지수 1배 × 2보다 10분 동안 idio%p 넘게 더 빠졌을 때만(rs_10 ≤ −idio, 이 종목만의 하락).
  us_min    전날 밤 나스닥이 us_min% 아래면 그날 안 삼. 0이면 안 봄(−2처럼 음수로 준다).
  broad_src  "any"(다른 레버리지나 지수 1배×2 가운데 하나) · "o"(다른 레버리지만) · "rf"(지수 1배×2만) · "both"(둘 다)
  broad_z    0보다 크면 broad 대신 '직전 5일 하루 폭(vol_src) × broad_z'를 기준으로(출렁임에 맞춘 깊이)
  own30      0보다 크면 이 종목 자신의 30분 등락 ≤ −own30%일 때만(지수 대신 자기 값으로 깊이를 볼 때)
  dd30       0보다 크면 30분 고점에서 dd30% 넘게 내려왔을 때만
  dd30_z     0보다 크면 dd30 대신 '직전 5일 하루 폭(vol5) × dd30_z'%를 깊이 기준으로(종목 · 시기마다 출렁임에 맞춤)
  vol_src    "pup"(pup 파일의 vol5, 코스닥 둘은 233740 값) · "own"(이 종목 1분봉으로 센 직전 5일 하루 폭)
  up_pct     0보다 크면 반등 신호를 칸 대신 '지금 값의 up_pct%(칸 단위로 올림, 적어도 1칸)'로(값이 바뀌어도 같은 뜻)
  max_open   0보다 크면 동시에 들고 있는 묶음이 이만큼이면 더 안 삼(급락 때 줄줄이 물리는 것을 줄임)
  or_idio    0보다 크면 broad를 못 넘어도 rs_10 ≤ −or_idio(이 종목만 더 빠짐)면 산다
  per     종목별 덮어쓰기 {"122630": {"g_pct": 0.2, ...}}.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_feat as K  # noqa: E402

PARAMS = {"up": 3, "g": 5, "g_pct": 0.0, "rsi_max": 30.0, "vola_min": 0.6, "uw": 0.0, "uw_stop": False, "warm": 0,
          "near": 0.0, "broad": 0.0, "deep": 100.0, "deep_cf": 1.0, "pup_min": 0.0, "vh": 0.0, "size": 1.0,
          "idx_turn": False, "co_max": 0.0, "idio": 0.0, "us_min": 0.0, "per": {},
          "broad_src": "any", "broad_z": 0.0, "or_idio": 0.0, "own30": 0.0, "dd30": 0.0, "dd30_z": 0.0, "vol_src": "pup", "up_pct": 0.0, "max_open": 0}


class S:
    def __init__(self, p):
        self.base = self.p = p

    def start(self, day):
        self.p = dict(self.base, **(self.base.get("per") or {}).get(day.code, {}))
        self.low, self.stopped = None, False
        self.T = K.Track(day.code, day.d)
        self.rsi = K._Rsi(14)
        self.rg = []

    def on_bar(self, ctx):
        p = self.p
        m, bar = ctx.m, ctx.bar
        hm, o, h, l, c, v = bar
        t = ctx.day.tick
        self.T.add(bar)
        self.rsi.add(c)
        rsi = self.rsi.val
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        lots = ctx.lots()
        if p["uw"] > 0 and any((c / L["buy"] - 1) * 100 <= -p["uw"] for L in lots):
            if p["uw_stop"]:
                self.stopped = True
            uw_now = True
        else:
            uw_now = False
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t) if p["up_pct"] > 0 else p["up"] * t
        if c - self.low >= need and m >= 1:
            ok = not self.stopped and not uw_now and m >= p["warm"] and vola >= p["vola_min"] and not (p["max_open"] > 0 and len(lots) >= p["max_open"])
            if ok:
                f = self.T.feats()
                r_lim = p["rsi_max"]
                if p["deep"] < 100 and f["rf_30"] <= -p["deep_cf"]:
                    r_lim = min(r_lim, p["deep"])
                ok = rsi <= r_lim
                if ok and p["near"] > 0 and f["dd_hi"] > -p["near"]:
                    ok = False
                if ok and (p["broad"] > 0 or p["broad_z"] > 0):
                    vv = f["vol5own"] if p["vol_src"] == "own" else (f["vol5d"] or 5.0)
                    th = p["broad_z"] * vv if p["broad_z"] > 0 else p["broad"]
                    a, b = f["o_r30"] <= -th, f["rf_30"] <= -th
                    br = {"any": a or b, "o": a, "rf": b, "both": a and b}[p["broad_src"]]
                    if not br and not (p["or_idio"] > 0 and f["rs_10"] <= -p["or_idio"]):
                        ok = False
                if ok and p["own30"] > 0 and f["ret30"] > -p["own30"]:
                    ok = False
                if ok and p["dd30"] > 0 and f["dd30"] > -p["dd30"]:
                    ok = False
                if ok and p["dd30_z"] > 0 and f["dd30"] > -p["dd30_z"] * (f["vol5own"] if p["vol_src"] == "own" else (f["vol5d"] or 5.0)):
                    ok = False
                if ok and p["pup_min"] > 0 and f["pup2"] < p["pup_min"]:
                    ok = False
                if ok and p["vh"] > 0 and f["dvs10"] >= p["vh"] and f["vr5"] >= 1.5:
                    ok = False
                if ok and p["idx_turn"] and f["rf_1"] <= 0:
                    ok = False
                if ok and p["co_max"] > 0 and f["o_r30"] <= -p["co_max"] and f["rf_30"] <= -p["co_max"]:
                    ok = False
                if ok and p["idio"] > 0 and f["rs_10"] > -p["idio"]:
                    ok = False
                if ok and p["us_min"] < 0 and f["us_NASDAQ"] < p["us_min"]:
                    ok = False
            held = {L["buy"] for L in lots}
            if ok and (c + t) not in held:
                lid = ctx.buy(p["size"])
                if lid is not None:
                    b = c + t
                    lim = b + (-(-b * p["g_pct"] / 100 // t)) * t if p["g_pct"] > 0 else b + p["g"] * t
                    ctx.limit_sell(lid, lim)
            self.low = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(dict(PARAMS, **p))
