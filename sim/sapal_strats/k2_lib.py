"""k2(2026-12-22) 캔들 · 흐름 패턴 값. 1분봉 하나가 끝날 때마다 그 분까지의 값만으로 계산한다(Feat.update, 순수 파이썬).

전략(k2_*.py)과 분석(k2_study.py)이 같은 Feat를 쓰므로 둘의 값이 같다. 값 이름과 뜻:
  m 분 번호 · tk 한 칸(%) · r1 r3 r5 r10 r30 n분 전 종가 대비(%) · rsi14 rsi5(와일더, m_base와 같은 식)
  dn 지금 분까지 이어진 하락 종가 수 · dnp 앞 분까지 이어진 하락 종가 수(지금 분이 오르면 '연속 하락 뒤 첫 양봉')
  dnd dnp 구간의 낙폭(%) · up 지금 분 종가 > 앞 분 종가 · bull 지금 분 양봉(c > o)
  shr 이어진 하락봉 몸통의 줄어듦(마지막 하락봉 몸통 ÷ 그 앞 하락봉 몸통 평균, 1보다 작으면 줄어듦)
  lw 아래꼬리(봉 길이 대비) · lwv 아래꼬리 ÷ 직전 20분 봉 길이 평균 · uw 위꼬리(봉 길이 대비)
  vr 거래량 ÷ 직전 20분 평균 · vr5 직전 5분(지금 포함) 가장 큰 vr
  cap 투매 끝: 직전 1 ~ 6분 안에 거래량 3배 넘는 음봉이 있고 그 뒤 그 봉의 저가를 깨지 않음(1/0) · capv 그 봉의 vr
  dlo 그날 저점 대비(%) · dhi 그날 고점 대비 내려온 폭(%) · nlo 지금 분 저가가 그날 새 저점 · bsl 그날 저점 뒤 지난 분
  vw 평균가(VWAP) 대비(%) · vwr 평균가 되찾음(앞 분 종가 < 평균가 ≤ 지금 종가) · op 시가 대비(%) · opr 시가 되찾음
  vola 직전 10분 (고 − 저) ÷ 종가 평균(%, 지금 분 제외, m_base와 같음) · dz r10 ÷ vola(출렁임 단위 낙폭)
  db 이중 바닥: 확인된 저점(앞뒤 2분보다 낮은 저가) L1이 5 ~ 60분 전에 있고, 그 뒤 L1 × (1 + 0.3%) 넘게 튀었다가,
     최근 3분 저가가 L1 ± max(1칸, 0.1%) 안에 들어오고 지금 분이 오름(1/0)
  hl 높은 저점: 최근 3분 저가가 L1보다 높고 L1 × (1 + 0.5%) 안이며(되밀렸다가) 지금 분이 오름(1/0)
  dv RSI 다이버전스: 최근 3분 저가가 L1보다 낮은데 최근 3분 RSI14 가장 낮은 값이 L1 때 RSI14보다 3 넘게 높고 지금 분이 오름(1/0)
  sw 확인된 저점 L1까지의 거리((지금 종가 − L1) ÷ L1, %. L1이 없으면 9)
"""
NAMES = ["m", "tk", "r1", "r3", "r5", "r10", "r30", "rsi14", "rsi5", "dn", "dnp", "dnd", "up", "bull", "shr", "lw", "lwv", "uw",
         "vr", "vr5", "cap", "capv", "dlo", "dhi", "nlo", "bsl", "vw", "vwr", "op", "opr", "vola", "dz", "db", "hl", "dv", "sw"]


def tick(p):
    return 5 if p >= 2000 else 1


