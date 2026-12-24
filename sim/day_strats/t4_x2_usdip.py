"""x2(과매도 반등) 후보: 지금 추천 규칙은 그대로 두고, 쉬는 날 노는 돈으로 '미국 나스닥100의 며칠짜리 과매도'를 산다.

까닭: 한국 지수는 과매도 뒤에 되돌아오지 않는다(코스피 · 코스닥 2004 ~, 비용 뒤 0 이하). 미국 지수는 되돌아온다:
  나스닥100이 사흘 이어 내리거나 RSI(2) < 10이면 그 뒤 5일 평균 위로 올라올 때까지 한 번 +0.6 ~ +0.8%(2004 ~ 2018 t 4.7, 2019 ~ 2025-06 t 4.0, 3일쯤 들고, 이김 70%대).
산다: 어제까지 끝난 나스닥100 종가(미국 날짜 < 한국 오늘)로 신호가 켜져 있고 5일 평균 아래면, 한국 시가 단일가에 원화 나스닥100 ETF를 산다.
판다: 나스닥100 종가가 5일 평균 위로 올라온 다음 한국 아침(시가 단일가), 또는 미국 10거래일이 지나면.
겹침: 넷으로 나눠 들고, 하는 날(233740 · 229200) · 밤 층이 돈을 쓸 때는 모자라는 만큼만 그때 값으로 판다(9시 1분 비용 · 장 끝 비용). 다음 날 아침 신호가 남아 있으면 다시 산다.
sw: "none" 안 함, "d3" 사흘 연속 하락, "r10" RSI(2) < 10, "or" 둘 중 하나. sw_code: 살 ETF(앞의 것부터 그날 살 수 있는 것). sw_frac: 계좌에서 여기에 쓰는 몫(퇴직연금은 70%의 몫).
일반 기본값: TIGER 미국나스닥100레버리지(418660, 2022-02 상장. 그 앞은 133690)에 계좌의 절반. 퇴직연금은 t4_x2_usdip_pen.py.
"""
import bisect
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C  # noqa: E402
from sim.day_eval import Buy, Sell, DATA  # noqa: E402

PARAMS = dict(C.BASE, nb_k=0.8, nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5, sw="or", sw_ix="NDX", sw_code=["418660", "133690"], sw_frac=0.5, sw_max=10)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.8, 99.0]}   # 기준선과 같은 GRID. sw는 격자에 넣지 않는다: 지수 대용 2008 ~에서 앞의 해로만 골라 정함(team4/x2/us_long2.py)
_IX = {}
N = 4


def signals(ix):
    """미국 날마다 (켜짐 d3, 켜짐 r10, 5일 평균 위) — 그날 종가까지만 쓴다."""
    if ix not in _IX:
        with open(os.path.join(DATA, "long", ix + ".csv"), encoding="utf-8") as f:
            R = [(r["date"], float(r["c"])) for r in csv.DictReader(f)]
        R.sort()
        out, a, b = [], 0.0, 0.0
        for i, (d, c) in enumerate(R):
            ch = c - R[i - 1][1] if i else 0.0
            a, b = (a + max(ch, 0)) / 2, (b + max(-ch, 0)) / 2
            r2 = 100.0 if b == 0 else 100 - 100 / (1 + a / b)
            d3 = i >= 3 and R[i][1] < R[i - 1][1] < R[i - 2][1] < R[i - 3][1]
            m5 = sum(x[1] for x in R[max(0, i - 4):i + 1]) / min(5, i + 1)
            out.append((d3, r2 < 10, c > m5))
        _IX[ix] = ([d for d, _ in R], out)
    return _IX[ix]


class S(C.S):
    def __init__(self, p):
        super().__init__(p)
        self.on, self.k0 = False, -1

    def _state(self, day):
        """한국 day의 장 시작 전에 아는 미국 종가까지로 켜짐 / 꺼짐을 잇는다."""
        ds, sg = signals(self.p["sw_ix"])
        j = bisect.bisect_left(ds, day) - 1
        lo = self.k0 if self.k0 >= 0 else max(0, j - 1)
        for k in range(lo + 1, j + 1):
            d3, r10, up = sg[k]
            if self.on and (up or k - self.kin >= self.p["sw_max"]):
                self.on = False
            elif not self.on and not up and {"d3": d3, "r10": r10, "or": d3 or r10}.get(self.p["sw"], False):
                self.on, self.kin = True, k
        self.k0 = j
        return self.on

    def _sw(self, V):
        return [q for q in V.positions() if q["tag"] == "sw"]

    def _free_up(self, V, need):
        """need(가진 돈 대비)만큼 현금(퇴직연금은 위험자산 여유)이 생기게 sw를 필요한 만큼만 판다."""
        E = V.equity()
        cash = V.book.cash / E if E > 0 else 0.0
        if V.account == "pen":
            cash = min(cash, 0.7 - self._risky_used(V))
        out = []
        for q in self._sw(V):
            if cash >= need - 1e-9:
                break
            p = V.book.pos[q["id"]]
            cash += p["qty"] * V.book._q(p, V.i, V.phase) / E
            out.append(Sell(q["id"]))
        return out

    def at_preopen(self, day, V):
        out = C.S.at_preopen(self, day, V)
        if self.p["sw"] == "none":
            return out
        on, have = self._state(day), self._sw(V)
        if not on:
            return [Sell(q["id"]) for q in have] + out
        room = self._free(V) - sum(b.w for b in out)
        if V.account == "pen":
            room = min(room, 0.7 - self._risky_used(V))
        w = min(room, self.p["sw_frac"] * (0.7 if V.account == "pen" else 1.0) - sum(V.book.pos[q["id"]]["qty"] * V.book._q(V.book.pos[q["id"]], V.i, V.phase) / V.equity() for q in have))
        if w > 0.05:
            ok = set(V.codes())
            c = next((x for x in self.p["sw_code"] if x in ok), None)
            if c:
                out += [Buy(c, w * 0.9995 / N, None, tag="sw") for _ in range(N)]
        return out

    def at_open(self, day, V):
        if not self.base_go(V):
            return []
        w = self.base_w(V)
        return self._free_up(V, w) + [Buy(self.p["code"], w, "close", tag="cal2")]

    def at_close(self, day, V):
        if not self.nb_go(V):
            return []
        return self._free_up(V, self.nb_w(V)) + C.S.at_close(self, day, V)


def make(p):
    return S(dict(C.BASE, **p))
