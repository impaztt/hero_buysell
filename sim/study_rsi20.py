"""1분봉 RSI가 20·15·10 아래로 내려간 순간에 사면 그 뒤가 어떤가 — 물타기의 타점으로 쓸 수 있는지 재는 통계.
  PYTHONPATH=. python sim/study_rsi20.py [종목코드 …]   (기본 233740 122630, 1분봉 1년)

RSI는 1분봉 종가 14개(와일더 방식), 날마다 새로 계산한다. '순간' = 그 기준 아래로 처음 내려간 1분(같은 눌림에서 여러 번 세지 않게, 다시 30 위로 올라온 뒤에야 또 센다).
그 1분의 종가에 샀다고 보고: n분 뒤 등락, 그날 장 끝까지 한 번이라도 산 값 + x%에 닿는 비율, 그 전에 가장 깊이 내려간 정도.
t는 날짜 단위로 묶어 계산한다(같은 날의 여러 번은 서로 닮아 있으므로).
"""
import sys
from sim import lab as L
from sim.rules import _rsi_series

def cl_t(vals, days):
    """평균과 날짜 묶음 t."""
    n = len(vals)
    if n < 5: return 0.0, 0.0
    m = sum(vals) / n; by = {}
    for v, d in zip(vals, days): by[d] = by.get(d, 0.0) + (v - m)
    se = (sum(x * x for x in by.values()) ** 0.5) / n
    return m, (m / se if se else 0.0)

for code in ([a for a in sys.argv[1:] if len(a) == 6] or ["233740", "122630"]):
    TV = L.load_bars_tv("collect/data/kiwoom_min_%s.csv" % code); names = [d for d in TV if d < "20261217" and len(TV[d]) >= 300]
    print("\n══ %s — 1분봉 %d일 (%s ~ %s) ══" % (code, len(names), names[0], names[-1]))
    base = {h: [] for h in (5, 15, 30, 60)}; based = {h: [] for h in base}
    for d in names:
        c = [x[4] for x in TV[d]]
        for i in range(14, len(c)):
            for h in base:
                if i + h < len(c): base[h].append((c[i + h] / c[i] - 1) * 100); based[h].append(d)
    print("아무 때나 샀을 때: " + " · ".join("%d분 뒤 %+.3f%%" % (h, cl_t(base[h], based[h])[0]) for h in base))
    print("기준       | 횟수(하루) | 1분 뒤      | 5분 뒤      | 15분 뒤     | 30분 뒤     | 60분 뒤     | 장 끝       | 장 끝까지 +0.3%% / +0.5%% / +1%% 닿음 | 그 전 가장 깊이(중앙값)")
    for th in (30, 20, 15, 10):
        ev = {k: [] for k in (1, 5, 15, 30, 60, "eod")}; evd = {k: [] for k in ev}; touch = {0.3: 0, 0.5: 0, 1.0: 0}; mae = []; n = 0
        for d in names:
            tv = TV[d]; c = [x[4] for x in tv]; hi = [x[2] for x in tv]; lo = [x[3] for x in tv]; r = _rsi_series(c); armed = True
            for i in range(14, len(c) - 1):
                if r[i] is None: continue
                if r[i] > 30: armed = True
                if armed and r[i] <= th:
                    armed = False; n += 1; p = c[i]
                    for k in (1, 5, 15, 30, 60):
                        if i + k < len(c): ev[k].append((c[i + k] / p - 1) * 100); evd[k].append(d)
                    ev["eod"].append((c[-1] / p - 1) * 100); evd["eod"].append(d)
                    mx = max(hi[i + 1:]) if i + 1 < len(c) else p
                    for x in touch:
                        if mx >= p * (1 + x / 100): touch[x] += 1
                    # 산 값 +0.3%에 닿기 전까지(못 닿으면 장 끝까지) 가장 깊이 내려간 정도
                    low = p
                    for j in range(i + 1, len(c)):
                        low = min(low, lo[j])
                        if hi[j] >= p * 1.003: break
                    mae.append((low / p - 1) * 100)
        if n < 20: print("RSI %2d 이하 | %d번뿐" % (th, n)); continue
        cells = []
        for k in (1, 5, 15, 30, 60, "eod"):
            m, t = cl_t(ev[k], evd[k]); cells.append("%+.3f%% (t=%+.1f)" % (m, t))
        mae.sort()
        print("RSI %2d 이하 | %5d (%.1f) | %s | %4.0f%% / %4.0f%% / %4.0f%% | %+.2f%% (나쁜 10%%: %+.2f%%)" % (th, n, n / len(names), " | ".join(cells), touch[0.3] / n * 100, touch[0.5] / n * 100, touch[1.0] / n * 100, mae[len(mae) // 2], mae[len(mae) // 10]))
