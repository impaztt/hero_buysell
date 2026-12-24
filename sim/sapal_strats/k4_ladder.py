"""k4(상태에 맞춘 익절 · 기다림 · 정리) 1분봉 시험대(sim/sapal_min.py)용. 진입은 m_base의 RSI 판 그대로, 파는 법만 바꾼다.

진입(m_base와 같다): 저점에서 up칸 반등한 분에, RSI14(와일더, 지금 분 종가 포함) ≤ rsi_max이고 직전 10분 1분봉 (고 − 저) ÷ 종가 평균(%, '폭') ≥ vola_min이면
  지금 분 종가 + 1칸에 산다(같은 값 묶음을 들고 있으면 안 삼).
파는 법(사다리):
  ① 처음 K1분: 목표 = 산 값 + k1 × 폭(칸으로 반올림, 적어도 1칸). 출렁임이 크면 목표도 크다.
  ② K1분이 지나도 안 팔렸으면: 목표를 산 값 + k2 × 폭으로 낮춘다(k2 = 0이면 '수수료를 겨우 넘는 값' = 산 값 + 수수료 칸).
     그 값이 이미 지금 값보다 낮으면 바로 시장가.
  ③ 다시 K2분이 지나도 안 팔렸으면 시장가(K2 < 0이면 장 끝까지 둔다).
  s > 0이면 종가가 산 값 × (1 − s × 폭%) 아래로 가면 그때 시장가(가격 손절, 기본 끔).
  late > 0이면 그 분 번호부터는 새로 안 사고(장 끝 전 정리는 ③이 한다).
묶음 크기: size(기본 1 = 계좌의 1%). size_mode "rg"이면 산 분의 폭(고 − 저)이 직전 10분 평균보다 크면 size × big, 아니면 size.
  size_mode "vola"이면 폭 ≥ vbig일 때 size × big(정답지 기간 12 ~ 03에 폭이 큰 3분의 1이 묶음 하나 +1.2 ~ +1.3%로 가장 좋았다. 그 경계 0.83 · 0.94 · 0.99의 가운데쯤 0.9).
"""
PARAMS = {"up": 3, "rsi_max": 30.0, "vola_min": 0.6, "k1": 2.0, "K1": 10, "k2": 0.0, "K2": 20, "s": 0.0,
          "late": 0, "size": 1.0, "size_mode": "flat", "big": 2.0, "vbig": 0.9}
FEE = 0.00015


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.low, self.ag, self.al, self.prev, self.rg = None, None, None, None, []
        self.info = {}

    def on_bar(self, ctx):
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        held = ctx.lots()
        live = {L["id"] for L in held}
        for lid in list(self.info):                      # 앞 분에 지정가로 팔린 것 지우기
            if lid not in live:
                del self.info[lid]
        for L in held:                                    # 들고 있는 묶음 관리
            lid = L["id"]
            b, m0, vo, st = self.info[lid]
            if m <= m0:
                continue
            if p["s"] > 0 and c <= b * (1 - p["s"] * vo):
                ctx.sell(lid)
                continue
            if st == 1 and m - m0 >= p["K1"]:
                if p["k2"] > 0:
                    tg = b + max(1, round(b * vo * p["k2"] / t)) * t
                else:
                    tg = b + (int(b * 2 * FEE / t) + 1) * t
                if tg < c - t:
                    ctx.sell(lid)
                    continue
                ctx.limit_sell(lid, tg)
                self.info[lid][3] = 2
            elif st == 2 and p["K2"] >= 0 and m - m0 >= p["K1"] + p["K2"]:
                ctx.sell(lid)
        # 진입(m_base와 같은 계산)
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                x, y = max(ch, 0), max(-ch, 0)
            else:
                x, y = (self.ag * 13 + max(ch, 0)) / 14, (self.al * 13 + max(-ch, 0)) / 14
            rsi = 100.0 if y == 0 else 100 - 100 / (1 + x / y)
        else:
            rsi = 50.0
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        prices = {L["buy"] for L in ctx.lots()}
        if c - self.low >= p["up"] * t and m >= 1:
            if rsi <= p["rsi_max"] and vola >= p["vola_min"] and (c + t) not in prices and (p["late"] <= 0 or m < p["late"]):
                sz = p["size"]
                if p["size_mode"] == "rg" and (h - l) / c * 100 > vola:
                    sz *= p["big"]
                elif p["size_mode"] == "vola" and vola >= p["vbig"]:
                    sz *= p["big"]
                lid = ctx.buy(sz)
                if lid is not None:
                    b = next(L["buy"] for L in ctx.lots() if L["id"] == lid)    # 시험대가 정한 산 값(= 종가 + 1칸)
                    vo = vola / 100
                    ctx.limit_sell(lid, b + max(1, round(b * vo * p["k1"] / t)) * t)
                    self.info[lid] = [b, m, vo, 1]
            self.low = c
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                self.ag, self.al = max(ch, 0), max(-ch, 0)
            else:
                self.ag, self.al = (self.ag * 13 + max(ch, 0)) / 14, (self.al * 13 + max(-ch, 0)) / 14
        self.prev = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(p)
