"""x7(기관 · 프로그램매매식) 후보 2: 지금 추천 구성(+ 월말 창) + 밤 모멘텀(tug of war).

밤 모멘텀: 국내 주식형 ETF(구분 1 · 2 · 3) 가운데 '밤 등락(전날 종가 → 시가)'의 최근 nm_w일 평균이 가장 높은 nm_k개를 장 끝에 똑같이 나눠 사서
다음 날 시가 단일가에 판다. 밤에 오르는 종목은 밤에 계속 오르고 낮에는 쉬는 버릇이 있다는 것(Lou · Polk · Skouras, 기관은 밤 · 개인은 낮).
nm_gate: "kq20" 코스닥 지수 종가 > 20일 평균일 때만, "ks120" 코스피 > 120일 평균일 때만, "" 늘.
잰 것(잠근 기간 앞): 2022-01 ~ 2025-06 +177% -> +232%이지만 비용을 두 배로 하면 기준선보다 못하고(+131 -> +122%), 거래대금 100억 이상으로 좁히면 덧셈이 반 아래로 준다.
돈: 밤에만 쓰므로 낮 층과 겹치지 않는다. 밤 층 B(급락한 날)가 사는 날에는 그 몫을 뺀 나머지만, 월말 창을 든 동안에는 그 몫을 뺀 나머지만 쓴다.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x7_tom as T
from sim.day_eval import Buy

PARAMS = dict(T.PARAMS, tom_frac=0.0, nm_frac=0.5, nm_w=60, nm_k=5, nm_gate="kq20", nm_amt=30.0, nm_vt=False)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0, 25.0]}
_ON = {}


def on_series(D, c):
    """밤 등락 누적합(전날 종가 → 시가)과 개수. 그날 i의 값은 i일 시가까지로 정해진다."""
    if c not in _ON:
        o, cl = D.o[c], D.c[c]
        s, k, S, K = 0.0, 0, [0.0] * len(o), [0] * len(o)
        for i in range(1, len(o)):
            if o[i] == o[i] and cl[i - 1] == cl[i - 1]:
                r = o[i] / cl[i - 1] - 1
                if abs(r) < 0.31:
                    s += r
                    k += 1
            S[i], K[i] = s, k
        _ON[c] = (S, K)
    return _ON[c]


class S(T.S):
    def gate(self, V):
        g = self.p["nm_gate"]
        if not g:
            return True
        nm, m = ("KOSDAQ", 20) if g == "kq20" else ("KOSPI", 120)
        v = [V.index(nm, j) for j in range(m)]
        v = [x[3] for x in v if x]
        return len(v) >= m * 0.9 and v[0] >= sum(v) / len(v)

    def at_close(self, day, V):
        out = super().at_close(day, V)
        f = self.p["nm_frac"]
        if f <= 0 or V.i < 80 or not self.gate(V):
            return out
        used = self.held(V) + sum(b.w for b in out if isinstance(b, Buy))
        w = min(f, 1.0 - used)
        if V.account == "pen":
            w = min(w, 0.7 - used)
        if w < 0.02:
            return out
        n, i = self.p["nm_w"], V.i
        R = []
        for c in V.codes(max(self.p["nm_amt"], V.min_amt)):
            if V.D.meta[c]["tab"] not in (1, 2, 3):
                continue
            Sx, K = on_series(V.D, c)
            j = max(0, i - n)
            k = K[i] - K[j]
            if k >= n * 0.8:
                R.append(((Sx[i] - Sx[j]) / k, c))
        R.sort(reverse=True)
        R = R[:self.p["nm_k"]]
        for _, c in R:
            q = w / len(R) * (V.vw(c) if self.p["nm_vt"] else 1.0)
            out.append(Buy(c, q, ("open", 1), tag="nm"))
        return out


def make(p):
    return S(dict(PARAMS, **p))
