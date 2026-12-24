"""k1(2026-12-22): 1분봉 상태 값. 전략(k1_table.py)과 정답지 만드는 프로그램(collect/data/sapal_team3/k1/build.py)이 같이 쓴다.

Feat.add(bar) 한 분씩 넣으면 그 분까지의 값만으로 상태 dict를 돌려준다(그 분 종가까지 안다, 뒤의 분은 모른다).
값(모두 %는 그 분 종가 대비)
  tod   9:00부터 몇 분째(분 번호가 아니라 시각)
  dn    종가가 앞 분보다 낮았던 분이 몇 번 이어졌나(지금 분 포함, 같거나 오르면 0)
  r1    지금 분 등락 %   ch5 · ch10 · ch30  n분 전 종가 대비 %
  dd10 · dd30  직전 n분(지금 분 포함) 고가에서 내려온 % (≤ 0)
  dhi · dlo · dvw · dop   그날 고가 · 저가 · 평균가(거래량 가중) · 시가와의 거리 %
  rsi5 · rsi9 · rsi14 · rsi21   와일더 RSI(그날 첫 분부터, 지금 분 종가 포함), drsiN = 지금 − 앞 분
  vola10  직전 10분(지금 분 포함) (고 − 저) ÷ 종가 평균 %
  volr  지금 분 거래량 ÷ 앞 20분 평균
  zdd10 · zch10   dd10 · ch10을 vola10으로 나눈 값(그 무렵 한 분 폭의 몇 배 빠졌나)
"""


class Feat:
    RSI_N = (5, 9, 14, 21)

    def __init__(self):
        self.c, self.h, self.v, self.rg = [], [], [], []
        self.dn = 0
        self.hi = self.lo = self.op = None
        self.pv = self.vv = 0.0
        self.ag = {n: None for n in self.RSI_N}
        self.al = {n: None for n in self.RSI_N}
        self.rsi_prev = {n: 50.0 for n in self.RSI_N}

    def add(self, bar):
        hm, o, h, l, c, v = bar
        prev = self.c[-1] if self.c else None
        if self.op is None:
            self.op, self.hi, self.lo = o, h, l
        self.hi, self.lo = max(self.hi, h), min(self.lo, l)
        self.pv += (h + l + c) / 3 * v
        self.vv += v
        f = {"tod": (int(hm[:2]) - 9) * 60 + int(hm[2:])}
        if prev is None:
            self.dn = 0
        elif c < prev:
            self.dn += 1
        else:
            self.dn = 0
        f["dn"] = self.dn
        for n in self.RSI_N:
            r = 50.0
            if prev is not None:
                ch = c - prev
                up, dw = max(ch, 0.0), max(-ch, 0.0)
                if self.ag[n] is None:
                    self.ag[n], self.al[n] = up, dw
                else:
                    self.ag[n] = (self.ag[n] * (n - 1) + up) / n
                    self.al[n] = (self.al[n] * (n - 1) + dw) / n
                a, b = self.ag[n], self.al[n]
                r = 100.0 if b == 0 else 100 - 100 / (1 + a / b)
                if a == 0 and b == 0:
                    r = 50.0
            f["rsi%d" % n] = r
            f["drsi%d" % n] = r - self.rsi_prev[n]
            self.rsi_prev[n] = r
        self.c.append(c)
        self.h.append(h)
        self.v.append(v)
        self.rg.append((h - l) / c * 100)
        C = self.c
        f["r1"] = (c / prev - 1) * 100 if prev else 0.0
        for n in (5, 10, 30):
            f["ch%d" % n] = (c / C[-1 - n] - 1) * 100 if len(C) > n else (c / C[0] - 1) * 100
        for n in (10, 30):
            f["dd%d" % n] = (c / max(self.h[-n:]) - 1) * 100
        f["dhi"] = (c / self.hi - 1) * 100
        f["dlo"] = (c / self.lo - 1) * 100
        f["dvw"] = (c / (self.pv / self.vv) - 1) * 100 if self.vv > 0 else 0.0
        f["dop"] = (c / self.op - 1) * 100
        r10 = self.rg[-10:]
        f["vola10"] = sum(r10) / len(r10)
        pv = self.v[-21:-1]
        f["volr"] = v / (sum(pv) / len(pv)) if pv and sum(pv) > 0 else 1.0
        vb = max(f["vola10"], 1e-6)
        f["zdd10"] = f["dd10"] / vb
        f["zch10"] = f["ch10"] / vb
        return f


NAMES = ["tod", "dn", "r1", "ch5", "ch10", "ch30", "dd10", "dd30", "dhi", "dlo", "dvw", "dop",
         "rsi5", "rsi9", "rsi14", "rsi21", "drsi5", "drsi9", "drsi14", "drsi21", "vola10", "volr", "zdd10", "zch10"]
