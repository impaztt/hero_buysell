"""팀 5 · g1 후보 2 — FOMC 밤: 미국 연준 정례 회의의 마지막 날(발표일) 한국 장 끝에 사서 다음 날 시가 단일가에 판다. 발표는 한국 새벽 3 ~ 4시. 1년에 8번, 날짜는 1년 넘게 앞서 공개된다. 주문 없음.

까닭: 발표를 앞둔 불확실성을 떠안는 값(Lucca · Moench 2015의 '발표 전 오름')은 미국 전날 오후 2시 ~ 당일 오후 2시에 생긴다. 그 뒤 절반 넘게가 한국의 밤에 들어간다.
찾은 값(지수 1994 ~ 2012년, 한국 종가 → 다음 시가, 같은 해 다른 밤을 뺀 몫): 코스피 +0.26%(t 2.8) · 코스닥 +0.34%(t 2.6, 2000 ~) · 닛케이 +0.21%(t 4.3) · 대만 +0.28%(t 2.8) · 항셍 +0.35%(t 3.4). 앞밤 · 다음 밤은 0 이하. 크기의 많은 몫이 2008 · 2009년이다. 233740 대용의 한 번 +1.02% 가운데 +0.37%는 아무 밤이나 샀을 때도 나온다(코스닥 지수의 밤은 부풀 수 있다). 신호의 몫은 +0.65%쯤으로 본다. 미국 물가 · 고용 발표 밤에는 없다.
임시 회의(예고 없음)와 취소된 2020-03-18은 넣지 않는다. 날짜는 연준 누리집에서 받았다.

  python3 -m sim.day_strats.t5_g1_fomc            # 찾은 기간(지수 ~2012)
  T5_ROLE=verify python3 -m sim.day_strats.t5_g1_fomc
daily(code, frac, vt, cost, source, lo, hi, skip_b) → {판 날: 계좌 손익 %}. extra(kind) → t5lib.add에 넣을 값(밤 층 B가 이미 산 밤은 뺀다)
"""
import bisect

from sim import t5lib as T
from sim.day_strats import t5_g1_lib as G

FOMC = """1994: 0204 0322 0517 0706 0816 0927 1115 1220
1995: 0201 0328 0523 0706 0822 0926 1115 1219
1996: 0131 0326 0521 0703 0820 0924 1113 1217
1997: 0205 0325 0520 0702 0819 0930 1112 1216
1998: 0204 0331 0519 0701 0818 0929 1117 1222
1999: 0203 0330 0518 0630 0824 1005 1116 1221
2000: 0202 0321 0516 0628 0822 1003 1115 1219
2001: 0131 0320 0515 0627 0821 1002 1106 1211
2002: 0130 0319 0507 0626 0813 0924 1106 1210
2003: 0129 0318 0506 0625 0812 0916 1028 1209
2004: 0128 0316 0504 0630 0810 0921 1110 1214
2005: 0202 0322 0503 0630 0809 0920 1101 1213
2006: 0131 0328 0510 0629 0808 0920 1025 1212
2007: 0131 0321 0509 0628 0807 0918 1031 1211
2008: 0130 0318 0430 0625 0805 0916 1029 1216
2009: 0128 0318 0429 0624 0812 0923 1104 1216
2010: 0127 0316 0428 0623 0810 0921 1103 1214
2011: 0126 0315 0427 0622 0809 0921 1102 1213
2012: 0125 0313 0425 0620 0801 0913 1024 1212
2013: 0130 0320 0501 0619 0731 0918 1030 1218
2014: 0129 0319 0430 0618 0730 0917 1029 1217
2015: 0128 0318 0429 0617 0729 0917 1028 1216
2016: 0127 0316 0427 0615 0727 0921 1102 1214
2017: 0201 0315 0503 0614 0726 0920 1101 1213
2018: 0131 0321 0502 0613 0801 0926 1108 1219
2019: 0130 0320 0501 0619 0731 0918 1030 1211
2020: 0129 0429 0610 0729 0916 1105 1216
2021: 0127 0317 0428 0616 0728 0922 1103 1215
2022: 0126 0316 0504 0615 0727 0921 1102 1214
2023: 0201 0322 0503 0614 0726 0920 1101 1213
2024: 0131 0320 0501 0612 0731 0918 1107 1218
2025: 0129 0319 0507 0618 0730 0917 1029 1210
2026: 0128 0318 0429 0617 0729 0916 1028 1209
2027: 0127 0317 0428 0609 0728 0915 1027 1117"""
FOMC = [y + x for line in FOMC.split("\n") for y, r in [line.split(":")] for x in r.split()]


def trades(code="233740", cost=1, source=None, off=0):
    """[(산 날, 판 날, vw, 손익 %)]. off: 이웃 밤(−1 앞밤 · +1 다음 밤)을 볼 때만"""
    L, k, px = G.bars(code, source)
    ds, vw, o = [r[0] for r in L], G.vws(L), []
    for x in FOMC:
        i = bisect.bisect_right(ds, x) - 1 + off      # 발표일이 한국 휴장이면 그 앞 거래일 종가에 산다
        if x < ds[0] or x > ds[-1] or i < 5 or i + 1 >= len(ds) or (code == "233740" and px and ds[i] < "20000101") or (code == "229200" and px and ds[i] < "20000101"):
            continue                                   # 코스닥 지수의 시가는 2000년부터 믿을 수 있다
        o.append((ds[i], ds[i + 1], vw[i], G.seg(L[i][4], L[i + 1][1], k, px, 1, 2, cost)))
    return o


def night_b(day):
    """그날 밤 층 B(코스닥 지수가 직전 5일 폭의 0.8배 넘게 빠지고 VIX ≥ 20)가 사는 밤인가 — 겹치면 두 번 사지 않는다."""
    import csv, os, statistics as st
    if not hasattr(night_b, "K"):
        rd = lambda n: [(r["date"], float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(open(os.path.join(T.DATA, "long", n + ".csv"), encoding="utf-8")) if r["date"] <= G.LOCK]
        night_b.K, night_b.V = rd("KOSDAQ"), rd("VIX")
        night_b.kd, night_b.vd = [r[0] for r in night_b.K], [r[0] for r in night_b.V]
    K, i = night_b.K, bisect.bisect_left(night_b.kd, day)
    j = bisect.bisect_left(night_b.vd, day) - 1
    if i < 6 or i >= len(K) or K[i][0] != day or j < 0:
        return False
    v5 = st.mean((K[q][1] - K[q][2]) / K[q - 1][3] for q in range(i - 5, i))
    return K[i][3] / K[i - 1][3] - 1 <= -0.8 * v5 and night_b.V[j][3] >= 20


def daily(code="233740", frac=0.5, vt=True, cost=1, source=None, lo="00000000", hi="99999999", skip_b=False, off=0):
    return {d1: frac * (v if vt else 1.0) * r for d0, d1, v, r in trades(code, cost, source, off) if lo <= d1 <= hi and not (skip_b and night_b(d0))}


def extra(kind="gen", frac=0.5, **kw):
    pen = kind.startswith("pen")
    D = daily("229200" if pen else "233740", frac * (0.7 if pen else 1.0), source="etf", skip_b=True, **kw)
    return G.extra(kind, {d: (r, 0) for d, r in D.items()})


if __name__ == "__main__":
    for code in ("233740", "229200", "122630", "069500"):
        for c in (1, 2):
            T.score([(x[1], x[3]) for x in trades(code, c)], "FOMC 밤 %s 비용×%d" % (code, c))
    print("다음 발표일(미국):", [x for x in FOMC if x > "20261222"][:3])