class Feat:
    def __init__(self):
        self.o, self.h, self.l, self.c, self.v = [], [], [], [], []
        self.rng, self.vrs, self.rsi = [], [], []
        self.ag = self.al = None
        self.ag5 = self.al5 = None
        self.pv = self.vv = 0.0
        self.vwap_prev = None
        self.lo = self.hi = None
        self.lo_m = 0
        self.swings = []          # (k, low, rsi14) 확인된 저점
        self.t = None

    @staticmethod
    def _rsi(ag, al, ch, n):
        if ag is None:
            x, y = max(ch, 0), max(-ch, 0)
        else:
            x, y = (ag * (n - 1) + max(ch, 0)) / n, (al * (n - 1) + max(-ch, 0)) / n
        return x, y, (100.0 if y == 0 else 100 - 100 / (1 + x / y))

    def update(self, bar):
        hm, o, h, l, c, v = bar
        O, H, L, C, V = self.o, self.h, self.l, self.c, self.v
        m = len(C)
        if self.t is None:
            self.t = tick(o)
        t = self.t
        prev = C[-1] if C else None
        # RSI
        if prev is not None:
            ch = c - prev
            self.ag, self.al, r14 = self._rsi(self.ag, self.al, ch, 14)
            self.ag5, self.al5, r5 = self._rsi(self.ag5, self.al5, ch, 5)
        else:
            r14 = r5 = 50.0
        vola = sum(self.rng[-10:]) / len(self.rng[-10:]) if self.rng else 0.0
        rng20 = self.rng[-20:]
        arng = sum(rng20) / len(rng20) if rng20 else 0.0
        vol20 = V[-20:]
        av = sum(vol20) / len(vol20) if vol20 else 0.0
        vr = v / av if av > 0 else 1.0
        O.append(o); H.append(h); L.append(l); C.append(c); V.append(v)
        self.rsi.append(r14)
        self.vrs.append(vr)

        def ret(n):
            return (c / C[m - n] - 1) * 100 if m - n >= 0 else 0.0
        # 연속 하락
        dn = 0
        k = m
        while k >= 1 and C[k] < C[k - 1]:
            dn += 1
            k -= 1
        dnp = 0
        k = m - 1
        while k >= 1 and C[k] < C[k - 1]:
            dnp += 1
            k -= 1
        dnd = (C[m - 1] / C[m - 1 - dnp] - 1) * 100 if dnp > 0 else 0.0
        # 몸통 줄어듦: 지금까지 이어진 하락(dn ≥ 2면 dn, 아니면 dnp)
        run = dn if dn >= 2 else dnp
        end = m if dn >= 2 else m - 1
        shr = 1.0
        if run >= 2:
            bodies = [abs(C[j] - O[j]) for j in range(end - run + 1, end + 1)]
            ref = sum(bodies[:-1]) / (len(bodies) - 1)
            shr = bodies[-1] / ref if ref > 0 else 1.0
        span = h - l
        lw = (min(o, c) - l) / span if span > 0 else 0.0
        uw = (h - max(o, c)) / span if span > 0 else 0.0
        lwv = ((min(o, c) - l) / c * 100) / arng if arng > 0 else 0.0
        # 투매 끝
        cap, capv = 0, 0.0
        for j in range(max(0, m - 6), m):
            if self.vrs[j] >= 3 and C[j] < O[j]:
                if min(L[j + 1:m + 1]) >= L[j]:
                    if self.vrs[j] > capv:
                        cap, capv = 1, self.vrs[j]
        # 그날 고저
        nlo = 1 if (self.lo is None or l <= self.lo) else 0
        if self.lo is None or l < self.lo:
            self.lo, self.lo_m = l, m
        elif l == self.lo:
            self.lo_m = m
        self.hi = h if self.hi is None else max(self.hi, h)
        dlo = (c / self.lo - 1) * 100
        dhi = (self.hi / c - 1) * 100
        bsl = m - self.lo_m
        # 평균가
        self.pv += (h + l + c) / 3 * v
        self.vv += v
        vwap = self.pv / self.vv if self.vv > 0 else c
        vwr = 1 if (self.vwap_prev is not None and prev is not None and prev < self.vwap_prev and c >= vwap) else 0
        self.vwap_prev = vwap
        o0 = O[0]
        opr = 1 if (prev is not None and prev < o0 <= c) else 0
        # 확인된 저점(앞뒤 2분)
        k = m - 2
        if k >= 2 and L[k] <= min(L[k - 2:k]) and L[k] <= min(L[k + 1:k + 3]):
            self.swings.append((k, L[k], self.rsi[k]))
        lo3 = min(L[max(0, m - 2):m + 1])
        rsi3 = min(self.rsi[max(0, m - 2):m + 1])
        turn = c > prev if prev is not None else False
        db = hl = dv = 0
        sw = 9.0
        cand = [s for s in self.swings if 5 <= m - s[0] <= 60]
        if cand:
            k1, L1, R1 = cand[-1]
            sw = (c / L1 - 1) * 100
            bounce = max(H[k1 + 1:m + 1]) if k1 + 1 <= m else L1
            tol = max(t, L1 * 0.001)
            if bounce >= L1 * 1.003 and abs(lo3 - L1) <= tol and turn:
                db = 1
            if bounce >= L1 * 1.003 and L1 < lo3 <= L1 * 1.005 and turn:
                hl = 1
            if lo3 < L1 and rsi3 > R1 + 3 and turn:
                dv = 1
        self.rng.append((h - l) / c * 100)
        r10 = ret(10)
        return {"m": m, "tk": t / c * 100, "r1": ret(1), "r3": ret(3), "r5": ret(5), "r10": r10, "r30": ret(30),
                "rsi14": r14, "rsi5": r5, "dn": dn, "dnp": dnp, "dnd": dnd, "up": 1 if turn else 0, "bull": 1 if c > o else 0,
                "shr": shr, "lw": lw, "lwv": lwv, "uw": uw, "vr": vr, "vr5": max(self.vrs[-5:]), "cap": cap, "capv": capv,
                "dlo": dlo, "dhi": dhi, "nlo": nlo, "bsl": bsl, "vw": (c / vwap - 1) * 100, "vwr": vwr,
                "op": (c / o0 - 1) * 100, "opr": opr, "vola": vola, "dz": (r10 / vola if vola > 0 else 0.0),
                "db": db, "hl": hl, "dv": dv, "sw": sw}


def feats_day(bars):
    F = Feat()
    return [F.update(b) for b in bars]
