"""팀 9 둘째 바퀴 · wild: W1에서 본 뒤 떠올린 것('밤 B 안에서 더 크게 내린 밤이 더 좋다')을 옛 기간의 지수 대용으로 한 번 대 본다. 주문 없음.

  python3 -m sim.t9.r2_wild_old            # 코스닥 지수 종가 → 다음 날 시가(지수 값, 비용 없음), 2004 ~ 2015 · 2016 ~ 2025-06
밤 B 판정은 r2_wild_run.night_flags(= exit_lib.night_b). 크기 = 그날 코스닥 지수 |등락|, 그때까지의 밤 B들의 가운데 값보다 큰 밤 / 작은 밤.
"""
import statistics as st
import sys

from sim.t9 import r2_wild_run as W

B = "20250630"
K = [(r["date"], float(r["o"]), float(r["c"])) for r in W.rows("long", "KOSDAQ.csv") if r["date"] <= B]
NB = W.night_flags(B)
for a, b in (("20040101", "20151231"), ("20160101", B)):
    hist, hi, lo = [], [], []
    for i in range(1, len(K) - 1):
        d = K[i][0]
        if not (a <= d <= b) or not NB.get(d):
            continue
        mag = abs(K[i][2] / K[i - 1][2] - 1) * 100
        ret = (K[i + 1][1] / K[i][2] - 1) * 100
        if len(hist) >= 20:
            (hi if mag > st.median(hist) else lo).append(ret)
        hist.append(mag)
    print("%s ~ %s 밤 B %d밤(지수 종가 → 시가, 비용 없음): 큰 밤 %s / 작은 밤 %s / 차 %+.3f%%p t %+.2f" % (
        a, b, len(hist), W.f3(hi), W.f3(lo), st.mean(hi) - st.mean(lo), W.welch(hi, lo)))
sys.exit(0)
