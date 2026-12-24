"""e3 '늦게 닫는 시장' 밤 들기 공통 계산.

가설(자료를 보기 전에 지역으로 정함, e3 분석 12): 한국 장이 끝날 때(15:30) 아직 열려 있는 시장을 따르는 ETF
(홍콩 16:00 HKT = 17:00 KST · 중국 본토 15:00 CST = 16:00 KST · 인도 15:30 IST = 19:00 KST)는 한국 낮에 오르면
그 밤(한국 종가 → 다음 날 시가)도 오른다. 남은 시간의 장중 추세(장중 모멘텀)와 한국 종가가 그 시장의 마지막을 못 담는 것 때문으로 본다.
일본 · 미국 · 유럽은 대조군(그런 모양이 없음).

밤 바구니: 무리(group)마다 그날 거래대금(직전 20일 평균)이 가장 큰 ETF 하나. 레버리지 · 커버드콜 · 선물은 뺀다.
그 ETF의 오늘 낮(시가 → 종가)이 lag_up × 직전 5일 하루 폭 이상이면 종가에 사서 다음 날 시가 단일가에 판다.
넣는 돈: 무리 하나에 nfrac ÷ (그날 고를 수 있는 무리 수 또는 lag_slots), 출렁임에 맞춤(nvt).
낮(기본 규칙)은 e3_core 그대로다.
"""
from sim.day_eval import Buy
from sim.day_strats import e3_core

GROUPS = {
    "hkt": (["항셍테크"], []),
    "hscei": (["HSCEI", "차이나H"], []),
    "csi": (["CSI300", "A50", "본토대형", "중국본토"], []),
    "ind": (["인도", "Nifty", "니프티"], []),
}
EXCL = ["레버리지", "커버드콜", "선물", "2X", "인버스", "인도네시아"]

DEFAULT = dict(e3_core.DEFAULT, lag=True, lag_groups=["hkt", "hscei", "csi", "ind"], lag_up=0.0, lag_amt=10.0, lag_slots=None, nfrac=1.0, nvt=True)


def members(V, group):
    """이름으로만 정한 무리의 종목(자료가 있는 날 · 거래대금은 날마다 따로 본다)."""
    inc, _ = GROUPS[group]
    out = []
    for c, m in V.D.meta.items():
        if m["tab"] != 4 or not any(k in m["name"] for k in inc) or any(k in m["name"] for k in EXCL):
            continue
        if V.account == "pen" and not m["pension"]:
            continue
        out.append(c)
    return out


class S(e3_core.S):
    def __init__(self, p):
        super().__init__(dict(DEFAULT, **p))
        self._mem = {}

    def _members(self, V, g):
        if g not in self._mem:
            self._mem[g] = members(V, g)
        return self._mem[g]

    def at_close(self, day, V):
        out = super().at_close(day, V)
        p = self.p
        if not p["lag"] or self._mine(V, "lag"):
            return out
        picks = []
        avail = 0
        for g in p["lag_groups"]:
            best, ba = None, -1
            for c in self._members(V, g):
                a = V.amt(c)
                b = V.bar(c, 0)
                if a is None or a < p["lag_amt"] or not b or b[3] is None:
                    continue
                if a > ba:
                    best, ba = c, a
            if best is None:
                continue
            avail += 1
            o, h, l, c_, _ = V.bar(best, 0)
            v5 = V.vol5(best) or 2.0
            if (c_ / o - 1) * 100 >= p["lag_up"] * v5:
                picks.append(best)
        if not picks:
            return out
        slots = p["lag_slots"] or avail
        for c in picks:
            w = p["nfrac"] / slots * (V.vw(c) if p["nvt"] else 1.0)
            out.append(Buy(c, w, ("open", 1), tag="lag"))
        return out


def make(p):
    return S(p)
